import re
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher

FEATURE_NAMES = ["number_similarity", "amount_difference", "date_difference_days"]


def normalize_invoice_number(value):
    return re.sub(r"[^A-Z0-9]", "", str(value).upper())


def extract_features(number_a, amount_a, date_a, number_b, amount_b, date_b):
    left = normalize_invoice_number(number_a)
    right = normalize_invoice_number(number_b)
    similarity = SequenceMatcher(None, left, right).ratio()
    amount_difference = abs(Decimal(str(amount_a)) - Decimal(str(amount_b)))
    if not isinstance(date_a, date):
        date_a = date.fromisoformat(str(date_a))
    if not isinstance(date_b, date):
        date_b = date.fromisoformat(str(date_b))
    return {
        "number_similarity": round(similarity, 6),
        "amount_difference": float(amount_difference),
        "date_difference_days": abs((date_a - date_b).days),
    }


def exact_rule(features):
    return (features["number_similarity"] == 1
            and features["amount_difference"] == 0
            and features["date_difference_days"] == 0)


def fuzzy_rule(features, similarity_threshold=0.85):
    return (features["number_similarity"] >= similarity_threshold
            and features["amount_difference"] == 0
            and features["date_difference_days"] <= 7)


def is_candidate(number_a, date_a, number_b, date_b):
    if not isinstance(date_a, date):
        date_a = date.fromisoformat(str(date_a))
    if not isinstance(date_b, date):
        date_b = date.fromisoformat(str(date_b))
    return (abs((date_a - date_b).days) <= 30
            or normalize_invoice_number(number_a) == normalize_invoice_number(number_b))


def explain_path(tree, features):
    import pandas as pd
    sample = pd.DataFrame([{key: features[key] for key in FEATURE_NAMES}])[FEATURE_NAMES]
    nodes = tree.decision_path(sample).indices
    explanation = []
    for node in nodes:
        feature_index = int(tree.tree_.feature[node])
        if feature_index < 0:
            continue
        name = FEATURE_NAMES[feature_index]
        threshold = float(tree.tree_.threshold[node])
        actual = float(features[name])
        operator = "<=" if actual <= threshold else ">"
        explanation.append({
            "field": name, "actual": actual,
            "operator": operator, "threshold": round(threshold, 6)
        })
    return explanation
