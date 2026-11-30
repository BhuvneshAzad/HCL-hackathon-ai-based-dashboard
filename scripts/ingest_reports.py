"""Batch-ingest the annual reports listed in ``docs/source_register.csv``.

Usage::

    python scripts/ingest_reports.py                # ingest + index every row with a PDF
    python scripts/ingest_reports.py --metrics      # also validate data/financial_data/curated_metrics.json

Each row needs ``file_name`` pointing to a PDF in ``data/annual_reports/`` (or a sub-folder).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from application.use_cases.ingest_report import IngestRequest  # noqa: E402
from config.container import build_container  # noqa: E402
from domain.exceptions.domain_exceptions import ITInsightError  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", default=str(ROOT / "docs" / "source_register.csv"))
    parser.add_argument("--metrics", action="store_true", help="validate the curated metrics file afterwards")
    args = parser.parse_args()

    container = build_container()
    for message in container.status_messages:
        print(f"[warning] {message}")
    by_symbol = {c.nse_symbol: c.company_id for c in container.report_library.companies()}
    failures = 0
    with open(args.register, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("file_name") or "").strip()
            if not name or name == "TO BE FILLED":
                print(f"[skip] {row.get('company_name')}: no file_name in register")
                continue
            matches = list(container.settings.reports_dir.rglob(name))
            if not matches:
                print(f"[error] {name} not found under {container.settings.reports_dir}")
                failures += 1
                continue
            try:
                result = container.ingest_report.execute(IngestRequest(
                    file_path=str(matches[0]), company_id=by_symbol.get(row["nse_symbol"], row["nse_symbol"]),
                    title=row["report_title"], financial_year=row["financial_year"],
                    source_url=row["source_url"], download_date=row["download_date"]))
                print(f"[ok] {result.report_id}: {result.page_count} pages, {result.chunks_indexed} chunks, "
                      f"{len(result.empty_pages)} empty, printed labels on {result.printed_pages_detected} pages")
            except ITInsightError as exc:
                print(f"[error] {name}: {exc}")
                failures += 1
    if args.metrics:
        summary = container.extract_metrics.load_curated(str(container.settings.curated_metrics_file))
        print(f"[metrics] {summary.validated} validated, {summary.failed} rejected")
        for message in summary.messages:
            print(f"  - {message}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
