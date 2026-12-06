import json

import pandas as pd
from traceledger.db import connect, current_revision, lock_revision
from traceledger.features import FEATURE_NAMES, extract_features, exact_rule, fuzzy_rule, explain_path
from traceledger.modeling import load_model, register_model

CANDIDATES_SQL = """
SELECT a.version_id AS version_a_id, b.version_id AS version_b_id,
       a.invoice_number AS number_a, a.invoice_date AS date_a, a.gross_amount AS amount_a,
       b.invoice_number AS number_b, b.invoice_date AS date_b, b.gross_amount AS amount_b
FROM invoices ia
JOIN invoice_versions a ON a.invoice_id=ia.invoice_id AND a.version_number=ia.current_version
JOIN invoices ib ON ib.supplier_id=ia.supplier_id AND ib.invoice_id>ia.invoice_id
JOIN invoice_versions b ON b.invoice_id=ib.invoice_id AND b.version_number=ib.current_version
WHERE ABS(a.invoice_date-b.invoice_date) <= 30
   OR a.normalized_number=b.normalized_number
"""


def run_detection():
    model, settings, digest = load_model()
    model_id = register_model()
    with connect() as conn:
        revision = current_revision(conn)
        candidates = conn.execute(CANDIDATES_SQL).fetchall()
    if not candidates:
        return {"candidates": 0, "flagged": 0, "run_id": None}
    values = [extract_features(c["number_a"], c["amount_a"], c["date_a"],
                               c["number_b"], c["amount_b"], c["date_b"])
              for c in candidates]
    matrix = pd.DataFrame(values)[FEATURE_NAMES]
    positive_index = list(model.classes_).index(1)
    scores = model.predict_proba(matrix)[:, positive_index]
    prepared = []
    for candidate, features, score in zip(candidates, values, scores):
        a, b = sorted((candidate["version_a_id"], candidate["version_b_id"]))
        prepared.append((a, b, float(score), float(score) >= settings["alert_threshold"],
                         exact_rule(features), fuzzy_rule(features, settings["fuzzy_threshold"]),
                         json.dumps(features), json.dumps(explain_path(model, features))))

    with connect() as conn:
        if lock_revision(conn) != revision:
            raise RuntimeError("Invoices changed during detection. Run detection again.")
        current_model = conn.execute(
            "SELECT file_hash FROM model_versions WHERE model_id=%s", (model_id,)
        ).fetchone()
        if not current_model or current_model["file_hash"] != digest:
            raise RuntimeError("Model version mismatch")
        run_id = conn.execute(
            "INSERT INTO detection_runs(model_id,input_revision,candidate_count) "
            "VALUES (%s,%s,%s) RETURNING run_id", (model_id, revision, len(prepared))
        ).fetchone()["run_id"]
        with conn.cursor() as cur:
            cur.executemany("""
                INSERT INTO predictions(run_id,version_a_id,version_b_id,model_score,is_flagged,
                                       exact_rule,fuzzy_rule,feature_values,decision_path)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
            """, [(run_id, *row) for row in prepared])
    return {"run_id": run_id, "candidates": len(prepared),
            "flagged": sum(row[3] for row in prepared)}


def review_queue():
    with connect() as conn:
        rows = conn.execute("""
            SELECT p.prediction_id, p.model_score, p.exact_rule, p.fuzzy_rule,
                   p.feature_values, p.decision_path,
                   a.invoice_id AS invoice_a_id, a.version_id AS version_a_id,
                   a.invoice_number AS number_a, a.invoice_date AS date_a, a.gross_amount AS amount_a,
                   ia.supplier_id, s.supplier_name, ia.source_record_id AS source_a,
                   bra.file_name AS file_a, ra.row_number AS row_a,
                   b.invoice_id AS invoice_b_id, b.version_id AS version_b_id,
                   b.invoice_number AS number_b, b.invoice_date AS date_b, b.gross_amount AS amount_b,
                   ib.source_record_id AS source_b, brb.file_name AS file_b, rb.row_number AS row_b
            FROM predictions p
            JOIN invoice_versions a ON a.version_id=p.version_a_id
            JOIN invoice_versions b ON b.version_id=p.version_b_id
            JOIN invoices ia ON ia.invoice_id=a.invoice_id AND ia.current_version=a.version_number
            JOIN invoices ib ON ib.invoice_id=b.invoice_id AND ib.current_version=b.version_number
            JOIN suppliers s ON s.supplier_id=ia.supplier_id
            JOIN import_rows ra ON ra.row_id=ia.source_row_id
            JOIN import_batches bra ON bra.batch_id=ra.batch_id
            JOIN import_rows rb ON rb.row_id=ib.source_row_id
            JOIN import_batches brb ON brb.batch_id=rb.batch_id
            WHERE p.is_flagged AND p.run_id=(SELECT MAX(run_id) FROM detection_runs)
              AND NOT EXISTS (SELECT 1 FROM active_exclusions e
                              WHERE e.excluded_invoice_id IN (a.invoice_id,b.invoice_id))
              AND NOT EXISTS (
                   SELECT 1 FROM review_decisions d
                   JOIN predictions old ON old.prediction_id=d.prediction_id
                   WHERE old.version_a_id=p.version_a_id AND old.version_b_id=p.version_b_id
                     AND d.outcome IN ('CONFIRM_DUPLICATE','KEEP_BOTH')
              )
            ORDER BY p.model_score DESC, p.prediction_id
        """).fetchall()
        return rows


def detection_history(limit=200):
    with connect() as conn:
        return conn.execute("""
            SELECT p.prediction_id,r.run_id,r.created_at,r.input_revision,
                   m.model_name,m.file_hash,p.model_score,p.is_flagged,
                   a.invoice_id AS invoice_a_id,a.version_number AS version_a,
                   a.invoice_number AS number_a,b.invoice_id AS invoice_b_id,
                   b.version_number AS version_b,b.invoice_number AS number_b,
                   p.feature_values,p.decision_path
            FROM predictions p
            JOIN detection_runs r ON r.run_id=p.run_id
            JOIN model_versions m ON m.model_id=r.model_id
            JOIN invoice_versions a ON a.version_id=p.version_a_id
            JOIN invoice_versions b ON b.version_id=p.version_b_id
            ORDER BY p.prediction_id DESC LIMIT %s
        """, (limit,)).fetchall()
