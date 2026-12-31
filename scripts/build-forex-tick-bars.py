from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.app.domain.instruments import get_instruments
from apps.api.app.services.tick_bars import TIMEFRAME_MS, build_tick_bars_range


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build UTC bid/ask/mid/spread bars from the local normalized tick archive. No network access."
    )
    parser.add_argument("--symbol", choices=[item["symbol"] for item in get_instruments()])
    parser.add_argument("--all-pairs", action="store_true")
    parser.add_argument("--start-date", type=parse_date, required=True)
    parser.add_argument("--end-date", type=parse_date, required=True)
    parser.add_argument("--timeframes", nargs="+", choices=list(TIMEFRAME_MS), default=["1m", "5m", "15m", "1h", "4h", "1d"])
    parser.add_argument("--max-days", type=int, default=3)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild derived bar files even when manifests match")
    args = parser.parse_args()

    if bool(args.symbol) == bool(args.all_pairs):
        parser.error("Choose exactly one of --symbol PAIR or --all-pairs")
    if args.end_date < args.start_date:
        parser.error("--end-date must be on or after --start-date")
    days = (args.end_date - args.start_date).days + 1
    if args.max_days < 1 or args.max_days > 31 or days > args.max_days:
        parser.error(f"Requested {days} days; --max-days must be 1..31 and at least the requested range")

    symbols = [item["symbol"] for item in get_instruments()] if args.all_pairs else [args.symbol]
    print("NEXORA LOCAL TICK-BAR BUILD PLAN")
    print(f"Pairs: {', '.join(symbols)}")
    print(f"UTC date window: {args.start_date} through {args.end_date} (inclusive)")
    print(f"Timeframes: {', '.join(args.timeframes)}")
    print(f"Maximum derived datasets: {len(symbols) * days * len(args.timeframes)}")
    print("Source: .data/ticks/ Parquet archive. Network/API calls: none.")
    if args.plan_only:
        return 0

    failures = 0
    for symbol in symbols:
        try:
            result = build_tick_bars_range(
                symbol, args.start_date, args.end_date, args.timeframes,
                force_rebuild=args.rebuild,
            )
            print(result)
            failures += result["failed"]
        except Exception as exc:
            failures += 1
            print(f"{symbol}: FAILED: {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
