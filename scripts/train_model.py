import json
import random
import hashlib
import shutil
from datetime import date, timedelta
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import precision_recall_fscore_support
from sklearn.tree import DecisionTreeClassifier

from traceledger.db import ROOT
from traceledger.features import FEATURE_NAMES, extract_features, exact_rule, fuzzy_rule, is_candidate
from traceledger.modeling import MODEL_PATH, SETTINGS_PATH


def make_examples(groups=900, seed=42):
    rng = random.Random(seed)
    results = []
    for group in range(groups):
        base_number = f"INV-{1000 + group}"
        amount = rng.randrange(100, 3000)
        start = date(2026, 1, 1) + timedelta(days=rng.randrange(240))
        base = (base_number, amount, start)
        patterns = [
            (base_number, amount, start),
            (base_number.replace("-", ""), amount, start + timedelta(days=1)),
            (base_number[:-1] + "B", amount, start + timedelta(days=1)),
            (base_number[:-1] + "B", amount, start + timedelta(days=2)),
            (base_number[:-1] + "C", amount, start + timedelta(days=1)),
            (base_number, amount + 1, start),
            (base_number[:-1] + "X", amount, start + timedelta(days=45))
        ]
        # A separate bill with similar details is a legitimate negative case.
        negatives = [
            (base_number, amount, start + timedelta(days=29)),
            (base_number[:-1] + "A", amount, start + timedelta(days=1)),
            (f"PO-{10000 + group}", amount + 70, start + timedelta(days=2)),
            (base_number, amount + 250, start + timedelta(days=60)),
            (base_number[:-1] + "B", amount, start + timedelta(days=5))
        ]
        for other in patterns:
            features = extract_features(*base, *other)
            results.append({"family": group, "label": 1, "candidate": is_candidate(base[0], base[2], other[0], other[2]), **features})
        for other in negatives:
            features = extract_features(*base, *other)
            results.append({"family": group, "label": 0, "candidate": is_candidate(base[0], base[2], other[0], other[2]), **features})
    return pd.DataFrame(results)


def evaluate(y_true, y_pred):
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", zero_division=0
    )
    return {
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1": round(float(f1), 4),
        "false_positives": int(((y_pred == 1) & (y_true == 0)).sum()),
        "false_negatives": int(((y_pred == 0) & (y_true == 1)).sum()),
        "true_positives": int(((y_pred == 1) & (y_true == 1)).sum()),
        "true_negatives": int(((y_pred == 0) & (y_true == 0)).sum())
    }


def main():
    seed = 42
    df = make_examples(seed=seed)
    families = sorted(df.family.unique())
    rng = random.Random(seed)
    rng.shuffle(families)
    train_ids = set(families[:int(.6 * len(families))])
    val_ids = set(families[int(.6 * len(families)):int(.8 * len(families))])
    test_ids = set(families[int(.8 * len(families)):])
    train = df[df.family.isin(train_ids) & df.candidate]
    val = df[df.family.isin(val_ids)]
    test = df[df.family.isin(test_ids)]

    # Choose parameters using only validation families, never the test families.
    best = None
    for depth in [3, 4, 5]:
        for leaf in [5, 10, 20]:
            clf = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=leaf, random_state=seed)
            clf.fit(train[FEATURE_NAMES], train.label)
            probability = clf.predict_proba(val[FEATURE_NAMES])[:, list(clf.classes_).index(1)]
            for threshold in [0.5, 0.65, 0.8]:
                prediction = ((probability >= threshold) & val.candidate.to_numpy()).astype(int)
                metrics = evaluate(val.label.to_numpy(), prediction)
                rank = (metrics["f1"], metrics["precision"], -depth)
                if best is None or rank > best[0]:
                    best = (rank, clf, depth, leaf, threshold)
    _, model, depth, leaf, threshold = best

    fuzzy_best = None
    for similarity_threshold in [0.7, 0.8, 0.85, 0.9, 0.95]:
        output = val.apply(lambda r: int(bool(r.candidate) and fuzzy_rule(r, similarity_threshold)), axis=1).to_numpy()
        metrics = evaluate(val.label.to_numpy(), output)
        rank = (metrics["f1"], metrics["precision"])
        if fuzzy_best is None or rank > fuzzy_best[0]:
            fuzzy_best = (rank, similarity_threshold)
    fuzzy_threshold = fuzzy_best[1]

    scores = model.predict_proba(test[FEATURE_NAMES])[:, list(model.classes_).index(1)]
    y_tree = ((scores >= threshold) & test.candidate.to_numpy()).astype(int)
    y_exact = test.apply(lambda r: int(bool(r.candidate) and exact_rule(r)), axis=1).to_numpy()
    y_fuzzy = test.apply(lambda r: int(bool(r.candidate) and fuzzy_rule(r, fuzzy_threshold)), axis=1).to_numpy()
    result = {
        "seed": seed,
        "groups": {"train": len(train_ids), "validation": len(val_ids), "test": len(test_ids)},
        "test_pairs": len(test),
        "candidate_recall": round(float(test[test.label == 1].candidate.mean()), 4),
        "selected_depth": depth,
        "selected_leaf": leaf,
        "alert_threshold": threshold,
        "fuzzy_threshold": fuzzy_threshold,
        "methods": {
            "exact": evaluate(test.label.to_numpy(), y_exact),
            "fuzzy": evaluate(test.label.to_numpy(), y_fuzzy),
            "decision_tree": evaluate(test.label.to_numpy(), y_tree)
        },
        "limitations": (
            "Demonstration experiment with one synthetic seed and constructed pair examples. "
            "Not a real-world accuracy estimate; full five-seed, 10,000-record evaluation remains future work."
        )
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    digest = hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest()
    archive = MODEL_PATH.parent / "model_history" / f"{digest}.joblib"
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        shutil.copyfile(MODEL_PATH, archive)
    SETTINGS_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Saved model:", MODEL_PATH)
    print("Saved evaluation:", SETTINGS_PATH)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
