import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation

from traceledger.db import connect, increment_revision, lock_revision
from traceledger.features import normalize_invoice_number

REQUIRED = {
    "source_record_id", "supplier_id", "supplier_name",
    "invoice_number", "invoice_date", "gross_amount"
}


def validate(row):
    try:
        source_id = str(row["source_record_id"] or "").strip()
        supplier_id = str(row["supplier_id"] or "").strip()
        supplier_name = str(row["supplier_name"] or "").strip()
        invoice_number = str(row["invoice_number"] or "").strip()
        if not source_id or len(source_id) > 80:
            raise ValueError("source_record_id must have 1 to 80 characters")
        if not supplier_id or len(supplier_id) > 30:
            raise ValueError("supplier_id must have 1 to 30 characters")
        if not supplier_name or len(supplier_name) > 150:
            raise ValueError("supplier_name must have 1 to 150 characters")
        if not normalize_invoice_number(invoice_number):
            raise ValueError("invoice_number needs a letter or number")
        parsed_date = date.fromisoformat(str(row["invoice_date"]).strip())
        amount = Decimal(str(row["gross_amount"]).strip())
        if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999.99"):
            raise ValueError("gross_amount must be a positive CAD amount")
        if amount.as_tuple().exponent < -2:
            raise ValueError("gross_amount may have at most two decimal places")
        return {
            "source_id": source_id, "supplier_id": supplier_id,
            "supplier_name": supplier_name, "invoice_number": invoice_number,
            "invoice_date": parsed_date, "amount": amount
        }, None
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        return None, str(exc)


def import_csv(data, filename):
    if len(data) > 5_000_000:
        raise ValueError("The prototype accepts CSV files up to 5 MB")
    digest = hashlib.sha256(data).hexdigest()
    try:
        contents = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Save the CSV using UTF-8 encoding") from exc
    reader = csv.DictReader(io.StringIO(contents))
    if not reader.fieldnames or not REQUIRED.issubset(set(reader.fieldnames)):
        raise ValueError("CSV needs these columns: " + ", ".join(sorted(REQUIRED)))
    rows = list(reader)
    if len(rows) > 20_000:
        raise ValueError("Limit each prototype import to 20,000 rows")
    if not rows:
        raise ValueError("The CSV file is empty")
    if any(None in row for row in rows):
        raise ValueError("One or more rows have more values than the CSV header")

    with connect() as conn:
        lock_revision(conn)
        prior = conn.execute(
            "SELECT batch_id FROM import_batches WHERE file_hash=%s", (digest,)
        ).fetchone()
        if prior:
            return {"already_imported": True, "batch_id": prior["batch_id"], "valid": 0, "invalid": 0, "errors": []}
        batch_id = conn.execute(
            "INSERT INTO import_batches(file_name,file_hash) VALUES (%s,%s) RETURNING batch_id",
            (filename, digest)
        ).fetchone()["batch_id"]
        valid_count = 0
        errors = []
        for row_number, row in enumerate(rows, start=2):
            parsed, error = validate(row)
            source_row_id = conn.execute(
                "INSERT INTO import_rows(batch_id,row_number,original_values,validation_error) "
                "VALUES (%s,%s,%s::jsonb,%s) RETURNING row_id",
                (batch_id, row_number, json.dumps(row), error)
            ).fetchone()["row_id"]
            if error:
                errors.append({"row": row_number, "error": error})
                continue
            conn.execute(
                "INSERT INTO suppliers(supplier_id,supplier_name) VALUES (%s,%s) "
                "ON CONFLICT (supplier_id) DO NOTHING",
                (parsed["supplier_id"], parsed["supplier_name"])
            )
            invoice_id = conn.execute(
                "INSERT INTO invoices(supplier_id,source_record_id,source_row_id) "
                "VALUES (%s,%s,%s) RETURNING invoice_id",
                (parsed["supplier_id"], parsed["source_id"], source_row_id)
            ).fetchone()["invoice_id"]
            conn.execute(
                "INSERT INTO invoice_versions(invoice_id,version_number,invoice_number,normalized_number,"
                "invoice_date,gross_amount,source_row_id) VALUES (%s,1,%s,%s,%s,%s,%s)",
                (invoice_id, parsed["invoice_number"], normalize_invoice_number(parsed["invoice_number"]),
                 parsed["invoice_date"], parsed["amount"], source_row_id)
            )
            valid_count += 1
        conn.execute(
            "UPDATE import_batches SET valid_rows=%s,invalid_rows=%s WHERE batch_id=%s",
            (valid_count, len(errors), batch_id)
        )
        increment_revision(conn)
        return {"already_imported": False, "batch_id": batch_id,
                "valid": valid_count, "invalid": len(errors), "errors": errors}
