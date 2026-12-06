from pathlib import Path
import os

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def connect():
    import psycopg
    from psycopg.rows import dict_row
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is missing. Copy .env.example to .env first.")
    return psycopg.connect(url, row_factory=dict_row)


def init_schema():
    statement = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(statement)


def current_revision(conn):
    return conn.execute("SELECT revision FROM data_revision WHERE singleton_id=1").fetchone()["revision"]


def lock_revision(conn):
    return conn.execute("SELECT revision FROM data_revision WHERE singleton_id=1 FOR UPDATE").fetchone()["revision"]


def increment_revision(conn):
    return conn.execute(
        "UPDATE data_revision SET revision=revision+1 WHERE singleton_id=1 RETURNING revision"
    ).fetchone()["revision"]
