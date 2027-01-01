#!/usr/bin/env python3
"""Safely apply the combined Nexora Builds 2.6.0–2.8.0 overlay."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_BASE = "8f9c3c4b3aaff6f29239c40f03a7a2da6444c402"
MARKER = "NEXORA_BUILDS_2_6_TO_2_8"

NEW_FILES = [
    "apps/api/app/services/paper_protection.py",
    "apps/api/app/services/paper_circuit_breakers.py",
    "apps/api/app/services/paper_currency_exposure.py",
    "apps/api/app/api/paper_protection.py",
    "apps/api/app/api/paper_circuit_breakers.py",
    "apps/api/app/api/paper_currency_exposure.py",
    "apps/dashboard/src/PaperProtectionPanel.tsx",
    "apps/dashboard/src/PaperCircuitBreakerPanel.tsx",
    "apps/dashboard/src/PaperCurrencyExposurePanel.tsx",
    "tests/test_paper_protection.py",
    "tests/test_paper_circuit_breakers.py",
    "tests/test_paper_currency_exposure.py",
    "tests/test_paper_risk_controls_api.py",
    "docs/BUILD_2.6.0_HANDOFF.txt",
    "docs/BUILD_2.7.0_HANDOFF.txt",
    "docs/BUILD_2.8.0_HANDOFF.txt",
    "docs/BUILD_2.6_TO_2.8.0_INVENTORY.txt",
]


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def read(root: Path, relative: str) -> str:
    path = root / relative
    if not path.is_file():
        raise RuntimeError(f"Required project file not found: {relative}")
    return path.read_text(encoding="utf-8")


def patch_once(content: str, anchor: str, replacement: str, label: str) -> str:
    if replacement in content:
        return content
    count = content.count(anchor)
    if count != 1:
        raise RuntimeError(f"Safe patch stopped for {label}: expected one anchor, found {count}")
    return content.replace(anchor, replacement, 1)


def append_once(content: str, block: str, marker: str) -> str:
    if marker in content:
        return content
    separator = "\n" if content.endswith("\n") else "\n\n"
    return content + separator + block.strip() + "\n\n" + marker + "\n"


def atomic_write(path: Path, content: str) -> None:
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            handle.write(content)
            temp_name = handle.name
        os.replace(temp_name, path)
    except OSError:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise



def already_applied(root: Path) -> bool:
    """Recognize a complete prior application before rejecting its dirty tree."""
    try:
        checks = [
            ("apps/api/app/main.py", "paper_currency_exposure_router", 'version="2.8.0"'),
            ("apps/api/app/services/portfolio_risk.py", "evaluate_paper_circuit_breakers", 'circuit_breaker["approved"]'),
            ("apps/api/app/services/live_paper.py", "record_realized_close", "close_quote=quote"),
            ("apps/dashboard/src/DataHub.tsx", "PaperProtectionPanel", "PaperCurrencyExposurePanel"),
            ("pyproject.toml", 'version = "2.8.0"', 'version = "2.8.0"'),
            ("README.md", MARKER, "Build 2.8.0"),
            ("apps/api/README.md", MARKER, "/api/risk/currency-exposure"),
            ("docs/IMPLEMENTATION_STATUS.md", MARKER, "2.8.0"),
            ("docs/SAFETY_AND_LIMITS.md", MARKER, "2.8.0"),
            ("docs/FILE_AND_FUNCTION_INVENTORY.md", MARKER, "paper_currency_exposure.py"),
            ("Everything about project/Everythign about Project.txt", MARKER, "BUILD 2.8.0"),
        ]
        return all(a in read(root, path) and b in read(root, path)
                   for path, a, b in checks)
    except (OSError, RuntimeError, UnicodeError):
        return False

def main() -> int:
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        return fail("Run from the extracted Nexora project root; .git was not found.")
    try:
        branch = git(root, "branch", "--show-current")
        head = git(root, "rev-parse", "HEAD")
    except (OSError, subprocess.CalledProcessError) as exc:
        return fail(f"Could not inspect Git state: {exc}")
    if branch != "main":
        return fail(f"Expected branch 'main', found '{branch}'. No project files changed.")
    if head != EXPECTED_BASE:
        return fail(f"Wrong base commit. Expected {EXPECTED_BASE}; found {head}. Pull the correct main revision and use its matching overlay.")

    for relative in NEW_FILES:
        if not (root / relative).is_file():
            return fail(f"Overlay file was not extracted: {relative}")

    # Refuse to mix this release with unrelated tracked edits or staged changes.
    tracked_diff = subprocess.run(["git", "-C", str(root), "diff", "--quiet"], check=False).returncode
    staged_diff = subprocess.run(["git", "-C", str(root), "diff", "--cached", "--quiet"], check=False).returncode
    if tracked_diff != 0 or staged_diff != 0:
        if already_applied(root):
            print("Already applied: Builds 2.6.0–2.8.0 are fully present. No files changed.")
            return 0
        return fail("Tracked or staged changes already exist. Commit/stash them before applying this release.")

    try:
        changes: dict[str, str] = {}
        main_path = "apps/api/app/main.py"
        main_text = read(root, main_path)
        main_text = patch_once(main_text,
            "    init_db()\n    try:\n",
            "    init_db()\n    # Initialize additive paper-risk ledgers before request transactions.\n    from .services.paper_circuit_breakers import ensure_circuit_schema\n    ensure_circuit_schema()\n    try:\n",
            "risk ledgers startup initialization")
        main_text = patch_once(main_text,
            "from .api.portfolio_risk import router as portfolio_risk_router\n",
            "from .api.portfolio_risk import router as portfolio_risk_router\n"
            "from .api.paper_protection import router as paper_protection_router\n"
            "from .api.paper_circuit_breakers import router as paper_circuit_breakers_router\n"
            "from .api.paper_currency_exposure import router as paper_currency_exposure_router\n",
            "main API router imports")
        main_text = patch_once(main_text, "app.include_router(portfolio_risk_router)\n",
            "app.include_router(portfolio_risk_router)\n"
            "app.include_router(paper_protection_router)\n"
            "app.include_router(paper_circuit_breakers_router)\n"
            "app.include_router(paper_currency_exposure_router)\n",
            "main API router registrations")
        if 'version="2.5.0"' in main_text:
            main_text = patch_once(main_text, 'version="2.5.0"', 'version="2.8.0"', "FastAPI version")
        if '"release": "2.5.0"' in main_text:
            main_text = patch_once(main_text, '"release": "2.5.0"', '"release": "2.8.0"', "root release metadata")
        changes[main_path] = main_text

        risk_path = "apps/api/app/services/portfolio_risk.py"
        risk_text = read(root, risk_path)
        risk_text = patch_once(risk_text,
            "from ..domain.instruments import get_instrument\n",
            "from ..domain.instruments import get_instrument\n"
            "from .paper_circuit_breakers import evaluate_paper_circuit_breakers\n",
            "portfolio risk circuit-breaker import")
        old_connection_block = '''    if conn is None:
        with db_session() as owned_connection:
            positions = _open_positions(owned_connection)
    else:
        positions = _open_positions(conn)
'''
        new_connection_block = '''    if conn is None:
        with db_session() as owned_connection:
            positions = _open_positions(owned_connection)
            circuit_breaker = evaluate_paper_circuit_breakers(conn=owned_connection)
    else:
        positions = _open_positions(conn)
        circuit_breaker = evaluate_paper_circuit_breakers(conn=conn)
'''
        risk_text = patch_once(risk_text, old_connection_block, new_connection_block,
                               "portfolio risk shared transaction checks")
        risk_text = patch_once(risk_text,
            '    if len(same_symbol) >= MAX_OPEN_POSITIONS_PER_SYMBOL:\n        reasons.append(f"An open {symbol} position already exists; the per-pair limit is {MAX_OPEN_POSITIONS_PER_SYMBOL}.")\n    return {\n',
            '    if len(same_symbol) >= MAX_OPEN_POSITIONS_PER_SYMBOL:\n        reasons.append(f"An open {symbol} position already exists; the per-pair limit is {MAX_OPEN_POSITIONS_PER_SYMBOL}.")\n'
            '    if not circuit_breaker["approved"]:\n        reasons.extend(circuit_breaker["reasons"])\n'
            '    return {\n',
            "portfolio risk entry rejection reasons")
        risk_text = patch_once(risk_text,
            '        "policy": {\n            "max_open_positions": MAX_OPEN_POSITIONS,\n            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,\n        },\n        "reasons": reasons or ["The proposal passes the configured concentration checks."],\n',
            '        "policy": {\n            "max_open_positions": MAX_OPEN_POSITIONS,\n            "max_open_positions_per_symbol": MAX_OPEN_POSITIONS_PER_SYMBOL,\n        },\n        "circuit_breaker": circuit_breaker,\n'
            '        "reasons": reasons or ["The proposal passes the configured concentration and circuit-breaker checks."],\n',
            "portfolio risk preflight response")
        changes[risk_path] = risk_text

        paper_path = "apps/api/app/services/live_paper.py"
        paper_text = read(root, paper_path)
        paper_text = patch_once(paper_text,
            "    _ensure_schema()\n    slip, commission_rate = float(slippage_bps), float(commission_bps_per_side)\n",
            "    _ensure_schema()\n    from .paper_circuit_breakers import ensure_circuit_schema\n    ensure_circuit_schema()  # Create additive risk tables before opening the close transaction.\n    slip, commission_rate = float(slippage_bps), float(commission_bps_per_side)\n",
            "live-paper circuit schema initialization")
        paper_text = patch_once(paper_text,
            "        net = gross - total_commission\n        now = _iso()\n",
            "        net = gross - total_commission\n"
            "        # Record close-time USD P&L in the same transaction as the simulated exit.\n"
            "        from .paper_circuit_breakers import record_realized_close\n"
            "        record_realized_close(conn=conn, position=position, net_pnl_quote=net,\n"
            "                              close_quote=quote, quote_reader=_quote)\n"
            "        now = _iso()\n",
            "live-paper close-time realized P&L recording")
        changes[paper_path] = paper_text

        hub_path = "apps/dashboard/src/DataHub.tsx"
        hub_text = read(root, hub_path)
        hub_text = patch_once(hub_text,
            "import PortfolioRiskPanel from './PortfolioRiskPanel'\n",
            "import PortfolioRiskPanel from './PortfolioRiskPanel'\n"
            "import PaperProtectionPanel from './PaperProtectionPanel'\n"
            "import PaperCircuitBreakerPanel from './PaperCircuitBreakerPanel'\n"
            "import PaperCurrencyExposurePanel from './PaperCurrencyExposurePanel'\n",
            "Data Hub risk-control imports")
        hub_text = patch_once(hub_text,
            "      <PortfolioRiskPanel />\n",
            "      <PortfolioRiskPanel />\n"
            "      <PaperProtectionPanel />\n"
            "      <PaperCircuitBreakerPanel />\n"
            "      <PaperCurrencyExposurePanel />\n",
            "Data Hub risk-control panels")
        changes[hub_path] = hub_text

        pyproject_path = "pyproject.toml"
        pyproject = read(root, pyproject_path)
        pyproject = patch_once(pyproject, 'version = "2.5.0"', 'version = "2.8.0"', "package version")
        changes[pyproject_path] = pyproject

        readme_path = "README.md"
        readme = read(root, readme_path)
        # The root README was already advanced to 2.5.0 in the previous release.
        # Match the current release line instead of assuming the older 2.2.0 text.
        release_pattern = re.compile(r"(?m)^\*\*Release:\*\* Build [^\r\n]+$")
        release_matches = list(release_pattern.finditer(readme))
        if len(release_matches) != 1:
            raise RuntimeError(
                "Safe patch stopped for root README release label: expected one '**Release:** Build ...' line, "
                f"found {len(release_matches)}"
            )
        readme = release_pattern.sub(
            "**Release:** Build 2.8.0 — Live-Paper Risk Controls", readme, count=1
        )
        readme_block = """## Builds 2.6.0–2.8.0 — Live-paper risk controls

