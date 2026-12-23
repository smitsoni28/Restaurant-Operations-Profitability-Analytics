import re
from hashlib import sha256
from pathlib import Path

from psycopg import Connection, sql

from src.config import ROOT

TABLES = ("branches", "products", "ingredients", "recipes", "employees", "employee_skills", "availability", "calendar",
          "shifts", "orders", "order_items", "inventory")


def read_sql(filename: str) -> str:
    return (ROOT / "sql" / filename).read_text(encoding="utf-8")


def load(conn: Connection, directory: Path) -> None:
    for table in TABLES:
        command = sql.SQL("COPY {} FROM STDIN WITH (FORMAT CSV, HEADER MATCH)").format(sql.Identifier(table))
        with (directory / f"{table}.csv").open("rb") as source, conn.cursor().copy(command) as copy:
            while chunk := source.read(1024 * 1024):
                copy.write(chunk)


def load_if_changed(conn: Connection, directory: Path, reset: bool = False) -> bool:
    digest = sha256()
    for table in TABLES:
        digest.update(sha256((directory / f"{table}.csv").read_bytes()).digest())
    fingerprint = digest.hexdigest()
    # Serialize the hash check and schema changes within the caller's transaction.
    conn.execute("SELECT pg_advisory_xact_lock(2758031332)")
    exists, manifest = conn.execute("""
        SELECT to_regnamespace('restaurant') IS NOT NULL, to_regclass('restaurant.load_manifest') IS NOT NULL
    """).fetchone()
    if not reset and exists:
        saved = conn.execute("SELECT data_hash FROM restaurant.load_manifest").fetchone() if manifest else None
        if saved != (fingerprint,):
            raise SystemExit("Existing restaurant data differs or has no load hash. Use python run.py --reset to replace it.")
        conn.execute("SET search_path = restaurant, public")
        return False
    if reset and exists:
        conn.execute("DROP SCHEMA restaurant CASCADE")
    conn.execute(read_sql("schema.sql"))
    load(conn, directory)
    conn.execute(read_sql("views.sql"))
    validate(conn)
    conn.execute("INSERT INTO load_manifest VALUES (true, %s)", (fingerprint,))
    return True


def validate(conn: Connection) -> None:
    for check, query in enumerate(read_sql("data_validation.sql").strip().rstrip(";").split(";"), 1):
        # Read only one failure so validation never dumps source records.
        if conn.execute(query).fetchone() is not None:
            raise RuntimeError(f"Data validation check {check} failed")


def analysis_queries() -> dict[str, str]:
    parts = re.split(r"^-- (Q\d{2}):[^\n]*\n", read_sql("business_analysis.sql"), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))
