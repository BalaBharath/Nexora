from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "apps" / "api" / "app" / "services" / "tick_archive.py"
OLD = "    values = [record.get(name) for name in fields]\n"
NEW = '''    non_nullable_counters = {
        "raw_size_bytes", "tick_count", "valid_tick_count", "invalid_tick_count",
    }
    values = [
        0 if name in non_nullable_counters and record.get(name) is None else record.get(name)
        for name in fields
    ]
'''

if not TARGET.is_file():
    raise SystemExit(f"Required file not found: {TARGET}")

source = TARGET.read_text(encoding="utf-8")
if NEW in source:
    print("Nexora Build 4.5.1 hotfix is already applied.")
elif source.count(OLD) == 1:
    TARGET.write_text(source.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("Applied Nexora Build 4.5.1 successfully.")
    print("Missing tick-manifest counters now default to zero; other fields are unchanged.")
else:
    raise SystemExit(
        "Could not safely identify the expected upsert_tick_day() code. "
        "No file was changed. Inspect tick_archive.py before proceeding."
    )
