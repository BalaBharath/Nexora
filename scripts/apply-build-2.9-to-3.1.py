#!/usr/bin/env python3
"""Apply Nexora Builds 2.9.0–3.1.0 against the exact validated main revision."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

EXPECTED_BASE = "3882e3390b1e82846068e4289775615c5fa9527d"
MARKER = "NEXORA_BUILDS_2_9_TO_3_1"


def fail(message: str) -> None:
    raise RuntimeError(message)


def read(root: Path, rel: str) -> str:
    path = root / rel
    if not path.is_file():
        fail(f"Required project file not found: {rel}")
    return path.read_text(encoding="utf-8")


def patch_text(content: str, anchor: str, replacement: str, label: str) -> str:
    count = content.count(anchor)
    if count != 1:
        fail(f"Safe patch stopped for {label}: expected one anchor, found {count}")
    return content.replace(anchor, replacement, 1)


def append_text(content: str, block: str, marker: str) -> str:
    if marker in content:
        return content
    sep = "\n" if content.endswith("\n") else "\n\n"
    return content + sep + block.strip() + "\n" + marker + "\n"


def atomic_write(path: Path, content: str) -> None:
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=path.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            handle.write(content)
            tmp_name = handle.name
        os.replace(tmp_name, path)
    except OSError:
        if tmp_name:
            try:
                Path(tmp_name).unlink(missing_ok=True)
            except OSError:
                pass
        raise


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        fail("Run this updater from the Nexora project root; .git was not found.")
    branch = subprocess.run(
        ["git", "-C", str(root), "branch", "--show-current"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if branch != "main":
        fail(f"Wrong branch '{branch}'. This release is designed for direct main updates only.")
    head = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()

    required_overlay = [
        "apps/api/app/services/paper_protection_monitor.py",
        "apps/api/app/api/paper_protection_monitor.py",
        "apps/dashboard/src/PaperProtectionMonitorPanel.tsx",
        "tests/test_paper_protection_monitor.py",
        "tests/test_paper_protection_monitor_api.py",
    ]
    for rel in required_overlay:
        if not (root / rel).is_file():
            fail(f"Overlay file was not extracted: {rel}")

    main_file = "apps/api/app/main.py"
    data_hub_file = "apps/dashboard/src/DataHub.tsx"
    live_market_file = "apps/api/app/services/live_market_data.py"
    paper_protection_panel = "apps/dashboard/src/PaperProtectionPanel.tsx"
    pyproject_file = "pyproject.toml"
    root_readme = "README.md"
    api_readme = "apps/api/README.md"
    implementation = "docs/IMPLEMENTATION_STATUS.md"
    safety = "docs/SAFETY_AND_LIMITS.md"
    inventory = "docs/FILE_AND_FUNCTION_INVENTORY.md"
    master = "Everything about project/Everythign about Project.txt"

    targets = [main_file, data_hub_file, live_market_file, paper_protection_panel,
               pyproject_file, root_readme, api_readme, implementation, safety,
               inventory, master]
    contents = {rel: read(root, rel) for rel in targets}

    # Safe no-op on a second invocation against the same uncommitted base.
    if (MARKER in contents[root_readme] and MARKER in contents[implementation]
            and MARKER in contents[master]
            and "paper_protection_monitor_router" in contents[main_file]
            and "PaperProtectionMonitorPanel" in contents[data_hub_file]):
        print("Builds 2.9.0–3.1.0 are already applied; no files changed.")
        return

    # Refuse unexpected base revisions, even if files look similar.
    if head != EXPECTED_BASE:
        # An already-applied updater can be rerun only at the same HEAD and with its marker.
        if all(MARKER in contents[rel] for rel in (root_readme, implementation, master)):
            print("Builds 2.9.0–3.1.0 documentation marker already exists; no changes made.")
            return
        fail(f"Wrong base revision. Expected {EXPECTED_BASE}; found {head}. No project files changed.")

    # Build patched contents in memory first. No project file is written until every anchor validates.
    c = contents[main_file]
    c = patch_text(c,
        "from .api.paper_currency_exposure import router as paper_currency_exposure_router\n",
        "from .api.paper_currency_exposure import router as paper_currency_exposure_router\n"
        "from .api.paper_protection_monitor import router as paper_protection_monitor_router\n",
        "API monitor router import")
    c = patch_text(c,
        "    version=\"2.8.0\",\n", "    version=\"3.1.0\",\n", "API version")
    c = patch_text(c,
        '        "release": "2.8.0",\n', '        "release": "3.1.0",\n', "API root release")
    c = patch_text(c,
        "app.include_router(paper_currency_exposure_router)\n",
        "app.include_router(paper_currency_exposure_router)\n"
        "app.include_router(paper_protection_monitor_router)\n",
        "API monitor router registration")
    updated = {main_file: c}

    c = contents[data_hub_file]
    c = patch_text(c,
        "import PaperCurrencyExposurePanel from './PaperCurrencyExposurePanel'\n",
        "import PaperCurrencyExposurePanel from './PaperCurrencyExposurePanel'\n"
        "import PaperProtectionMonitorPanel from './PaperProtectionMonitorPanel'\n",
        "Data Hub monitor panel import")
    c = patch_text(c,
        "      <PaperCurrencyExposurePanel />\n",
        "      <PaperCurrencyExposurePanel />\n"
        "      <PaperProtectionMonitorPanel />\n",
        "Data Hub monitor panel render")
    c = patch_text(c,
        "FOREX DATA INTELLIGENCE / BUILD 1.3.0",
        "FOREX DATA INTELLIGENCE / BUILD 3.1.0",
        "Data Hub release eyebrow")
    updated[data_hub_file] = c

    c = contents[live_market_file]
    c = patch_text(c,
        "        except ImportError:\n            pass\n        with self._lock:\n",
        "        except ImportError:\n            pass\n"
        "        # Explicitly armed paper protection worker must stop before MT5 disconnect.\n"
        "        try:\n"
        "            from .paper_protection_monitor import paper_protection_monitor\n"
        "            paper_protection_monitor.stop()\n"
        "        except Exception:\n"
        "            pass\n"
        "        with self._lock:\n",
        "MT5 disconnect monitor shutdown")
    updated[live_market_file] = c

    c = contents[paper_protection_panel]
    c = patch_text(c,
        "Checks are user-triggered; there is no background monitor.",
        "Single-position checks remain user-triggered. The separately armed paper protection monitor is off by default and controlled in the Protection Monitor panel.",
        "protective panel monitor note")
    updated[paper_protection_panel] = c

    c = contents[pyproject_file]
    c = patch_text(c, 'version = "2.8.0"', 'version = "3.1.0"', "Python package version")
    updated[pyproject_file] = c

    c = contents[root_readme]
    c = patch_text(c,
        "**Release:** Build 2.8.0 — Live-Paper Risk Controls",
        "**Release:** Builds 2.9.0–3.1.0 — Managed Paper Protection Monitoring",
        "root README release label")
    c = append_text(c, """## Builds 2.9.0–3.1.0 — Managed paper protection monitoring

