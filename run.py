import argparse
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg

from src.build_excel import build_excel
from src.config import DSN, ROOT
from src.export import export_tableau, save_analysis
from src.forecast import forecast
from src.generate_data import generate
from src.load import load_if_changed, validate
from src.optimize import optimize
from src.report import build_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the restaurant operations analysis.")
    parser.add_argument("--reset", action="store_true", help="Replace the restaurant schema and its data.")
    args = parser.parse_args()
    if not os.getenv("DATABASE_URL"):
        compose = subprocess.run(
            ["docker", "compose", "up", "-d", "--wait"], cwd=ROOT, capture_output=True, text=True,
        )
        if compose.returncode:
            raise SystemExit(compose.stderr.strip() or compose.stdout.strip())
    print("PostgreSQL ready", flush=True)
    data = ROOT / "data"
    results = ROOT / "docs" / "query_results"
    tableau = ROOT / "tableau" / "data"
    with psycopg.connect(DSN) as conn:
        with TemporaryDirectory() as work:
            staged = Path(work)
            generate(staged)
            with conn.transaction():
                loaded = load_if_changed(conn, staged, args.reset)
                if not loaded:
                    validate(conn)
            shutil.copytree(staged, data, dirs_exist_ok=True)
        print("Loaded synthetic data" if loaded else "Skipped load because the data hash matches", flush=True)
        print("Passed data validation", flush=True)
        save_analysis(conn, results)
        print("Saved 22 analysis queries", flush=True)
        export_tableau(conn, tableau)
        print("Exported Tableau CSVs", flush=True)
        predictions, metrics = forecast(conn, tableau)
        metrics.to_csv(ROOT / "docs" / "forecast_metrics.csv", index=False)
        print("Evaluated holdout forecasts", flush=True)
        comparison = optimize(conn, predictions, tableau, ROOT / "docs")
        print("Saved holdout roster results", flush=True)
        build_excel(conn, ROOT / "excel" / "restaurant_analysis.xlsx")
        print("Built Excel workbook", flush=True)
        build_report(results, ROOT / "docs" / "management_report.md", metrics, comparison)
        print("Built management report", flush=True)


if __name__ == "__main__":
    main()
