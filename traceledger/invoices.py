from datetime import date
from decimal import Decimal

from traceledger.db import connect, increment_revision, lock_revision
from traceledger.features import normalize_invoice_number


def list_invoices(limit=300):
    with connect() as conn:
        return conn.execute("""
            SELECT i.invoice_id, i.source_record_id, i.supplier_id, s.supplier_name,
                   v.version_id, v.version_number, v.invoice_number, v.invoice_date,
                   v.gross_amount, b.file_name, ir.row_number
            FROM invoices i JOIN suppliers s ON s.supplier_id=i.supplier_id
            JOIN invoice_versions v ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
            JOIN import_rows ir ON ir.row_id=i.source_row_id
            JOIN import_batches b ON b.batch_id=ir.batch_id
            ORDER BY i.invoice_id DESC LIMIT %s
        """, (limit,)).fetchall()


def correct_invoice(invoice_id, number, invoice_date, amount, note):
    number = str(number).strip()
    if not normalize_invoice_number(number):
        raise ValueError("Provide a valid invoice number")
    parsed_date = date.fromisoformat(str(invoice_date))
    parsed_amount = Decimal(str(amount))
    if not parsed_amount.is_finite() or parsed_amount <= 0 or parsed_amount.as_tuple().exponent < -2:
        raise ValueError("Amount must be positive with at most two decimal places")
    if not str(note).strip():
        raise ValueError("Explain why the invoice is being corrected")
    with connect() as conn:
        lock_revision(conn)
        current = conn.execute(
            "SELECT current_version FROM invoices WHERE invoice_id=%s FOR UPDATE", (invoice_id,)
        ).fetchone()
        if not current:
            raise ValueError("Invoice not found")
        next_version = current["current_version"] + 1
        conn.execute("""
            INSERT INTO invoice_versions(invoice_id,version_number,invoice_number,normalized_number,
                                         invoice_date,gross_amount,correction_note)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (invoice_id, next_version, number, normalize_invoice_number(number),
              parsed_date, parsed_amount, str(note).strip()))
        conn.execute("UPDATE invoices SET current_version=%s WHERE invoice_id=%s", (next_version, invoice_id))
        increment_revision(conn)
    return next_version