Build 2.9.0 adds an explicit batch sweep across all open positions with ACTIVE protective levels. Build 3.0.0 adds a single process-local monitor which can be started and stopped explicitly by the operator, with a bounded 1–60 second interval and explicit slippage/commission assumptions. Build 3.1.0 adds monitor health, counters and safe lifecycle handling: one worker per API process, no automatic startup, stop on MT5 disconnect and API shutdown, and a dashboard status/control panel.

The monitor uses the latest recorded MT5 quotes and the existing simulated paper close path. It is not a broker-side stop, guaranteed fill, guaranteed-lossless tick watcher or real order route. A backend restart stops it; the operator must explicitly arm it again. MT5 and the tick recorder must provide fresh quotes. See `README-BUILDS-2.9-3.1-APPLY.txt`.""", MARKER)
    updated[root_readme] = c

    c = append_text(contents[api_readme], """## Builds 2.9.0–3.1.0 protection operations

- `POST /api/risk/protection/check-all`: one user-triggered sweep of every open position with ACTIVE protection.
- `GET /api/risk/protection/monitor`: process-local monitor status and counters.
- `POST /api/risk/protection/monitor/start`: explicitly arm the monitor with a 1–60 second interval and explicit simulated exit-cost assumptions.
- `POST /api/risk/protection/monitor/stop`: stop the worker.

