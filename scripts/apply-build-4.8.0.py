from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]

def apply_patches(changes):
    staged = {}
    line_endings = {}
    for path, old, new, expected in changes:
        target = ROOT / path
        if not target.is_file():
            raise FileNotFoundError(f"Required file is missing: {path}")
        content = staged.get(path)
        if content is None:
            raw = target.read_bytes().decode("utf-8")
            line_endings[path] = "\r\n" if "\r\n" in raw else "\n"
            content = raw.replace("\r\n", "\n")
        if new in content:
            staged[path] = content
            continue
        count = content.count(old)
        if count != expected:
            raise RuntimeError(
                f"{path}: expected {expected} exact patch point(s), found {count}. "
                "No project files were changed."
            )
        staged[path] = content.replace(old, new, expected)
    for path, content in staged.items():
        target = ROOT / path
        restored = content.replace("\n", line_endings[path])
        temporary = target.with_name(target.name + ".nexora-tmp")
        temporary.write_bytes(restored.encode("utf-8"))
        os.replace(temporary, target)

def main():
    changes = [
        (
            "apps/api/app/services/live_tick_bars.py",
            'TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000}',
            'TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}',
            1,
        ),
        (
            "apps/api/app/services/live_tick_bars.py",
            "lookback = max(1, min(int(lookback_minutes), 1440))",
            "lookback = max(1, min(int(lookback_minutes), 259200))",
            1,
        ),
        (
            "apps/api/app/services/live_intelligence.py",
            'TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000}',
            'TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}',
            1,
        ),
        (
            "apps/api/app/api/live_research.py",
            'Literal["1m", "5m", "15m", "1h"]',
            'Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d"]',
            3,
        ),
        (
            "apps/api/app/api/live_research.py",
            "lookback_minutes: int = Field(default=60, ge=1, le=1440)",
            "lookback_minutes: int = Field(default=60, ge=1, le=259200)",
            1,
        ),
        (
            "apps/dashboard/src/LiveRecorderPanel.tsx",
            "['1m','5m','15m','1h'].map(x => <option key={x}>{x}</option>)",
            "['1m','5m','15m','30m','1h','4h','1d'].map(x => <option key={x}>{x}</option>)",
            1,
        ),
        (
            "apps/dashboard/src/LiveRecorderPanel.tsx",
            "const timeText = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'\n",
            """const timeText = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : '—'
const lookbackForTimeframe = (value: string) => {
  const lookbacks: Record<string, number> = {
    '1m': 180, '5m': 360, '15m': 720, '30m': 1440,
    '1h': 4320, '4h': 20160, '1d': 259200,
  }
  return lookbacks[value] ?? 180
}
""",
            1,
        ),
        (
            "apps/dashboard/src/LiveRecorderPanel.tsx",
            "timeframe, lookback_minutes: 180",
            "timeframe, lookback_minutes: lookbackForTimeframe(timeframe)",
            1,
        ),
        (
            "apps/dashboard/src/LiveIntelligencePanel.tsx",
            "['1m', '5m', '15m', '1h'].map(value => <option key={value}>{value}</option>)",
            "['1m', '5m', '15m', '30m', '1h', '4h', '1d'].map(value => <option key={value}>{value}</option>)",
            1,
        ),
    ]
    required = [
        "apps/api/app/services/live_tick_bars.py",
        "apps/api/app/services/live_intelligence.py",
        "apps/api/app/api/live_research.py",
        "apps/dashboard/src/LiveRecorderPanel.tsx",
        "apps/dashboard/src/LiveIntelligencePanel.tsx",
    ]
    missing = [path for path in required if not (ROOT / path).is_file()]
    if missing:
        raise FileNotFoundError("Missing required project files: " + ", ".join(missing))
    apply_patches(changes)
    print("Applied Nexora Build 4.8.0 successfully.")
    print("Added live 30m, 4h and 1d completed-bar and intelligence timeframes.")
    print("Live bar history is bounded to a maximum 180-day lookback and 50,000 ticks per pair per build.")

if __name__ == "__main__":
    main()
