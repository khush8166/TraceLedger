from scripts.train_model import evaluate, make_examples
from traceledger.features import FEATURE_NAMES, explain_path
from sklearn.tree import DecisionTreeClassifier


def test_family_examples_and_decision_path():
    data = make_examples(groups=20, seed=11)
    assert len(data) == 240
    assert data.label.sum() == 140
    training = data[data.candidate]
    tree = DecisionTreeClassifier(max_depth=3, random_state=11)
    tree.fit(training[FEATURE_NAMES], training.label)
    row = training.iloc[0]
    features = {name: float(row[name]) for name in FEATURE_NAMES}
    path = explain_path(tree, features)
    for condition in path:
        left = condition["actual"]
        right = condition["threshold"]
        assert left <= right + .000001 if condition["operator"] == "<=" else left > right - .000001


def test_metrics():
    import numpy as np
    result = evaluate(np.array([0, 1, 1, 0]), np.array([0, 1, 0, 0]))
    assert result["true_positives"] == 1
    assert result["false_negatives"] == 1
    assert result["precision"] == 1
