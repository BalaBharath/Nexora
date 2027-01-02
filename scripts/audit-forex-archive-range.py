from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.app.domain.instruments import get_instruments
from apps.api.app.services.archive_readiness import (
    DEFAULT_TIMEFRAMES,
    audit_archive_readiness_range,
    build_archive_readiness_plan,
    save_archive_readiness_report,
)


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    symbols = [item["symbol"] for item in get_instruments()]
    parser = argparse.ArgumentParser(
        description=(
            "Plan or audit Nexora's local historical Forex archive across a long date range. "
            "Planning is the default; this command never downloads provider data."
        )
    )
    parser.add_argument("--start-date", required=True, type=parse_date)
    parser.add_argument("--end-date", required=True, type=parse_date)
    parser.add_argument("--symbols", nargs="+", choices=symbols, default=symbols)
    parser.add_argument("--timeframes", nargs="+", choices=list(DEFAULT_TIMEFRAMES),
                        default=list(DEFAULT_TIMEFRAMES))
    parser.add_argument("--provider-id", default="dukascopy_s3")
    parser.add_argument("--audit", action="store_true",
                        help="Run the full read-only checksum/quality audit in sequential 31-day chunks")
    parser.add_argument("--skip-checksums", action="store_true",
                        help="Skip file-content hashing; structural and manifest checks still run")
    parser.add_argument("--max-findings", type=int, default=500,
                        help="Maximum issue examples retained in the final report (0..5000)")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if not args.audit:
            plan = build_archive_readiness_plan(
                symbols=args.symbols, timeframes=args.timeframes,
                start_date=args.start_date, end_date=args.end_date,
                provider_id=args.provider_id,
            )
            print(json.dumps(plan, indent=2, sort_keys=True))
            print("PLAN ONLY: zero provider requests, zero database writes and zero archive writes.")
            return 0

        def progress(item: dict) -> None:
            print(
                f"[AUDIT {item['chunk']}/{item['chunks_total']}] "
                f"{item['start_date']}..{item['end_date']} {item['chunk_status']} "
                f"errors={item['integrity_errors_so_far']} warnings={item['warnings_so_far']}",
                flush=True,
            )

        report = audit_archive_readiness_range(
            symbols=args.symbols, timeframes=args.timeframes,
            start_date=args.start_date, end_date=args.end_date,
            provider_id=args.provider_id,
            verify_checksums=not args.skip_checksums,
            max_findings=args.max_findings,
            on_chunk=progress,
        )
        report_path = save_archive_readiness_report(report)
        report["report_path"] = report_path
        print(json.dumps({
            "status": report["status"],
            "research_ready": report["research_ready"],
            "summary": report["summary"],
            "report_path": report_path,
            "safety": report["safety"],
        }, indent=2, sort_keys=True))
        return 0 if report["status"] == "READY" else 2
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Archive readiness stopped: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
