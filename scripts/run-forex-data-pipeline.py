from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.app.core.database import init_db
from apps.api.app.domain.instruments import get_instruments
from apps.api.app.services.data_pipeline import (
    DEFAULT_TIMEFRAMES,
    TIMEFRAME_MS,
    build_data_pipeline_plan,
    run_data_pipeline,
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
            "Plan or execute Nexora's resumable Forex historical-data pipeline. "
            "Planning is the default and makes no network request."
        )
    )
    parser.add_argument("--start-date", required=True, type=parse_date)
    parser.add_argument("--end-date", required=True, type=parse_date)
    parser.add_argument("--symbols", nargs="+", choices=symbols, default=symbols,
                        help="One or more active Forex pairs; defaults to all seven")
    parser.add_argument("--timeframes", nargs="+", choices=list(TIMEFRAME_MS),
                        default=list(DEFAULT_TIMEFRAMES))
    parser.add_argument("--execute", action="store_true",
                        help="Run local bar generation and optional selected stages; without this flag only a plan is printed")
    parser.add_argument("--download", action="store_true",
                        help="Download missing historical tick days from Dukascopy S3 (requires all safety gates)")
    parser.add_argument("--prepare-pit", action="store_true",
                        help="Copy completed local MID OHLC bars into the point-in-time archive in bounded batches")
    parser.add_argument("--source-delay-seconds", type=float, default=1.0)
    parser.add_argument("--acknowledge-requester-pays", action="store_true")
    parser.add_argument("--confirm-data-rights", action="store_true")
    parser.add_argument("--acknowledge-storage-risk", action="store_true",
                        help="Acknowledge that actual local storage growth is uncertain or may be high")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.end_date < args.start_date:
        parser.error("--end-date must be on or after --start-date")
    if args.download and not args.execute:
        parser.error("--download requires --execute")
    if args.download and (not args.acknowledge_requester_pays or not args.confirm_data_rights):
        parser.error("--download requires --acknowledge-requester-pays and --confirm-data-rights")
    if args.acknowledge_storage_risk and not args.download:
        parser.error("--acknowledge-storage-risk is only used with --download")

    init_db()
    if not args.execute:
        plan = build_data_pipeline_plan(
            symbols=args.symbols, start_date=args.start_date, end_date=args.end_date,
            timeframes=args.timeframes, include_pit=args.prepare_pit,
        )
        print(json.dumps(plan, indent=2, sort_keys=True))
        print("PLAN ONLY: no provider network request, download or archive write was performed.")
        return 0

    def progress(item: dict) -> None:
        stage = item.get("stage", "STAGE")
        status = item.get("status", "UNKNOWN")
        symbol = item.get("symbol", "")
        timeframe = item.get("timeframe", "")
        dates = ""
        if item.get("start_date"):
            dates = f" {item['start_date']}..{item.get('end_date', '')}"
        print(f"[{stage}] {status} {symbol} {timeframe}{dates}", flush=True)

    try:
        report = run_data_pipeline(
            symbols=args.symbols, start_date=args.start_date, end_date=args.end_date,
            timeframes=args.timeframes, download_history=args.download,
            prepare_pit=args.prepare_pit,
            acknowledge_requester_pays=args.acknowledge_requester_pays,
            confirm_data_rights=args.confirm_data_rights,
            acknowledge_storage_risk=args.acknowledge_storage_risk,
            source_delay_seconds=args.source_delay_seconds,
            on_step=progress,
        )
    except (ValueError, RuntimeError) as exc:
        print(f"Pipeline stopped before execution: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("status") in {"COMPLETED", "COMPLETED_WITH_GAPS_OR_NO_DATA"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
