from __future__ import annotations
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_BASE = "2ecd0fa67b797c2d271cecb692a9d4b904560d23"
MARKER = "NEXORA_BUILDS_2_3_TO_2_4"


def read(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise RuntimeError(f"Required project file missing: {relative}")
    return path.read_text(encoding="utf-8")


def write(relative: str, content: str) -> None:
    (ROOT / relative).write_text(content, encoding="utf-8", newline="\n")


def patch(relative: str, anchor: str, replacement: str, label: str) -> None:
    content = read(relative)
    if MARKER in content:
        return
    if replacement in content:
        return
    count = content.count(anchor)
    if count != 1:
        raise RuntimeError(f"Safe patch stopped for {relative} ({label}): expected one anchor, found {count}")
    write(relative, content.replace(anchor, replacement, 1))


def append(relative: str, block: str) -> None:
    content = read(relative)
    if MARKER in content:
        return
    sep = "\n" if content.endswith("\n") else "\n\n"
    write(relative, content + sep + block.strip() + "\n" + MARKER + "\n")


def main() -> None:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    if head != EXPECTED_BASE:
        raise RuntimeError(f"Wrong base revision. Expected {EXPECTED_BASE}; found {head}. Update main and use the matching overlay.")

    required = [
        "apps/api/app/services/portfolio_risk.py",
        "apps/api/app/api/portfolio_risk.py",
        "apps/dashboard/src/PortfolioRiskPanel.tsx",
        "tests/test_portfolio_risk.py",
    ]
    for item in required:
        if not (ROOT / item).is_file():
            raise RuntimeError(f"Overlay file was not extracted: {item}")

    # Register a new read-only risk router.
    patch("apps/api/app/main.py",
          "from .api.research_validation import router as research_validation_router\n",
          "from .api.research_validation import router as research_validation_router\nfrom .api.portfolio_risk import router as portfolio_risk_router\n",
          "API router import")
    patch("apps/api/app/main.py",
          "app.include_router(research_validation_router)\n",
          "app.include_router(research_validation_router)\napp.include_router(portfolio_risk_router)\n",
          "API router registration")
    main_text = read("apps/api/app/main.py")
    main_text = main_text.replace('version="2.2.0"', 'version="2.4.0"', 1).replace('"release": "2.2.0"', '"release": "2.4.0"', 1)
    write("apps/api/app/main.py", main_text)

    # Enforce concentration policy in the same SQLite transaction as the new
    # paper order, after idempotency replay has been checked and before quote fill.
    patch("apps/api/app/services/live_paper.py",
          "from ..core.database import db_session\n",
          "from ..core.database import db_session\nfrom .portfolio_risk import evaluate_paper_entry\n",
          "risk service import")
    patch("apps/api/app/services/live_paper.py",
          "        if preferred_source is None:\n            raise ValueError(\"The MT5 live market-data adapter is disconnected. Connect MT5 before creating a live paper fill.\")\n        quote = _quote(conn, symbol, *preferred_source)\n",
          "        risk = evaluate_paper_entry(symbol=symbol, side=side, quantity_units=quantity, conn=conn)\n        if not risk[\"approved\"]:\n            raise ValueError(\"Paper entry rejected by portfolio risk governor: \" + \" \".join(risk[\"reasons\"]))\n\n        if preferred_source is None:\n            raise ValueError(\"The MT5 live market-data adapter is disconnected. Connect MT5 before creating a live paper fill.\")\n        quote = _quote(conn, symbol, *preferred_source)\n",
          "atomic paper-entry risk gate")

    # Add the panel to Data Hub.
    patch("apps/dashboard/src/DataHub.tsx",
          "import ResearchValidationPanel from './ResearchValidationPanel'\n",
          "import ResearchValidationPanel from './ResearchValidationPanel'\nimport PortfolioRiskPanel from './PortfolioRiskPanel'\n",
          "Data Hub import")
    patch("apps/dashboard/src/DataHub.tsx",
          "      <ResearchValidationPanel />\n",
          "      <ResearchValidationPanel />\n      <PortfolioRiskPanel />\n",
          "Data Hub panel")

    pyproject = read("pyproject.toml")
    if 'version = "2.4.0"' not in pyproject:
        if pyproject.count('version = "2.2.0"') != 1:
            raise RuntimeError("Cannot safely update pyproject version from 2.2.0")
        write("pyproject.toml", pyproject.replace('version = "2.2.0"', 'version = "2.4.0"', 1))

    append("README.md", """## Builds 2.3.0–2.4.0 — Portfolio concentration governance

Adds a read-only view of open live-paper positions, a paper-entry preflight endpoint, and an atomic concentration guard in the existing live-paper entry transaction. The initial policy permits at most five concurrent live-paper positions and one open position per Forex pair. It is deliberately not represented as a complete account-risk, margin or currency-conversion model. See `README-BUILDS-2.3-2.4-APPLY.txt`.""")
    append("apps/api/README.md", """## Builds 2.3.0–2.4.0 risk endpoints

- `GET /api/risk/portfolio`: open live-paper positions and active concentration policy.
- `POST /api/risk/paper-preflight`: evaluate a proposed live-paper entry against the same policy without placing an order.

The actual live-paper entry route enforces the concentration policy in its SQLite transaction. Rejected entries create no order or fill. Historical-paper and real broker execution are not affected.""")
    append("docs/IMPLEMENTATION_STATUS.md", """## Builds 2.3.0–2.4.0 status

Implemented: live-paper open-position concentration snapshot; preflight endpoint; atomic guard limiting concurrent live-paper positions to five and open positions per pair to one; dashboard portfolio-risk panel. Not implemented: currency-normalized exposure aggregation, stop-distance risk sizing, account-currency P&L conversion, leverage/margin, daily-loss or drawdown circuit breakers, historical-paper portfolio governor, autonomous strategy execution, or real execution.""")
    append("docs/SAFETY_AND_LIMITS.md", """## Builds 2.3.0–2.4.0 portfolio-risk limits

- The governor is a conservative concentration guard only: five concurrent live-paper positions and one open position per pair.
- It checks the current SQLite live-paper ledger inside the same transaction used to create a new simulated order.
- Idempotent replays of an existing order are returned before new-entry risk evaluation and do not create another position.
- It does not compare unlike currency notionals, calculate account-currency exposure, size by stop distance, calculate margin/leverage, impose daily-loss/drawdown limits, or govern historical-paper runs.
- No autonomous strategy order submission or broker order route is added. Real execution remains hard-disabled.""")
    append("docs/FILE_AND_FUNCTION_INVENTORY.md", """## Builds 2.3.0–2.4.0 inventory appendix

- `apps/api/app/services/portfolio_risk.py`: `_open_positions`, `portfolio_risk_snapshot`, `evaluate_paper_entry`.
- `apps/api/app/api/portfolio_risk.py`: `PaperRiskPreflightRequest`, `portfolio_risk`, `paper_preflight`.
- `apps/dashboard/src/PortfolioRiskPanel.tsx`: read-only live-paper portfolio concentration display.
- `tests/test_portfolio_risk.py`: initial policy contract check.
- `apps/api/app/services/live_paper.py`: new entries invoke the governor within the existing order transaction before quote-side simulated fill creation.
- `apps/api/app/main.py` and `apps/dashboard/src/DataHub.tsx`: register the new router and panel.""")

    master = "Everything about project/Everythign about Project.txt"
    append(master, """NEXORA BUILDS 2.3.0–2.4.0 — PORTFOLIO RISK GOVERNANCE

This release adds a conservative live-paper concentration guard: at most five
concurrent open positions and at most one open position per Forex pair. It is
checked in the same SQLite transaction as paper entry creation. The Data Hub
shows the open live-paper portfolio and exposes a preflight check.

This is not full portfolio risk management. Currency exposures are not
converted into a common account currency; stop-distance sizing, margin,
leverage, financing, daily-loss and drawdown circuit breakers are not yet
implemented. Historical-paper is not governed by this first guard. Autonomous
strategy execution and all real broker execution remain disabled.

DEFERRED PROJECT DISCUSSION — VISUAL WORKSPACE AND STORAGE
The intended future TradingView-style workspace is one reusable chart and
execution view shared by Live Real, Live Paper and Historical Paper, with
mode-specific data and execution adapters. It should show candles, indicators,
strategy/agent decisions and explanations, order lifecycle, entry/exit markers,
protective levels, positions, fills, equity and event-by-event audit history.
This remains deferred until the core research and paper-risk foundation is
completed.

Storage planning must measure Forex tick archives, candles, GDELT/news archives,
macro facts, SQLite/WAL, logs, backtest outputs and temporary processing files.
The prior discussion's daily storage figures are estimates only; future data
operations should report actual bytes by provider, pair, date and format, plus
retention and free-disk forecasts. Do not bulk-download data without explicit
cost and data-rights review.""")

    print("Nexora Builds 2.3.0–2.4.0 overlay applied successfully.")
    print("Run the full test suite and dashboard production build before pushing.")

if __name__ == "__main__":
    main()
