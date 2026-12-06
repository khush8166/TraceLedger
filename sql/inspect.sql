-- Imported invoices and their current versions
SELECT i.invoice_id, i.source_record_id, s.supplier_name,
       v.invoice_number, v.version_number, v.invoice_date, v.gross_amount
FROM invoices i
JOIN suppliers s ON s.supplier_id = i.supplier_id
JOIN invoice_versions v ON v.invoice_id = i.invoice_id
                       AND v.version_number = i.current_version
ORDER BY i.invoice_id;

-- Compare active inclusion and review decisions
SELECT e.excluded_invoice_id, e.retained_invoice_id,
       d.reviewer_name, d.reviewed_at
FROM active_exclusions e
JOIN review_decisions d ON d.decision_id = e.decision_id;

-- Show immutable invoice version history
SELECT invoice_id, version_number, invoice_number, invoice_date, gross_amount, created_at
FROM invoice_versions
ORDER BY invoice_id, version_number;

-- Show saved report snapshots
SELECT snapshot_id, title, data_revision, included_total, created_at
FROM report_snapshots ORDER BY snapshot_id;
