from traceledger.db import connect, current_revision, lock_revision


def current_totals(conn):
    return conn.execute("""
        SELECT COALESCE(SUM(v.gross_amount),0) AS total,
               COUNT(*) AS invoice_count
        FROM invoices i
        JOIN invoice_versions v ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
        LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
        WHERE e.excluded_invoice_id IS NULL
    """).fetchone()


def reports(snapshot_id=None):
    with connect() as conn:
        if snapshot_id is None:
            monthly = conn.execute("""
                SELECT TO_CHAR(DATE_TRUNC('month',v.invoice_date),'YYYY-MM') AS month,
                       COUNT(*) AS invoices, SUM(v.gross_amount) AS total_cad
                FROM invoices i
                JOIN invoice_versions v ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
                LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
                WHERE e.excluded_invoice_id IS NULL
                GROUP BY 1 ORDER BY 1
            """).fetchall()
            supplier = conn.execute("""
                SELECT s.supplier_id,s.supplier_name,COUNT(*) AS invoices,
                       SUM(v.gross_amount) AS total_cad
                FROM invoices i JOIN suppliers s ON s.supplier_id=i.supplier_id
                JOIN invoice_versions v ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
                LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
                WHERE e.excluded_invoice_id IS NULL
                GROUP BY s.supplier_id,s.supplier_name ORDER BY total_cad DESC
            """).fetchall()
        else:
            monthly = conn.execute("""
                SELECT TO_CHAR(DATE_TRUNC('month',v.invoice_date),'YYYY-MM') AS month,
                       COUNT(*) AS invoices, SUM(si.amount) AS total_cad
                FROM snapshot_items si
                JOIN invoice_versions v ON v.version_id=si.version_id
                WHERE si.snapshot_id=%s AND si.is_included
                GROUP BY 1 ORDER BY 1
            """, (snapshot_id,)).fetchall()
            supplier = conn.execute("""
                SELECT s.supplier_id,s.supplier_name,COUNT(*) AS invoices,
                       SUM(si.amount) AS total_cad
                FROM snapshot_items si JOIN invoice_versions v ON v.version_id=si.version_id
                JOIN invoices i ON i.invoice_id=v.invoice_id
                JOIN suppliers s ON s.supplier_id=i.supplier_id
                WHERE si.snapshot_id=%s AND si.is_included
                GROUP BY s.supplier_id,s.supplier_name ORDER BY total_cad DESC
            """, (snapshot_id,)).fetchall()
        return monthly, supplier


def save_snapshot(conn, title):
    revision = current_revision(conn)
    total = current_totals(conn)["total"]
    snap_id = conn.execute("""
        INSERT INTO report_snapshots(title,data_revision,included_total)
        VALUES (%s,%s,%s) RETURNING snapshot_id
    """, (title, revision, total)).fetchone()["snapshot_id"]
    conn.execute("""
        INSERT INTO snapshot_items(snapshot_id,version_id,is_included,amount)
        SELECT %s,v.version_id,(e.excluded_invoice_id IS NULL),v.gross_amount
        FROM invoices i JOIN invoice_versions v
        ON v.invoice_id=i.invoice_id AND v.version_number=i.current_version
        LEFT JOIN active_exclusions e ON e.excluded_invoice_id=i.invoice_id
    """, (snap_id,))
    return snap_id


def create_snapshot(title="Manual report snapshot"):
    with connect() as conn:
        lock_revision(conn)
        return save_snapshot(conn, title)


def list_snapshots():
    with connect() as conn:
        return conn.execute("""
            SELECT snapshot_id,title,data_revision,included_total,created_at
            FROM report_snapshots ORDER BY snapshot_id DESC
        """).fetchall()


def snapshot_details(snapshot_id):
    with connect() as conn:
        return conn.execute("""
            SELECT i.invoice_id,i.source_record_id,s.supplier_name,v.version_number,
                   v.invoice_number,v.invoice_date,si.amount,si.is_included
            FROM snapshot_items si
            JOIN invoice_versions v ON v.version_id=si.version_id
            JOIN invoices i ON i.invoice_id=v.invoice_id
            JOIN suppliers s ON s.supplier_id=i.supplier_id
            WHERE si.snapshot_id=%s ORDER BY i.invoice_id
        """, (snapshot_id,)).fetchall()


def overview():
    with connect() as conn:
        result = current_totals(conn)
        return {
            "invoices": conn.execute("SELECT COUNT(*) AS n FROM invoices").fetchone()["n"],
            "batches": conn.execute("SELECT COUNT(*) AS n FROM import_batches").fetchone()["n"],
            "exclusions": conn.execute("SELECT COUNT(*) AS n FROM active_exclusions").fetchone()["n"],
            "review_decisions": conn.execute("SELECT COUNT(*) AS n FROM review_decisions").fetchone()["n"],
            "data_revision": current_revision(conn),
            "included_total": result["total"]
        }
