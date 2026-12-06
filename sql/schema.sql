CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id VARCHAR(30) PRIMARY KEY,
    supplier_name VARCHAR(150) NOT NULL
);

CREATE TABLE IF NOT EXISTS import_batches (
    batch_id BIGSERIAL PRIMARY KEY,
    file_name TEXT NOT NULL,
    file_hash CHAR(64) NOT NULL UNIQUE,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    valid_rows INTEGER NOT NULL DEFAULT 0,
    invalid_rows INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS import_rows (
    row_id BIGSERIAL PRIMARY KEY,
    batch_id BIGINT NOT NULL REFERENCES import_batches(batch_id),
    row_number INTEGER NOT NULL CHECK (row_number >= 2),
    original_values JSONB NOT NULL,
    validation_error TEXT,
    UNIQUE (batch_id, row_number)
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id BIGSERIAL PRIMARY KEY,
    supplier_id VARCHAR(30) NOT NULL REFERENCES suppliers(supplier_id),
    source_record_id VARCHAR(80) NOT NULL,
    source_row_id BIGINT NOT NULL UNIQUE REFERENCES import_rows(row_id),
    current_version INTEGER NOT NULL DEFAULT 1 CHECK (current_version > 0)
);

CREATE TABLE IF NOT EXISTS invoice_versions (
    version_id BIGSERIAL PRIMARY KEY,
    invoice_id BIGINT NOT NULL REFERENCES invoices(invoice_id),
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    invoice_number TEXT NOT NULL,
    normalized_number TEXT NOT NULL,
    invoice_date DATE NOT NULL,
    gross_amount NUMERIC(14,2) NOT NULL CHECK (gross_amount > 0),
    source_row_id BIGINT REFERENCES import_rows(row_id),
    correction_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (invoice_id, version_number)
);

CREATE TABLE IF NOT EXISTS data_revision (
    singleton_id INTEGER PRIMARY KEY DEFAULT 1 CHECK (singleton_id = 1),
    revision BIGINT NOT NULL DEFAULT 0
);
INSERT INTO data_revision(singleton_id, revision) VALUES (1, 0)
ON CONFLICT (singleton_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS model_versions (
    model_id BIGSERIAL PRIMARY KEY,
    model_name TEXT NOT NULL,
    file_hash CHAR(64) NOT NULL UNIQUE,
    settings JSONB NOT NULL,
    training_description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS detection_runs (
    run_id BIGSERIAL PRIMARY KEY,
    model_id BIGINT NOT NULL REFERENCES model_versions(model_id),
    input_revision BIGINT NOT NULL,
    candidate_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES detection_runs(run_id),
    version_a_id BIGINT NOT NULL REFERENCES invoice_versions(version_id),
    version_b_id BIGINT NOT NULL REFERENCES invoice_versions(version_id),
    model_score DOUBLE PRECISION NOT NULL CHECK (model_score BETWEEN 0 AND 1),
    is_flagged BOOLEAN NOT NULL,
    exact_rule BOOLEAN NOT NULL,
    fuzzy_rule BOOLEAN NOT NULL,
    feature_values JSONB NOT NULL,
    decision_path JSONB NOT NULL,
    CHECK (version_a_id < version_b_id),
    UNIQUE (run_id, version_a_id, version_b_id)
);

CREATE TABLE IF NOT EXISTS review_decisions (
    decision_id BIGSERIAL PRIMARY KEY,
    prediction_id BIGINT NOT NULL REFERENCES predictions(prediction_id),
    outcome TEXT NOT NULL CHECK (outcome IN ('CONFIRM_DUPLICATE','KEEP_BOTH','DEFER')),
    retained_invoice_id BIGINT REFERENCES invoices(invoice_id),
    excluded_invoice_id BIGINT REFERENCES invoices(invoice_id),
    reviewer_name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    input_revision BIGINT NOT NULL,
    CHECK (retained_invoice_id IS DISTINCT FROM excluded_invoice_id),
    CHECK ((outcome = 'CONFIRM_DUPLICATE' AND retained_invoice_id IS NOT NULL AND excluded_invoice_id IS NOT NULL)
        OR (outcome <> 'CONFIRM_DUPLICATE' AND retained_invoice_id IS NULL AND excluded_invoice_id IS NULL))
);

CREATE TABLE IF NOT EXISTS active_exclusions (
    excluded_invoice_id BIGINT PRIMARY KEY REFERENCES invoices(invoice_id),
    retained_invoice_id BIGINT NOT NULL REFERENCES invoices(invoice_id),
    decision_id BIGINT NOT NULL UNIQUE REFERENCES review_decisions(decision_id),
    CHECK (excluded_invoice_id <> retained_invoice_id)
);

CREATE TABLE IF NOT EXISTS report_snapshots (
    snapshot_id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    data_revision BIGINT NOT NULL,
    filter_settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    included_total NUMERIC(16,2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS snapshot_items (
    snapshot_id BIGINT NOT NULL REFERENCES report_snapshots(snapshot_id),
    version_id BIGINT NOT NULL REFERENCES invoice_versions(version_id),
    is_included BOOLEAN NOT NULL,
    amount NUMERIC(14,2) NOT NULL,
    PRIMARY KEY (snapshot_id, version_id)
);

CREATE INDEX IF NOT EXISTS ix_invoices_supplier ON invoices(supplier_id);
CREATE INDEX IF NOT EXISTS ix_versions_normalized ON invoice_versions(normalized_number);
CREATE INDEX IF NOT EXISTS ix_versions_date ON invoice_versions(invoice_date);
CREATE INDEX IF NOT EXISTS ix_predictions_run_flagged ON predictions(run_id, is_flagged);
CREATE INDEX IF NOT EXISTS ix_reviews_prediction ON review_decisions(prediction_id);
CREATE INDEX IF NOT EXISTS ix_snapshots_created ON report_snapshots(created_at DESC);

-- Reject comparisons between two versions of the same invoice.
CREATE OR REPLACE FUNCTION reject_same_invoice_prediction()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    a_invoice BIGINT;
    b_invoice BIGINT;
BEGIN
    SELECT invoice_id INTO a_invoice FROM invoice_versions WHERE version_id = NEW.version_a_id;
    SELECT invoice_id INTO b_invoice FROM invoice_versions WHERE version_id = NEW.version_b_id;
    IF a_invoice = b_invoice THEN
        RAISE EXCEPTION 'An invoice cannot be compared to itself';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_prediction_distinct_invoice ON predictions;
CREATE TRIGGER trg_prediction_distinct_invoice
BEFORE INSERT OR UPDATE ON predictions
FOR EACH ROW EXECUTE FUNCTION reject_same_invoice_prediction();

-- An exclusion may not refer to another excluded invoice as its retained copy.
CREATE OR REPLACE FUNCTION reject_excluded_retained_invoice()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM active_exclusions
        WHERE excluded_invoice_id = NEW.retained_invoice_id
    ) THEN
        RAISE EXCEPTION 'An excluded invoice cannot be retained by another decision';
    END IF;
    IF EXISTS (
        SELECT 1 FROM active_exclusions
        WHERE retained_invoice_id = NEW.excluded_invoice_id
    ) THEN
        RAISE EXCEPTION 'An already-retained invoice cannot be excluded while referenced';
    END IF;
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS trg_active_exclusion_guard ON active_exclusions;
CREATE TRIGGER trg_active_exclusion_guard
BEFORE INSERT OR UPDATE ON active_exclusions
FOR EACH ROW EXECUTE FUNCTION reject_excluded_retained_invoice();
