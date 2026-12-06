from pathlib import Path

import joblib
import pandas as pd

from traceledger.db import ROOT, connect
from traceledger.features import FEATURE_NAMES, extract_features, explain_path


def replay():
    with connect() as conn:
        records = conn.execute("""
            SELECT p.prediction_id,p.model_score,p.is_flagged,p.feature_values,p.decision_path,
                   m.file_hash,m.settings,
                   a.invoice_number AS number_a,a.invoice_date AS date_a,a.gross_amount AS amount_a,
                   b.invoice_number AS number_b,b.invoice_date AS date_b,b.gross_amount AS amount_b
            FROM predictions p
            JOIN detection_runs r ON r.run_id=p.run_id
            JOIN model_versions m ON m.model_id=r.model_id
            JOIN invoice_versions a ON a.version_id=p.version_a_id
            JOIN invoice_versions b ON b.version_id=p.version_b_id
        """).fetchall()
    models = {}
    failures = []
    for record in records:
        digest = record["file_hash"]
        if digest not in models:
            saved = ROOT / "artifacts" / "model_history" / f"{digest}.joblib"
            if not saved.exists():
                failures.append(f"Prediction {record['prediction_id']}: archived model file missing")
                continue
            models[digest] = joblib.load(saved)
        model = models[digest]
        calculated_features = extract_features(
            record["number_a"], record["amount_a"], record["date_a"],
            record["number_b"], record["amount_b"], record["date_b"]
        )
        if calculated_features != record["feature_values"]:
            failures.append(f"Prediction {record['prediction_id']}: features differ from source versions")
        score = float(model.predict_proba(pd.DataFrame([record["feature_values"]])[FEATURE_NAMES])[
            0, list(model.classes_).index(1)
        ])
        if abs(score - record["model_score"]) > 1e-9:
            failures.append(f"Prediction {record['prediction_id']}: model score mismatch")
        if explain_path(model, record["feature_values"]) != record["decision_path"]:
            failures.append(f"Prediction {record['prediction_id']}: decision path mismatch")
        expected_flag = score >= record["settings"]["alert_threshold"]
        if expected_flag != record["is_flagged"]:
            failures.append(f"Prediction {record['prediction_id']}: flag mismatch")
    print(f"Checked {len(records)} saved predictions against their invoice versions and archived model files")
    if failures:
        for error in failures:
            print(error)
        raise SystemExit(1)
    print("All saved predictions are reproducible.")


if __name__ == "__main__":
    replay()