- Build 2.6.0 adds persistent stop-loss/take-profit levels for open live-paper positions and an explicit user-triggered check/close action using the existing quote-side paper-close path.
- Build 2.7.0 adds optional operator-configured daily realized-loss and realized drawdown circuit breakers. New entries are blocked when an enabled limit is reached or a close cannot be converted into USD.
- Build 2.8.0 adds a read-only currency exposure view using fresh active-broker midpoint marks and USD currency conversions.

These controls apply only to the live-paper ledger. Protective checks are user-triggered, not background monitored. Circuit breakers count realized closes only, not unrealized P&L, financing or margin. No real broker order route is added."""
        readme = append_once(readme, readme_block, MARKER)
        changes[readme_path] = readme

        api_readme_path = "apps/api/README.md"
        api_readme = read(root, api_readme_path)
        api_block = """## Builds 2.6.0–2.8.0 risk APIs

- `GET /api/risk/protection`: active protection levels for open live-paper positions.
- `POST /api/risk/protection/set`: validate and attach a stop-loss and/or take-profit level.
- `POST /api/risk/protection/check`: user-triggered quote check; closes a simulated position if a level was crossed.
- `GET /api/risk/circuit-breaker` and `POST /api/risk/circuit-breaker/configure`: inspect/configure daily realized-loss and realized drawdown limits.
- `GET /api/risk/currency-exposure`: fresh-quote, multi-currency live-paper exposure snapshot.

