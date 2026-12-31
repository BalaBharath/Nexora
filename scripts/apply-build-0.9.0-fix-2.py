from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "apps" / "api" / "app" / "services" / "historical_replay.py"

OLD = """    time_points = {max(row["bar_close_time"], row["available_at"]) for row in rows}
    time_points.update(row["available_at"] for row in fact_rows)
    selected = sorted(value for value in time_points if start_at <= value <= end_at)
"""

NEW = """    # Include the replay window boundaries whenever the window contains at
    # least one eligible temporal record. This guarantees an initial snapshot
    # before an in-window publication and a final snapshot at the requested
    # end, even when no bar closes exactly on either boundary.
    if rows or fact_rows:
        time_points = {start_at, end_at}
    else:
        time_points = set()
    time_points.update(max(row["bar_close_time"], row["available_at"]) for row in rows)
    time_points.update(row["available_at"] for row in fact_rows)
    selected = sorted(value for value in time_points if start_at <= value <= end_at)
"""

def main():
    if not TARGET.exists():
        raise SystemExit(f"Required file not found: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    count = source.count(OLD)
    if count == 0:
        if NEW in source:
            print("Build 0.9.0 Fix 2 already applied; no changes made.")
            return
        raise SystemExit(
            "Could not find the expected Build 0.8.0 replay-time block. "
            "No files were changed. Confirm the project is on the Build 0.8.0/0.9.0 baseline."
        )
    if count != 1:
        raise SystemExit(f"Expected exactly one replay-time block, found {count}. No files were changed.")
    TARGET.write_text(source.replace(OLD, NEW), encoding="utf-8", newline="\n")
    print("Nexora Build 0.9.0 Fix 2 applied: replay evaluates window start/end boundaries.")
    print("No database, .data, .env, market archive or paper records were modified.")

if __name__ == "__main__":
    main()
