from pathlib import Path

from psycopg import Connection, sql

from src.load import analysis_queries


def export_csv(conn: Connection, query: str, file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    command = sql.SQL("COPY ({}) TO STDOUT WITH (FORMAT CSV, HEADER TRUE)").format(
        sql.SQL(query.strip().rstrip(";")))
    with conn.cursor().copy(command) as copy, file.open("wb") as target:
        for chunk in copy:
            target.write(chunk)


def save_analysis(conn: Connection, directory: Path) -> None:
    for number, query in analysis_queries().items():
        export_csv(conn, query, directory / f"{number}.csv")


def export_tableau(conn: Connection, directory: Path) -> None:
    export_csv(conn, "SELECT * FROM v_sales_lines ORDER BY order_id, product, quantity, revenue, food_cost",
               directory / "sales_lines.csv")
    export_csv(conn, """SELECT h.*, c.weekday_num, c.weekday FROM v_hourly h
                        JOIN calendar c USING (date) ORDER BY h.branch, h.date, h.hour""",
               directory / "hourly.csv")
