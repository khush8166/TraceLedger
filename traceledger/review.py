from traceledger.db import connect, increment_revision, lock_revision
from traceledger.reports import current_totals, save_snapshot


class StalePreviewError(ValueError):
    pass


def _pair(conn, prediction_id):
    pair = conn.execute("""
        SELECT p.prediction_id,
               a.version_id AS version_a_id,a.invoice_id AS invoice_a_id,
               a.version_number AS a_version, a.invoice_date AS date_a,a.gross_amount AS amount_a,
               b.version_id AS version_b_id,b.invoice_id AS invoice_b_id,
               b.version_number AS b_version,b.invoice_date AS date_b,b.gross_amount AS amount_b,
               ia.supplier_id,ia.current_version AS current_a,ib.current_version AS current_b
        FROM predictions p
        JOIN invoice_versions a ON a.version_id=p.version_a_id
        JOIN invoice_versions b ON b.version_id=p.version_b_id
        JOIN invoices ia ON ia.invoice_id=a.invoice_id
        JOIN invoices ib ON ib.invoice_id=b.invoice_id
        WHERE p.prediction_id=%s AND p.is_flagged
    """, (prediction_id,)).fetchone()
    if not pair:
        raise ValueError("Flagged prediction not found")
    if pair["a_version"] != pair["current_a"] or pair["b_version"] != pair["current_b"]:
        raise StalePreviewError("One of the invoices was corrected. Run detection again.")
    if pair["invoice_a_id"] == pair["invoice_b_id"]:
        raise ValueError("Cannot compare an invoice to itself")
    return pair


def _validate_choice(conn, pair, excluded_id, retained_id):
    if {excluded_id, retained_id} != {pair["invoice_a_id"], pair["invoice_b_id"]}:
        raise ValueError("The retained and excluded records must be the two invoices in this alert")
    existing = conn.execute("""
        SELECT excluded_invoice_id FROM active_exclusions
        WHERE excluded_invoice_id IN (%s,%s)
    """, (excluded_id, retained_id)).fetchall()
    if existing:
        raise ValueError("An invoice in this pair has already been excluded")
    decided = conn.execute("""
        SELECT 1 FROM review_decisions d
        JOIN predictions p ON p.prediction_id=d.prediction_id
        WHERE p.version_a_id=%s AND p.version_b_id=%s
          AND d.outcome IN ('CONFIRM_DUPLICATE','KEEP_BOTH')
        LIMIT 1
    """, (pair["version_a_id"], pair["version_b_id"])).fetchone()
    if decided:
        raise ValueError("This version pair already has a final review decision")


def preview_exclusion(prediction_id, retained_id):
    with connect() as conn:
        revision = lock_revision(conn)
        pair = _pair(conn, prediction_id)
        excluded_id = pair["invoice_b_id"] if retained_id == pair["invoice_a_id"] else pair["invoice_a_id"]
        _validate_choice(conn, pair, excluded_id, retained_id)
        excluded = conn.execute("""
            SELECT i.invoice_id, i.supplier_id, s.supplier_name,
                   v.gross_amount,TO_CHAR(DATE_TRUNC('month',v.invoice_date),'YYYY-MM') AS month
            FROM invoices i JOIN suppliers s ON s.supplier_id=i.supplier_id
            JOIN invoice_versions v ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
            WHERE i.invoice_id=%s
        """, (excluded_id,)).fetchone()
        month_total = conn.execute("""
            SELECT COALESCE(SUM(v.gross_amount),0) AS total
            FROM invoices i JOIN invoice_versions v
                 ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
            LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
            WHERE e.excluded_invoice_id IS NULL AND TO_CHAR(v.invoice_date,'YYYY-MM')=%s
        """, (excluded["month"],)).fetchone()["total"]
        supplier_total = conn.execute("""
            SELECT COALESCE(SUM(v.gross_amount),0) AS total
            FROM invoices i JOIN invoice_versions v
                 ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
            LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
            WHERE e.excluded_invoice_id IS NULL AND i.supplier_id=%s
        """, (excluded["supplier_id"],)).fetchone()["total"]
        total = current_totals(conn)["total"]
        reduction = excluded["gross_amount"]
        return {
            "prediction_id": prediction_id, "revision": revision,
            "retained_id": retained_id, "excluded_id": excluded_id,
            "month": excluded["month"], "supplier": excluded["supplier_name"],
            "before_month": month_total, "after_month": month_total-reduction,
            "before_supplier": supplier_total, "after_supplier": supplier_total-reduction,
            "before_all": total, "after_all": total-reduction,
            "reduction": reduction
        }


def approve_exclusion(preview, reviewer, note="", simulate_failure=False):
    if not reviewer.strip():
        raise ValueError("Reviewer name is required")
    with connect() as conn:
        revision = lock_revision(conn)
        if revision != preview["revision"]:
            raise StalePreviewError("The database changed after preview. Generate a new preview.")
        pair = _pair(conn, preview["prediction_id"])
        _validate_choice(conn, pair, preview["excluded_id"], preview["retained_id"])
        # Recalculate the impact after taking the revision lock; do not trust client totals.
        excluded_amount = pair["amount_a"] if preview["excluded_id"] == pair["invoice_a_id"] else pair["amount_b"]
        if excluded_amount != preview["reduction"]:
            raise StalePreviewError("The report amount changed. Generate a new preview.")
        before_snapshot = save_snapshot(conn, f"Before approval: prediction {preview['prediction_id']}")
        decision_id = conn.execute("""
            INSERT INTO review_decisions(prediction_id,outcome,retained_invoice_id,
                                         excluded_invoice_id,reviewer_name,notes,input_revision)
            VALUES (%s,'CONFIRM_DUPLICATE',%s,%s,%s,%s,%s) RETURNING decision_id
        """, (preview["prediction_id"], preview["retained_id"], preview["excluded_id"],
              reviewer.strip(), note.strip(), revision)).fetchone()["decision_id"]
        if simulate_failure:
            raise RuntimeError("Injected failure to check transaction rollback")
        conn.execute("""
            INSERT INTO active_exclusions(excluded_invoice_id,retained_invoice_id,decision_id)
            VALUES (%s,%s,%s)
        """, (preview["excluded_id"], preview["retained_id"], decision_id))
        increment_revision(conn)
        after_snapshot = save_snapshot(conn, f"After approval: prediction {preview['prediction_id']}")
        return {"decision_id": decision_id, "before_snapshot": before_snapshot, "after_snapshot": after_snapshot}


def other_decision(prediction_id, outcome, reviewer, note=""):
    if outcome not in ("KEEP_BOTH", "DEFER"):
        raise ValueError("Invalid outcome")
    if not reviewer.strip():
        raise ValueError("Reviewer name is required")
    with connect() as conn:
        revision = lock_revision(conn)
        pair = _pair(conn, prediction_id)
        _validate_choice(conn, pair, pair["invoice_a_id"], pair["invoice_b_id"])
        decision_id = conn.execute("""
            INSERT INTO review_decisions(prediction_id,outcome,reviewer_name,notes,input_revision)
            VALUES (%s,%s,%s,%s,%s) RETURNING decision_id
        """, (prediction_id, outcome, reviewer.strip(), note.strip(), revision)).fetchone()["decision_id"]
        increment_revision(conn)
        return decision_id


def review_history():
    with connect() as conn:
        return conn.execute("""
            SELECT d.decision_id,d.prediction_id,d.outcome,d.retained_invoice_id,
                   d.excluded_invoice_id,d.reviewer_name,d.notes,d.reviewed_at,d.input_revision
            FROM review_decisions d ORDER BY d.decision_id DESC
        """).fetchall()
