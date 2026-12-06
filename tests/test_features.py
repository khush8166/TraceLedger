from datetime import date
from decimal import Decimal

from traceledger.features import extract_features, exact_rule, fuzzy_rule, normalize_invoice_number, is_candidate


def test_normalization():
    assert normalize_invoice_number(" inv-1048 ") == "INV1048"
    assert normalize_invoice_number("inv 10.48") == "INV1048"


def test_features_and_rules():
    same = extract_features("INV-1048", Decimal("1250.00"), date(2026, 9, 10),
                            "INV1048", Decimal("1250.00"), date(2026, 9, 10))
    assert same["number_similarity"] == 1
    assert exact_rule(same)
    near = extract_features("INV-1048", "1250.00", "2026-09-10",
                            "INV104B", "1250.00", "2026-09-11")
    assert near["date_difference_days"] == 1
    assert not exact_rule(near)
    assert fuzzy_rule(near, .8)


def test_candidate_selection():
    assert is_candidate("INV-100", "2026-01-01", "INV100", "2026-06-01")
    assert not is_candidate("INV-100", "2026-01-01", "INV999", "2026-06-01")