The monitor is off by default, stops on MT5 disconnect or API shutdown, and does not survive a backend restart. It uses the latest recorded quote and the existing simulated close path only.""", MARKER)
    updated[api_readme] = c

    c = patch_text(contents[implementation],
        "# Nexora implementation status — Build 2.2.0\n",
        "# Nexora implementation status — Build 3.1.0\n",
        "implementation status heading")
    c = append_text(c, """## Builds 2.9.0–3.1.0 — paper protection operations

Implemented: a user-triggered sweep for all ACTIVE protective levels; a single process-local, explicitly started/stopped monitor with 1–60 second bounded polling; explicit operator slippage/commission inputs; active-broker protection filtering; per-position results, sweep/error counters and last-run status; automatic stop when no ACTIVE protections remain; monitor shutdown on MT5 disconnect and API shutdown; dashboard controls and health status.

Not implemented: broker-side stop/target orders, guaranteed stop execution, guaranteed-lossless tick surveillance, monitor persistence across API restarts, multi-process coordination, real broker execution, or automatic strategy entry. Monitoring uses the latest recorded active-broker quote and the existing simulated paper close logic.

NEXORA_BUILDS_2_9_TO_3_1""", MARKER)
    updated[implementation] = c

    c = patch_text(contents[safety],
        "# Safety, scope and limitations — Build 0.5.0\n",
        "# Safety, scope and limitations — Build 3.1.0\n",
        "safety document heading")
    c = append_text(c, """## Builds 2.9.0–3.1.0 — protective monitor safety

- Batch checks include only open positions with an ACTIVE protection record. Each position result is isolated; a stale/missing quote for one position does not hide the results for other positions.
- The monitor is process-local and OFF by default. It can run only after an explicit start request, a connected MT5 source and at least one ACTIVE protective level attached to the connected broker.
- Poll interval is bounded to 1–60 seconds. Slippage and commission are explicit operator inputs; zero is allowed only when the operator explicitly supplies zero.
- Each sweep uses the existing quote-side protection checker and paper close path. LONG protection evaluates bid; SHORT protection evaluates ask. The close path re-reads a fresh quote and applies the stated adverse slippage/commission assumptions.
- Stale quotes, disconnected feeds, recorder gaps, polling gaps and price gaps can delay or worsen simulated exits. This monitor is not a broker-side protective order and cannot guarantee a trigger or fill at the configured level.
- Only one monitor worker runs in an API process. Manual batch sweeps serialize with monitor sweeps. The worker stops when no ACTIVE protections remain, on MT5 disconnect and API shutdown; it is not automatically restored after restart. Multiple API worker processes are not coordinated and are outside the supported local-single-process setup.
- No broker order endpoint, account credential read, market download or real execution is added. `LIVE_TRADING_ENABLED` remains hard-disabled.""", MARKER)
    updated[safety] = c

    c = patch_text(contents[inventory],
        "# File and function inventory — build 0.9.0\n",
        "# File and function inventory — builds 2.9.0–3.1.0\n",
        "inventory heading")
    c = append_text(c, """## Builds 2.9.0–3.1.0 inventory appendix