All operations are paper-only. Stop/target checks do not run in the background. Circuit breakers use close-time USD-converted realized P&L and fail closed on unconverted closes. Exposure totals are withheld when required quotes are missing or stale."""
        api_readme = append_once(api_readme, api_block, MARKER)
        changes[api_readme_path] = api_readme

        for relative, block in [
            ("docs/IMPLEMENTATION_STATUS.md", """## Builds 2.6.0–2.8.0

Implemented in this overlay: live-paper stop/target persistence and explicit protective checks; close-time USD conversion of realized paper P&L; optional daily realized-loss and realized drawdown entry circuit breakers; and fresh active-broker currency exposure reporting. Not implemented: background protective monitoring, guaranteed stop execution, unrealized-P&L circuit breakers, financing, margin, leverage, broker lot constraints, historical-paper risk controls, autonomous strategy execution or real broker execution."""),
            ("docs/SAFETY_AND_LIMITS.md", """## Builds 2.6.0–2.8.0 safety boundaries

- Build 2.6 protection is persisted in a separate additive table. The dashboard requires an explicit user action to check levels. It checks LONG positions against bid and SHORT positions against ask, then uses the existing fresh-quote paper close with adverse slippage and commission inputs. It is not a continuously running stop monitor and cannot guarantee a fill at the level.
- Build 2.7 circuit breakers use realized net P&L converted into USD using a fresh active-broker conversion quote at close time. Unrealized P&L, margin, financing and open-trade risk are excluded. If a conversion is unavailable, the close is still allowed and recorded as unconverted; new entries are then blocked until the operator reviews the record and explicitly resets the baseline.
- Changing an existing circuit-breaker policy requires explicit baseline-reset acknowledgement. Resetting starts a new realized-equity measurement window; earlier close records are retained but excluded from the new baseline.
- Build 2.8 exposure is a current notional currency-balance report, not VaR, margin usage, liquidation value or a loss forecast. It requires fresh quotes from one active broker source; partial totals are not presented as complete.
- No external market download, credential access, broker account read or real order submission is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled."""),
            ("docs/FILE_AND_FUNCTION_INVENTORY.md", """## Builds 2.6.0–2.8.0 inventory appendix

