from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "apps" / "api" / "app" / "services" / "historical_replay.py"

OLD = '''    # Include the replay window boundaries whenever the window contains at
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
'''

NEW = '''    # Add window boundaries only for fact-only replay windows. When eligible
    # bars exist, evaluate only actual bar/fact availability instants so the
    # scheduler does not create artificial start/end snapshots.
    time_points = set()
    if fact_rows and not rows:
        time_points.update((start_at, end_at))
    time_points.update(max(row["bar_close_time"], row["available_at"]) for row in rows)
    time_points.update(row["available_at"] for row in fact_rows)
    selected = sorted(value for value in time_points if start_at <= value <= end_at)
'''


def main() -> None:
    if not TARGET.is_file():
        raise SystemExit(
            f"Required file not found: {TARGET}\n"
            "Extract this overlay into the Nexora project root, then rerun."
        )

    raw = TARGET.read_bytes()
    try:
        source = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"Could not decode target as UTF-8: {exc}") from exc

    # Match consistently while preserving the target file's original newline style.
    newline = "\r\n" if "\r\n" in source else "\n"
    normalized = source.replace("\r\n", "\n")
    old = OLD.replace("\r\n", "\n")
    new = NEW.replace("\r\n", "\n")

    if new in normalized:
        print("Nexora Build 0.9.0 Fix 3 is already applied; no changes made.")
        return

    count = normalized.count(old)
    if count != 1:
        raise SystemExit(
            "Could not safely identify the exact Fix 2 replay-time block. "
            f"Expected exactly one match, found {count}. No files were changed.\n"
            "Confirm that Fix 2 is applied on the Build 0.9 debug branch."
        )

    updated = normalized.replace(old, new, 1)
    TARGET.write_bytes(updated.replace("\n", newline).encode("utf-8"))
    print("Nexora Build 0.9.0 Fix 3 applied successfully.")
    print("Changed only: apps/api/app/services/historical_replay.py")
    print("No database, .data, .env, imported market data, or paper records were modified.")


if __name__ == "__main__":
    main()
