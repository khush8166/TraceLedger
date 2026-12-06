import os

import pytest

TEST_URL = os.getenv("TRACELEDGER_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not TEST_URL, reason="Set TRACELEDGER_TEST_DATABASE_URL for database integration tests")


@pytest.fixture(autouse=True)
def isolated_database(monkeypatch):
    if not TEST_URL:
        return
    if "/traceledger_test" not in TEST_URL.split("?")[0]:
        pytest.fail("Integration tests may run only against a database named traceledger_test")
    monkeypatch.setenv("DATABASE_URL", TEST_URL)
    from traceledger.db import connect, init_schema
    init_schema()
    with connect() as conn:
        conn.execute("""
            TRUNCATE suppliers, import_batches, import_rows, invoices, invoice_versions,
                     model_versions, detection_runs, predictions, review_decisions,
                     active_exclusions, report_snapshots, snapshot_items
            RESTART IDENTITY CASCADE
        """)
        conn.execute("UPDATE data_revision SET revision=0 WHERE singleton_id=1")


CSV = ("source_record_id,supplier_id,supplier_name,invoice_number,invoice_date,gross_amount\n"
       "SRC-1,SUP-1,ABC Supplies,INV-1048,2026-09-10,1250.00\n"
       "SRC-2,SUP-1,ABC Supplies,INV104B,2026-09-11,1250.00\n").encode("utf-8")


def test_import_is_idempotent():
    from traceledger.imports import import_csv
    from traceledger.db import connect
    first = import_csv(CSV, "two_invoices.csv")
    second = import_csv(CSV, "two_invoices.csv")
    assert first["valid"] == 2
    assert second["already_imported"]
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM invoices").fetchone()["n"] == 2


def _prepare_pair():
    from traceledger.imports import import_csv
    from traceledger.detection import run_detection, review_queue
    import_csv(CSV, "two_invoices.csv")
    result = run_detection()
    assert result["flagged"] >= 1
    pair = review_queue()[0]
    return pair


def test_review_rollback_snapshots_and_correction():
    from traceledger.db import connect
    from traceledger.review import approve_exclusion, preview_exclusion
    from traceledger.invoices import correct_invoice
    from traceledger.reports import list_snapshots, reports
    pair = _prepare_pair()
    preview = preview_exclusion(pair["prediction_id"], pair["invoice_a_id"])
    assert preview["before_all"] == 2500
    assert preview["after_all"] == 1250
    with pytest.raises(RuntimeError, match="Injected failure"):
        approve_exclusion(preview, "Database test", simulate_failure=True)
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM review_decisions").fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM active_exclusions").fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM report_snapshots").fetchone()["n"] == 0
    result = approve_exclusion(preview, "Database test", note="Matching bill")
    assert result["decision_id"] > 0
    snapshots = {x["snapshot_id"]: x for x in list_snapshots()}
    before = snapshots[result["before_snapshot"]]
    after = snapshots[result["after_snapshot"]]
    assert before["included_total"] == 2500
    assert after["included_total"] == 1250
    correct_invoice(pair["invoice_a_id"], "INV-1048", "2026-09-10", "1300.00", "Corrected amount")
    saved_monthly, _ = reports(result["before_snapshot"])
    assert saved_monthly[0]["total_cad"] == 2500
    current_monthly, _ = reports()
    assert current_monthly[0]["total_cad"] == 1300


def test_stale_preview_is_rejected():
    from traceledger.review import approve_exclusion, preview_exclusion, StalePreviewError
    from traceledger.invoices import correct_invoice
    pair = _prepare_pair()
    preview = preview_exclusion(pair["prediction_id"], pair["invoice_a_id"])
    correct_invoice(pair["invoice_a_id"], "INV-1048", "2026-09-10", "1251.00", "Correction")
    with pytest.raises(StalePreviewError):
        approve_exclusion(preview, "Database test")