- `apps/api/app/services/paper_protection.py`: `ensure_protection_schema`, `_finite_optional`, `protection_trigger`, `list_protections`, `set_protection`, `check_and_execute_protection`.
- `apps/api/app/services/paper_circuit_breakers.py`: `ensure_circuit_schema`, `calculate_realized_risk_metrics`, `record_realized_close`, `evaluate_paper_circuit_breakers`, `configure_paper_circuit_breakers`, `get_paper_circuit_breaker_snapshot`.
- `apps/api/app/services/paper_currency_exposure.py`: `calculate_currency_exposure_units`, `_usd_conversion`, `currency_exposure_snapshot`.
- `apps/api/app/api/paper_protection.py`: protection list/set/check routes and request schemas.
- `apps/api/app/api/paper_circuit_breakers.py`: policy status/configure routes and request schema.
- `apps/api/app/api/paper_currency_exposure.py`: read-only exposure route.
- `apps/dashboard/src/PaperProtectionPanel.tsx`: user-managed paper protective levels and explicit trigger checks.
- `apps/dashboard/src/PaperCircuitBreakerPanel.tsx`: operator-configured realized daily-loss and drawdown limits.
- `apps/dashboard/src/PaperCurrencyExposurePanel.tsx`: active-broker currency exposure report.
- `apps/api/app/services/live_paper.py`: records close-time USD-converted realized P&L in the exit transaction.
- `apps/api/app/services/portfolio_risk.py`: enforces enabled circuit breakers alongside existing concentration limits.
- `apps/api/app/main.py` and `apps/dashboard/src/DataHub.tsx`: register API routers and dashboard panels.
- Tests: `test_paper_protection.py`, `test_paper_circuit_breakers.py`, `test_paper_currency_exposure.py`, and `test_paper_risk_controls_api.py`."""),
            ("Everything about project/Everythign about Project.txt", """NEXORA BUILDS 2.6.0–2.8.0 — PAPER RISK CONTROLS

