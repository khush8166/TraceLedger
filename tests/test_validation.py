from traceledger.imports import validate

BASE = {
    "source_record_id": "S-1", "supplier_id": "SUP-1", "supplier_name": "Example",
    "invoice_number": "INV-100", "invoice_date": "2026-09-10", "gross_amount": "120.00"
}


def test_valid_row():
    parsed, error = validate(BASE)
    assert error is None
    assert str(parsed["amount"]) == "120.00"


def test_reject_negative_amount():
    row = {**BASE, "gross_amount": "-2.00"}
    assert validate(row)[1] is not None


def test_reject_invalid_date():
    row = {**BASE, "invoice_date": "10/09/26"}
    assert validate(row)[1] is not None


def test_reject_overprecision():
    row = {**BASE, "gross_amount": "120.123"}
    assert validate(row)[1] is not None
