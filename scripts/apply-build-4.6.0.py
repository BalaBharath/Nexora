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
    if not (ROOT / "apps/api/app/services/live_feed_health.py").is_file():
        raise FileNotFoundError("Extract the complete Build 4.6.0 overlay into the project root first.")
    apply_patches([
        (
            "apps/api/app/api/live_research.py",
            "from ..services.live_intelligence import live_intelligence_service\n",
            "from ..services.live_intelligence import live_intelligence_service\nfrom ..services.live_feed_health import live_feed_health_service\n",
            1,
        ),
        (
            "apps/api/app/api/live_research.py",
            '@router.get("/recorder/status")\ndef recorder_status():\n',
            '@router.get("/feed-health")\ndef feed_health():\n    """Read-only per-pair freshness and recorder health for the active broker source."""\n    return live_feed_health_service.snapshot()\n\n\n@router.get("/recorder/status")\ndef recorder_status():\n',
            1,
        ),
        (
            "apps/dashboard/src/App.tsx",
            "import LiveMarketPanel from './LiveMarketPanel'\n",
            "import LiveMarketPanel from './LiveMarketPanel'\nimport LiveFeedHealthPanel from './LiveFeedHealthPanel'\n",
            1,
        ),
        (
            "apps/dashboard/src/App.tsx",
            "    <LiveMarketPanel />\n    <LiveRecorderPanel />\n",
            "    <LiveMarketPanel />\n    <LiveFeedHealthPanel />\n    <LiveRecorderPanel />\n",
            1,
        ),
    ])
    print("Applied Nexora Build 4.6.0 successfully.")
    print("Added read-only per-pair live feed health API and dashboard panel.")
    print("No market data was requested; real broker execution remains disabled.")

if __name__ == "__main__":
    main()
