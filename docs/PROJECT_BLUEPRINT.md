# TraceLedger technical blueprint

## A. Design goal

The project investigates whether an interpretable decision tree can identify near-duplicate invoice headers and keep a traceable record of the human decision and the exact financial reports affected.

The application is deliberately restricted to one organization, a single reviewer role, Canadian dollars and invoice-header data. It is not an accounting general ledger, payment processor, OCR system or automated fraud engine.

## B. Runtime architecture

```mermaid
flowchart TB
    R[Reviewer in browser] --> UI[Streamlit app.py]
    UI --> I[CSV import service]
    UI --> D[Detection service]
    UI --> V[Review and reporting service]
    I --> DB[(PostgreSQL in Docker)]
    D --> DB
    V --> DB
    M[Saved decision tree model] --> D
```

The user views Streamlit in a browser. Streamlit executes Python in a local process. Python sends SQL statements to PostgreSQL using Psycopg. There is no separately hosted server or external AI API.

## C. Import process

1. A reviewer selects a CSV file.
2. The application calculates SHA-256 from the original bytes to stop repeat imports.
3. `csv.DictReader` checks the required headers.
4. Each input row is preserved as JSON in `import_rows`.
5. Invalid rows have a stored validation reason and do not create invoices.
6. Valid rows create a supplier if necessary, one stable invoice ID and version 1.
7. A successful import increments `data_revision`.

The original invoice values and source file/row can be found even after later corrections.

## D. Detection process

Candidate selection reduces comparisons to invoice pairs with the same supplier and either dates within 30 days or identical normalized invoice numbers. Because some true duplicate pairs may not qualify, candidate recall must be measured separately.

For every candidate pair, Python calculates three model features:

- `number_similarity`: SequenceMatcher similarity on uppercase alphanumeric invoice numbers, range 0–1.
- `amount_difference`: absolute gross amount difference in CAD.
- `date_difference_days`: absolute number of days between invoice dates.

The two rule baselines are:

- **Exact**: all normalized numbers, amounts and dates match.
- **Fuzzy**: number similarity reaches a validation-tuned threshold, amounts match and dates differ by no more than seven days.

A small `DecisionTreeClassifier` provides the third method. Its score is a model output, not a calibrated financial-risk probability. The program records the actual nodes followed in the trained tree, with observed feature values and split thresholds. Predictions refer to ordered, fixed invoice version IDs, a model version, and a detection run.

## E. Review and transaction process

1. The user selects a flagged pair, and chooses a retained invoice.
2. A preview reads current monthly, supplier and overall totals.
3. The preview records the database revision and selected invoice IDs.
4. On approval, a transaction locks the singleton `data_revision` row using `SELECT ... FOR UPDATE`.
5. The application rejects the operation if the revision differs from the preview, either version is no longer current, or one of the invoices has been excluded or finalized.
6. The transaction creates a before snapshot, the reviewer decision, an active exclusion and a new revision, then creates an after snapshot.
7. PostgreSQL commits the entire operation or rolls back all writes if anything fails.

The included invoice set drives reports. Original invoices are not physically deleted. The unique key on `active_exclusions.excluded_invoice_id` prevents the same invoice being subtracted twice. A database trigger prevents an excluded invoice being used as the retained invoice for another exclusion.

The `KEEP_BOTH` and `DEFER` outcomes also save review records. Neither excludes an invoice. `DEFER` leaves the alert open.

## F. History process

A correction inserts a new `invoice_versions` record and updates `invoices.current_version` to the new version number. Earlier versions stay in place. Old predictions refer to old version IDs. A fresh detection run uses the current versions.

A report snapshot records every currently selected invoice-version ID, its gross amount and its included state. Monthly and supplier totals are reconstructed by grouping those historical snapshot records, rather than recalculating from current invoice versions. This is why an earlier snapshot can remain unchanged after a correction.

## G. Database data dictionary

| Table | Important columns | Reason |
|---|---|---|
| `suppliers` | supplier_id PK, supplier_name | One supplier to many invoices |
| `import_batches` | batch_id PK, file_hash UNIQUE | File identity and import counts |
| `import_rows` | row_id PK, batch_id FK, original_values JSONB, validation_error | Exact source rows and rejected records |
| `invoices` | invoice_id PK, supplier_id FK, source_row_id FK, current_version | Stable identity and current version pointer |
| `invoice_versions` | version_id PK, invoice_id FK, version_number, number, date, amount | Immutable source versions |
| `data_revision` | singleton_id PK, revision | Stale-preview control |
| `model_versions` | model_id PK, file_hash UNIQUE, settings JSONB | Model identity and settings |
| `detection_runs` | run_id PK, model_id FK, input_revision | Provenance of each detection |
| `predictions` | prediction_id PK, run_id FK, version_a_id FK, version_b_id FK, features JSONB, decision_path JSONB | Pair evidence, score and rule comparisons |
| `review_decisions` | decision_id PK, prediction_id FK, outcome, reviewer, input_revision | Append-only human review records |
| `active_exclusions` | excluded_invoice_id PK, retained_invoice_id FK, decision_id FK | Reporting inclusion without deleting invoices |
| `report_snapshots` | snapshot_id PK, data_revision, included_total | Historical report header |
| `snapshot_items` | snapshot_id FK, version_id FK, is_included, amount | Historical membership at version level |

**PostgreSQL constraints:** primary keys prevent duplicate entity IDs; foreign keys prevent broken links; `CHECK(gross_amount > 0)` rejects negative or zero invoice amounts; an ordered version pair prevents duplicate pair direction; a trigger also disallows two versions of the same invoice in one comparison. Unique constraints stop a file from being imported twice and an excluded invoice from being excluded repeatedly.

## H. Evaluation interpretation

Do not compare only the tree score with the two rules on a handpicked group of already-flagged cases. The intended research comparison applies all three methods to the same labeled candidate pairs and counts true duplicates missed by candidate selection as false negatives.

The prototype's Python training generator creates labeled pair families and performs a 60/20/20 split of families. It evaluates a single fixed seed and displays confusion counts, precision, recall and F1. These are synthetic, generated results. For the final experiment, expand to five seeds, stress-set proportions, independent manual label checks and repeated 1k/5k/10k timing measurements.

## I. Conceptual design choices

- PostgreSQL instead of SQL Server: matches the proposal and provides transactions, constraints and JSONB.
- Streamlit instead of React or an ASP.NET API: the proposal only needs one local reviewer and Python-based ML.
- `NUMERIC(14,2)` instead of floating point for stored money: exact cents.
- Stable invoice IDs with separately versioned values: preserves historical evidence.
- A singleton revision with row locking: prevents approval of a preview made before unrelated database changes.
- A unique active exclusion: prevents overlapping alerts from subtracting one invoice twice.
- Real model decision path: the displayed conditions can be replayed against the saved model and features.