- `apps/api/app/services/paper_protection_monitor.py`: `_validate_cost`, `check_all_protections`, `PaperProtectionMonitor`, `status`, `start`, `_run`, `stop`; serializes batch checks and manages the explicit process-local worker.
- `apps/api/app/api/paper_protection_monitor.py`: `ProtectionSweepRequest`, `ProtectionMonitorStartRequest`, `check_all`, `monitor_status`, `monitor_start`, `monitor_stop`.
- `apps/dashboard/src/PaperProtectionMonitorPanel.tsx`: batch check controls, explicit monitor start/stop, polling interval and exit-cost inputs, run/trigger/error counters and health display.
- `apps/api/app/main.py`: registers the monitor API router and advances the release metadata.
- `apps/api/app/services/live_market_data.py`: stops the paper protection monitor before closing the active MT5 adapter.
- `apps/dashboard/src/DataHub.tsx`: renders the monitor panel.
- `apps/dashboard/src/PaperProtectionPanel.tsx`: clarifies that single-position checks remain manual while the optional monitor is separately armed.
- `tests/test_paper_protection_monitor.py`: batch filtering, per-position failure isolation, input limits and default-off monitor behaviour.
- `tests/test_paper_protection_monitor_api.py`: route and request-validation checks.""", MARKER)
    updated[inventory] = c

    c = append_text(contents[master], """NEXORA BUILDS 2.9.0–3.1.0 — MANAGED PAPER PROTECTION MONITORING

Build 2.9.0 adds an explicitly requested batch sweep across every open position
with ACTIVE stop-loss/take-profit levels. A stale quote or other error for one
position is reported separately and does not suppress other per-position
results.

Build 3.0.0 adds one process-local protection monitor. It is OFF by default and
requires the operator to start it with a 1–60 second poll interval plus explicit
slippage and commission assumptions. Each poll uses the latest recorded quote
from the active MT5 broker and the existing paper-only protection/close path.

Build 3.1.0 adds monitor state, last-run time, run/check/trigger/error counters,
manual batch-check controls, single-worker serialization, and shutdown when
MT5 disconnects or the API stops. A backend restart does not restore the
monitor; the operator must arm it again. The supported deployment remains one
local API process; multiple worker processes are not coordinated.

CRITICAL BOUNDARIES
The monitor is not a broker-side stop order, a guaranteed fill, guaranteed
lossless tick surveillance, or continuous exchange-grade execution. Polling,
recorder and price gaps can delay detection and worsen simulated exit prices.
LONG triggers evaluate bid and SHORT triggers evaluate ask. The existing
close function obtains a fresh quote again and applies the explicitly entered
adverse slippage and commission. No broker account information, credentials,
market downloads, or real order routes are introduced. LIVE_TRADING_ENABLED
remains hard-disabled.

NEXORA_BUILDS_2_9_TO_3_1""", MARKER)
    updated[master] = c

    # Validate Python syntax before any writes.
    for rel in (main_file, live_market_file):
        try:
            compile(updated[rel], rel, "exec")
        except SyntaxError as exc:
            fail(f"Patched Python failed syntax validation for {rel}: {exc}")
    for rel in ("apps/api/app/services/paper_protection_monitor.py",
                "apps/api/app/api/paper_protection_monitor.py",
                "tests/test_paper_protection_monitor.py",
                "tests/test_paper_protection_monitor_api.py"):
        try:
            compile(read(root, rel), rel, "exec")
        except SyntaxError as exc:
            fail(f"Overlay Python failed syntax validation for {rel}: {exc}")

    updated[main_file] = updated[main_file].replace('version="2.8.0"', 'version="3.1.0"', 1)
    for rel, content in updated.items():
        atomic_write(root / rel, content)

    print("Nexora Builds 2.9.0–3.1.0 applied successfully.")
    print("- Build 2.9: explicit batch check for all ACTIVE protective levels.")
    print("- Build 3.0: explicit start/stop process-local simulated protection monitor.")
    print("- Build 3.1: health counters, serialized sweeps and stop on MT5/API shutdown.")
    print("- Monitor remains OFF by default and does not survive a backend restart.")
    print("- Existing .env, .data, SQLite data, MT5 settings and dependencies are not modified.")
    print("- No provider downloads, broker orders, commits, pushes, branches or PRs performed.")
    print("Run focused tests, full backend suite and dashboard production build before direct push to main.")


if __name__ == "__main__":
    main()
