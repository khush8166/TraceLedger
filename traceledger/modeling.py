import hashlib
import json
from pathlib import Path

import joblib
from traceledger.db import ROOT, connect
from traceledger.features import FEATURE_NAMES

MODEL_PATH = ROOT / "artifacts" / "decision_tree.joblib"
SETTINGS_PATH = ROOT / "artifacts" / "evaluation.json"


def load_model():
    if not MODEL_PATH.exists() or not SETTINGS_PATH.exists():
        raise FileNotFoundError("Train the model first: python -m scripts.train_model")
    model = joblib.load(MODEL_PATH)
    settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    if list(model.feature_names_in_) != FEATURE_NAMES:
        raise ValueError("Saved model features do not match the application features")
    digest = hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest()
    return model, settings, digest


def register_model():
    model, settings, digest = load_model()
    config = {
        "features": FEATURE_NAMES,
        "depth": settings["selected_depth"],
        "leaf": settings["selected_leaf"],
        "alert_threshold": settings["alert_threshold"],
        "fuzzy_threshold": settings["fuzzy_threshold"],
        "seed": settings["seed"]
    }
    with connect() as conn:
        existing = conn.execute(
            "SELECT model_id FROM model_versions WHERE file_hash=%s", (digest,)
        ).fetchone()
        if existing:
            return existing["model_id"]
        return conn.execute("""
            INSERT INTO model_versions(model_name,file_hash,settings,training_description)
            VALUES (%s,%s,%s::jsonb,%s) RETURNING model_id
        """, ("Decision Tree v1", digest, json.dumps(config),
              "Synthetic pair families split 60/20/20 by family before generating model examples")
        ).fetchone()["model_id"]
