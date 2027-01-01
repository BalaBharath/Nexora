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
from apps.api.app.services.data_quality import DEFAULT_TIMEFRAMES, audit_historical_tick_archive
from apps.api.app.services.tick_bars import TIMEFRAME_MS


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    symbols = [item["symbol"] for item in get_instruments()]
    parser = argparse.ArgumentParser(
        description=(
            "Read-only audit of local Forex tick and derived-bar archives. "
            "No network requests, archive writes, database writes or broker execution."
        )
    )
    parser.add_argument("--start-date", required=True, type=parse_date)
    parser.add_argument("--end-date", required=True, type=parse_date)
    parser.add_argument("--symbols", nargs="+", choices=symbols, default=symbols,
                        help="One or more active Forex pairs; defaults to all seven")
    parser.add_argument("--timeframes", nargs="+", choices=list(TIMEFRAME_MS),
                        default=list(DEFAULT_TIMEFRAMES))
    parser.add_argument("--provider-id", default="dukascopy_s3")
    parser.add_argument("--skip-checksums", action="store_true",
                        help="Skip raw/Parquet SHA-256 reads; file, schema and manifest checks still run")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.end_date < args.start_date:
        parser.error("--end-date must be on or after --start-date")

    try:
        report = audit_historical_tick_archive(
            symbols=args.symbols, start_date=args.start_date, end_date=args.end_date,
            timeframes=args.timeframes, provider_id=args.provider_id,
            verify_checksums=not args.skip_checksums,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Quality audit stopped: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"QUALITY STATUS: {report['overall_status']}")
    return 1 if report["overall_status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
