from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import a bounded window of historical GDELT GKG 2.1 news metadata into Nexora's point-in-time archive."
    )
    parser.add_argument("--start-date", required=True, help="First UTC date, YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="Last UTC date inclusive, YYYY-MM-DD")
    parser.add_argument("--max-days", type=int, default=3, help="Maximum days in this run (hard cap: 7; default: 3)")
    parser.add_argument("--max-compressed-mb", type=int, default=50, help="Maximum compressed ZIP size per day (hard cap: 50 MB)")
    parser.add_argument("--max-rows-per-day", type=int, default=250000, help="Maximum GKG rows scanned per day")
    parser.add_argument("--max-facts-per-day", type=int, default=1000, help="Maximum relevant facts stored per day")
    parser.add_argument("--plan-only", action="store_true", help="Show source URLs and limits without making any network request")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        start = date.fromisoformat(args.start_date)
        end = date.fromisoformat(args.end_date)
    except ValueError as exc:
        print(f"Invalid date: {exc}", file=sys.stderr)
        return 2
    if start > end or (end - start).days + 1 > min(max(args.max_days, 1), 7):
        print("The selected date window exceeds the configured maximum (hard cap: 7 days).", file=sys.stderr)
        return 2
    if args.plan_only:
        day = start
        while day <= end:
            print(f"https://data.gdeltproject.org/gkg/{day:%Y%m%d}.gkg.csv.zip")
            day += timedelta(days=1)
        print("PLAN ONLY: no network request, download or database write was performed.")
        print(f"Limits: {args.max_compressed_mb} MB compressed/day; {args.max_rows_per_day} rows scanned/day; {args.max_facts_per_day} relevant facts/day.")
        return 0

    from apps.api.app.services.news_macro_connectors import ProviderError, sync_gdelt_gkg_archive
    try:
        result = sync_gdelt_gkg_archive(
            args.start_date, args.end_date, max_days=args.max_days,
            max_compressed_mb=args.max_compressed_mb,
            max_rows_per_day=args.max_rows_per_day,
            max_facts_per_day=args.max_facts_per_day,
        )
    except (ValueError, ProviderError) as exc:
        print(f"Import stopped: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("truncated_days", 0) == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main())
