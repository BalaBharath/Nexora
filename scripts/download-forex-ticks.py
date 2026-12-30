from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.app.core import config
from apps.api.app.domain.instruments import get_instruments
from apps.api.app.providers.dukascopy_s3 import DukascopyS3Provider
from apps.api.app.services.tick_ingestion import ingest_dukascopy_range


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Resumable Dukascopy historical daily-tick ingestion into Nexora's Parquet archive."
    )
    parser.add_argument("--symbol", choices=[item["symbol"] for item in get_instruments()])
    parser.add_argument("--all-pairs", action="store_true", help="Process all seven active pairs for the specified date window")
    parser.add_argument("--start-date", type=parse_date)
    parser.add_argument("--end-date", type=parse_date)
    parser.add_argument("--max-days", type=int, default=3, help="Safety limit for inclusive calendar-day requests (default 3; maximum 31)")
    parser.add_argument("--plan-only", action="store_true", help="Print the planned request count without connecting to S3")
    parser.add_argument("--list-instruments", action="store_true", help="List available S3 instrument prefixes (makes a Requester Pays LIST request)")
    parser.add_argument("--acknowledge-requester-pays", action="store_true", help="Acknowledge that AWS Requester Pays charges may apply")
    parser.add_argument("--confirm-data-rights", action="store_true", help="Confirm you reviewed Dukascopy's applicable data-use terms")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_instruments:
        if args.plan_only:
            parser.error("--list-instruments cannot be combined with --plan-only")
        if not args.acknowledge_requester_pays or not args.confirm_data_rights:
            parser.error("--list-instruments requires --acknowledge-requester-pays and --confirm-data-rights")
        if not config.DUKASCOPY_S3_ENABLED or not config.DUKASCOPY_DATA_TERMS_CONFIRMED:
            parser.error("Enable NEXORA_DUKASCOPY_S3_ENABLED and confirm NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED in local .env first")
        try:
            for name in DukascopyS3Provider().list_instruments():
                print(name)
            return 0
        except Exception as exc:
            print(f"S3 instrument listing failed: {exc}", file=sys.stderr)
            return 1

    if not args.symbol and not args.all_pairs:
        parser.error("Choose --symbol PAIR or --all-pairs")
    if args.symbol and args.all_pairs:
        parser.error("Choose either --symbol or --all-pairs, not both")
    if not args.start_date or not args.end_date:
        parser.error("--start-date and --end-date are required")
    if args.end_date < args.start_date:
        parser.error("--end-date must be on or after --start-date")
    day_count = (args.end_date - args.start_date).days + 1
    if args.max_days < 1 or args.max_days > 31 or day_count > args.max_days:
        parser.error(f"Requested {day_count} calendar days; --max-days must be 1..31 and at least the requested range")

    symbols = [item["symbol"] for item in get_instruments()] if args.all_pairs else [args.symbol]
    print("NEXORA HISTORICAL TICK INGESTION PLAN")
    print(f"Provider: Dukascopy S3 ({config.DUKASCOPY_S3_BUCKET}, {config.DUKASCOPY_S3_REGION})")
    print(f"Pairs: {', '.join(symbols)}")
    print(f"Date window: {args.start_date} through {args.end_date} (inclusive)")
    print(f"Maximum daily objects: {len(symbols) * day_count}")
    print("Archive: .data/raw_ticks/ and .data/ticks/ (Parquet)")
    print("No live feed, strategy execution or broker orders are involved.")
    if args.plan_only:
        return 0

    if not args.acknowledge_requester_pays or not args.confirm_data_rights:
        parser.error("A download requires --acknowledge-requester-pays and --confirm-data-rights")
    if not config.DUKASCOPY_S3_ENABLED or not config.DUKASCOPY_DATA_TERMS_CONFIRMED:
        parser.error("Enable NEXORA_DUKASCOPY_S3_ENABLED=true and NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED=true in local .env after reviewing applicable terms")

    failed = 0
    for symbol in symbols:
        try:
            result = ingest_dukascopy_range(symbol, args.start_date, args.end_date)
            print(result)
            failed += result["failed_days"]
        except Exception as exc:
            failed += 1
            print(f"{symbol}: FAILED: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