BUILD 2.6.0 — PROTECTIVE PAPER LEVELS
Open live-paper positions can have a stop-loss and/or take-profit level stored
in a separate additive protection table. LONG checks use bid; SHORT checks use
ask. A user explicitly requests a protection check. If a level is crossed,
Nexora closes the simulated position through the existing fresh-quote paper
close path with the entered slippage/commission assumptions. There is no
background monitor and no guarantee of a fill at the configured level.

BUILD 2.7.0 — DAILY REALIZED-LOSS AND DRAWDOWN CIRCUIT BREAKERS
The operator can configure a USD paper-equity baseline, daily realized-loss
limit and realized drawdown limit. Every newly closed live-paper position
records quote-currency net P&L and a close-time USD conversion in the same
SQLite transaction as the exit fill. New live-paper entries are blocked when
an enabled limit is reached. Unrealized P&L, margin, financing and historical
paper are excluded. If a close-time conversion cannot be obtained, the close
still completes and the record is marked UNAVAILABLE; new entries fail closed
until the operator reviews it and explicitly resets the baseline. Resetting
the baseline retains old records but starts a new measurement window.

BUILD 2.8.0 — MULTI-CURRENCY EXPOSURE
A read-only snapshot computes signed base/quote currency legs for current
live-paper positions, marks them at current active-broker midpoint quotes and
converts each currency to USD through fresh major-pair quotes. Required quote
failures make the snapshot INCOMPLETE and withhold gross totals. Gross absolute
currency exposure is a notional concentration view, not VaR, margin or a loss
forecast.

All three builds are live-paper only. Protective checks are user-triggered;
circuit breakers use realized outcomes only; exposure is read-only. No
background strategy execution, external market-data downloads, broker account
reads, or real order routes are enabled. LIVE_TRADING_ENABLED remains false."""),
        ]:
            existing = read(root, relative)
            changes[relative] = append_once(existing, block, MARKER)

        # Compile all new and patched Python before writing any project file.
        py_compile_targets = [
            *[p for p in NEW_FILES if p.endswith(".py")],
            "apps/api/app/main.py", "apps/api/app/services/live_paper.py",
            "apps/api/app/services/portfolio_risk.py",
        ]
        for relative in py_compile_targets:
            source = changes.get(relative, read(root, relative))
            compile(source, str(root / relative), "exec")

        # All guards and compilation have passed. New release files already exist;
        # replace patched source/documentation files atomically.
        for relative, content in changes.items():
            atomic_write(root / relative, content)

    except (RuntimeError, OSError, UnicodeError, SyntaxError, subprocess.CalledProcessError) as exc:
        return fail(str(exc))

    print("Nexora Builds 2.6.0–2.8.0 applied successfully.")
    print("- Protective levels: persisted; explicit user-triggered checks only.")
    print("- Circuit breakers: realized close-time USD P&L; fail closed on missing conversion.")
    print("- Currency exposure: fresh active-broker quotes; incomplete totals withheld.")
    print("- Updated API release and dashboard panels to 2.8.0.")
    print("- Existing .env, .data, SQLite files, MT5 settings, .venv and node_modules were not included or modified by the overlay.")
    print("- No market downloads, commits, pushes, branches or pull requests were performed.")
    print("Run the supplied new tests, full backend tests and dashboard production build before committing directly to main.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
