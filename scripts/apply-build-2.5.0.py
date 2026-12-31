#!/usr/bin/env python3
"""Apply Nexora Build 2.5.0 using exact-base, exact-anchor, atomic updates."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_BASE = "021013743224fee9c087c541663aadb458e4930f"
EXPECTED_BRANCH = "build-2.5.0-risk-sizing-20261231"
MARKER = "NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING"


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def read(root: Path, relative: str) -> str:
    path = root / relative
    if not path.is_file():
        raise RuntimeError(f"Required project file is missing: {relative}")
    return path.read_text(encoding="utf-8")


def replace_once(content: str, anchor: str, replacement: str, label: str) -> str:
    if replacement in content:
        return content
    count = content.count(anchor)
    if count != 1:
        raise RuntimeError(f"Safe patch stopped for {label}: expected one anchor, found {count}")
    return content.replace(anchor, replacement, 1)


def append_once(content: str, block: str) -> str:
    if MARKER in content:
        return content
    separator = "\n" if content.endswith("\n") else "\n\n"
    return content + separator + block.strip() + "\n\n" + MARKER + "\n"


def atomic_write(path: Path, content: str) -> None:
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=path.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            handle.write(content)
            temp_name = handle.name
        os.replace(temp_name, path)
    except OSError:
        if temp_name:
            try:
                Path(temp_name).unlink(missing_ok=True)
            except OSError:
                pass
        raise


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        return fail("Run this updater from the Nexora Git project root.")

    try:
        branch = subprocess.run(
            ["git", "-C", str(root), "branch", "--show-current"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        return fail(f"Could not validate Git state: {exc}")

    if branch != EXPECTED_BRANCH:
        return fail(f"Wrong branch '{branch}'. Expected '{EXPECTED_BRANCH}'. No project files changed.")
    if head != EXPECTED_BASE:
        return fail(f"Wrong base commit '{head}'. Expected '{EXPECTED_BASE}'. No project files changed.")

    required_new = [
        "apps/api/app/services/paper_risk_sizing.py",
        "tests/test_paper_risk_sizing.py",
        "tests/test_paper_risk_sizing_api.py",
        "docs/BUILD_2.5.0_HANDOFF.txt",
    ]
    missing = [item for item in required_new if not (root / item).is_file()]
    if missing:
        return fail("Overlay files not extracted: " + ", ".join(missing))

    # Prepare every patch in memory first. No files are written until all anchors validate.
    updates: dict[str, str] = {}

    api_path = "apps/api/app/api/portfolio_risk.py"
    api = read(root, api_path)
    api = replace_once(
        api,
        "from ..services.portfolio_risk import portfolio_risk_snapshot, evaluate_paper_entry\n",
        "from ..services.portfolio_risk import portfolio_risk_snapshot, evaluate_paper_entry\n"
        "from ..services.paper_risk_sizing import calculate_live_paper_size\n",
        "portfolio risk API service import",
    )
    api = replace_once(
        api,
        "    quantity_units: float = Field(gt=0, le=1_000_000_000)\n",
        "    quantity_units: float = Field(gt=0, le=1_000_000_000)\n\n\n"
        "class PaperPositionSizeRequest(BaseModel):\n"
        "    symbol: str = Field(min_length=6, max_length=12)\n"
        "    side: str\n"
        "    account_equity_usd: float = Field(gt=0, le=100_000_000)\n"
        "    risk_percent: float = Field(ge=0.01, le=2.0)\n"
        "    stop_loss_price: float = Field(gt=0)\n\n\n",
        "paper risk sizing request model",
    )
    api = replace_once(
        api,
        "@router.post(\"/paper-preflight\")\ndef paper_preflight(request: PaperRiskPreflightRequest):\n    try:\n        return evaluate_paper_entry(**request.model_dump())\n    except ValueError as exc:\n        raise HTTPException(status_code=400, detail=str(exc)) from exc\n",
        "@router.post(\"/paper-preflight\")\ndef paper_preflight(request: PaperRiskPreflightRequest):\n    try:\n        return evaluate_paper_entry(**request.model_dump())\n    except ValueError as exc:\n        raise HTTPException(status_code=400, detail=str(exc)) from exc\n\n\n"
        "@router.post(\"/size\")\ndef paper_position_size(request: PaperPositionSizeRequest):\n"
        "    try:\n        return calculate_live_paper_size(**request.model_dump())\n"
        "    except ValueError as exc:\n        raise HTTPException(status_code=400, detail=str(exc)) from exc\n",
        "paper position sizing route",
    )
    updates[api_path] = api

    main_path = "apps/api/app/main.py"
    main = read(root, main_path)
    main = replace_once(main, 'version="2.4.0"', 'version="2.5.0"', "FastAPI version")
    main = replace_once(main, '"release": "2.4.0"', '"release": "2.5.0"', "root release metadata")
    updates[main_path] = main

    dashboard_path = "apps/dashboard/src/LivePaperPanel.tsx"
    dashboard = read(root, dashboard_path)
    dashboard = replace_once(
        dashboard,
        "  const [quantity, setQuantity] = useState('')\n",
        "  const [quantity, setQuantity] = useState('')\n"
        "  const [accountEquity, setAccountEquity] = useState('')\n"
        "  const [riskPercent, setRiskPercent] = useState('1')\n"
        "  const [stopLossPrice, setStopLossPrice] = useState('')\n"
        "  const [sizeResult, setSizeResult] = useState<any>(null)\n"
        "  const [sizingBusy, setSizingBusy] = useState(false)\n",
        "Live Paper sizing state",
    )
    dashboard = replace_once(
        dashboard,
        "  const openPosition = async () => {\n",
        "  const calculateSize = async () => {\n"
        "    setSizingBusy(true); setError(''); setMessage('')\n"
        "    try {\n"
        "      const result = await post('/risk/size', {\n"
        "        symbol, side, account_equity_usd: Number(accountEquity),\n"
        "        risk_percent: Number(riskPercent), stop_loss_price: Number(stopLossPrice),\n"
        "      }) as any\n"
        "      setSizeResult(result)\n"
        "      if (result.position_preflight_approved) {\n"
        "        setQuantity(String(result.quantity_units))\n"
        "        setMessage(`Sizing proposal ready: ${Number(result.quantity_units).toLocaleString()} base units. No order was placed.`)\n"
        "      } else {\n"
        "        setQuantity('')\n"
        "        setError((result.position_preflight_reasons ?? ['Portfolio preflight rejected this proposal.']).join(' '))\n"
        "      }\n"
        "    } catch (err) { setSizeResult(null); setError((err as Error).message) }\n"
        "    finally { setSizingBusy(false) }\n"
        "  }\n\n"
        "  const openPosition = async () => {\n",
        "Live Paper sizing callback",
    )
    if "BUILD 2.5.0 / LIVE-QUOTE RISK SIZING" not in dashboard:
        dashboard = replace_once(
            dashboard,
            "      <div className=\"data-controls\">\n        <label>Forex pair<select value={symbol} onChange={e => setSymbol(e.target.value)}>",
            "      <div className=\"panel-head\" style={{ marginTop: 18 }}>\n"
            "        <div><div className=\"eyebrow\">BUILD 2.5.0 / LIVE-QUOTE RISK SIZING</div><h2>Position size calculator</h2></div>\n"
            "      </div>\n"
            "      <div className=\"data-controls\">\n"
            "        <label>Account equity (USD)<input type=\"number\" min=\"1\" step=\"any\" placeholder=\"Enter your paper equity\" value={accountEquity} onChange={e => { setAccountEquity(e.target.value); setSizeResult(null); setQuantity('') }} /></label>\n"
            "        <label>Risk per trade (%)<input type=\"number\" min=\"0.01\" max=\"2\" step=\"0.01\" value={riskPercent} onChange={e => { setRiskPercent(e.target.value); setSizeResult(null); setQuantity('') }} /></label>\n"
            "        <label>Stop-loss price (sizing only)<input type=\"number\" min=\"0\" step=\"any\" placeholder=\"Enter price level\" value={stopLossPrice} onChange={e => { setStopLossPrice(e.target.value); setSizeResult(null); setQuantity('') }} /></label>\n"
            "        <button className=\"primary\" onClick={() => void calculateSize()} disabled={sizingBusy || !canOpen || !accountEquity || Number(accountEquity) <= 0 || !stopLossPrice || Number(stopLossPrice) <= 0 || !riskPercent || Number(riskPercent) < 0.01 || Number(riskPercent) > 2}>{sizingBusy ? 'Calculating…' : 'Calculate position size'}</button>\n"
            "      </div>\n"
            "      {sizeResult && <div className={`data-message ${sizeResult.position_preflight_approved ? 'data-success' : 'data-error'}`}>\n"
            "        <b>{Number(sizeResult.quantity_units).toLocaleString()} base units</b> · Estimated stop risk ${Number(sizeResult.estimated_stop_loss_usd).toFixed(2)} USD · {Number(sizeResult.stop_distance_pips).toFixed(1)} pips · Quote age {Number(sizeResult.quote_source.age_seconds).toFixed(1)}s.\n"
            "        <div className=\"data-footnote\">Quote conversion: {Number(sizeResult.quote_to_usd_rate).toFixed(8)} USD per {sizeResult.quote_currency}. {sizeResult.position_preflight_approved ? 'Concentration preflight passed; quantity copied into the paper form.' : 'Concentration preflight rejected; quantity was not copied.'}</div>\n"
            "      </div>}\n"
            "      <p className=\"data-footnote\">The stop price is only a sizing input. It is not attached to the paper position or monitored as an automatic stop. This calculator excludes slippage, commission, gaps and financing.</p>\n"
            "      <div className=\"data-controls\">\n        <label>Forex pair<select value={symbol} onChange={e => setSymbol(e.target.value)}>",
            "Live Paper sizing calculator UI",
        )
    dashboard = replace_once(
        dashboard,
        "onChange={e => setSymbol(e.target.value)}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(x => <option key={x}>{x}</option>)}</select></label>",
        "onChange={e => { setSymbol(e.target.value); setSizeResult(null); setQuantity('') }}>{['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD'].map(x => <option key={x}>{x}</option>)}</select></label>",
        "clear stale sizing when pair changes",
    )
    dashboard = replace_once(
        dashboard,
        "onChange={e => setSide(e.target.value as 'LONG' | 'SHORT')}><option value=\"LONG\">LONG / Buy</option>",
        "onChange={e => { setSide(e.target.value as 'LONG' | 'SHORT'); setSizeResult(null); setQuantity('') }}><option value=\"LONG\">LONG / Buy</option>",
        "clear stale sizing when direction changes",
    )
    updates[dashboard_path] = dashboard

    pyproject_path = "pyproject.toml"
    pyproject = read(root, pyproject_path)
    pyproject = replace_once(pyproject, 'version = "2.4.0"', 'version = "2.5.0"', "Python package version")
    updates[pyproject_path] = pyproject

    readme_path = "README.md"
    readme = read(root, readme_path)
    readme = replace_once(
        readme,
        "**Release:** Build 2.2.0 — Historical Data Operations and Research Validation",
        "**Release:** Build 2.5.0 — Live-Paper Risk-Based Position Sizing",
        "root README release label",
    )
    readme = append_once(readme, """## Build 2.5.0 — Live-quote paper position sizing

Adds `POST /api/risk/size` and a Live Paper calculator. The calculator uses the active MT5 broker's fresh quote, manually entered USD paper equity, a stop-price reference and a risk percentage capped at 2%. JPY/CAD/CHF quote-currency risk is converted with the same broker's fresh USD cross quote. It returns whole base-currency units and checks the existing portfolio concentration policy before copying the quantity into the paper form. It never submits an order. The stop price is not attached to a position or monitored. See `docs/BUILD_2.5.0_HANDOFF.txt`.""")
    updates[readme_path] = readme

    api_readme_path = "apps/api/README.md"
    api_readme = append_once(read(root, api_readme_path), """## Build 2.5.0 position sizing

- `POST /api/risk/size`: calculates a proposed live-paper base-unit quantity from manually entered USD equity, risk percentage, stop reference and fresh active-broker quotes.
- Uses USD identity conversion for USD-quoted pairs and the active broker's fresh USDJPY/USDCAD/USDCHF mid quote for JPY/CAD/CHF quote currencies.
- No order is placed. The stop reference is not persisted or monitored. Existing paper-entry limits are rechecked by the order route.""")
    updates[api_readme_path] = api_readme

    implementation_path = "docs/IMPLEMENTATION_STATUS.md"
    implementation = append_once(read(root, implementation_path), """## Build 2.5.0 — live-paper position sizing

Implemented: active-source/fresh-quote position sizing for seven Forex majors; manually supplied USD account equity; 0.01–2.0% risk-per-trade input ceiling; USDJPY/USDCAD/USDCHF conversion for JPY/CAD/CHF quote currencies; pip-distance and estimated USD stop-loss reporting; existing concentration preflight; Live Paper UI quantity handoff.

Not implemented: stop-loss/take-profit persistence or monitoring, automatic exits, daily-loss or drawdown circuit breakers, combined currency exposure, margin/leverage, financing, broker lot-size rules, broker account-equity reads, historical-paper risk sizing, autonomous strategy execution or real broker execution.""")
    updates[implementation_path] = implementation

    safety_path = "docs/SAFETY_AND_LIMITS.md"
    safety = append_once(read(root, safety_path), """## Build 2.5.0 — position-size calculator boundary

- The calculator is proposal-only. It does not create an order, position or fill.
- Account equity is manually entered in USD; Nexora does not query MT5 account information.
- Risk percentage is hard-capped at 2.0% per calculation. This is a software guardrail, not a recommended risk level.
- Currency conversion uses fresh USD cross quotes from the currently connected MT5 provider/broker; stale, invalid, missing or disconnected quotes fail closed.
- The stop price is only an input to the size calculation. It is not attached to the position, monitored, or auto-executed.
- Estimated stop loss excludes slippage, commission, gaps, financing and execution uncertainty. Whole base units are not broker lots; contract size and minimum/step rules are not checked.
- The existing concentration guard is rechecked by actual paper entry. A successful size calculation is not an execution approval.
- Daily loss, drawdown, multi-currency exposure, margin/leverage, historical-paper risk, automatic paper exits and real execution remain unimplemented. `LIVE_TRADING_ENABLED` remains hard-disabled.""")
    updates[safety_path] = safety

    inventory_path = "docs/FILE_AND_FUNCTION_INVENTORY.md"
    inventory = append_once(read(root, inventory_path), """## Build 2.5.0 inventory appendix

- `apps/api/app/services/paper_risk_sizing.py`: `calculate_size_from_prices` (pure stop-distance sizing); `_active_source`; `_fresh_quote`; `calculate_live_paper_size` (fresh source quote, USD conversion and concentration preflight).
- `apps/api/app/api/portfolio_risk.py`: `PaperPositionSizeRequest`, `paper_position_size`; adds `POST /api/risk/size`.
- `apps/dashboard/src/LivePaperPanel.tsx`: USD-equity/risk/stop-reference inputs, live-quote size request, preflight status and approved quantity handoff to the existing paper form.
- `tests/test_paper_risk_sizing.py`: USD and JPY conversion math, stop-side validation, risk ceiling and non-finite input tests.
- `tests/test_paper_risk_sizing_api.py`: endpoint contract and request validation tests.
- `apps/api/app/main.py`, `pyproject.toml`, root/API README, implementation/safety docs and the master project TXT: release metadata and scope documentation.""")
    updates[inventory_path] = inventory

    master_path = "Everything about project/Everythign about Project.txt"
    master = append_once(read(root, master_path), """NEXORA BUILD 2.5.0 — LIVE-PAPER RISK-BASED POSITION SIZING
===========================================================

Build 2.5.0 adds a proposal-only live-quote position-size calculator for the
seven configured Forex majors. The user supplies USD paper equity, risk
percentage and a stop-price reference. Nexora reads a fresh quote from the
currently connected MT5 provider/broker, uses ask for LONG and bid for SHORT,
and calculates whole base-currency units from stop distance. USD-quoted pairs
use identity conversion; JPY/CAD/CHF quote currencies use a fresh USDJPY,
USDCAD or USDCHF cross quote from the same broker source.

Risk per calculation is capped at 2.0%. The calculator reports the estimated
USD loss at the stop reference and performs the existing five-position/one-
per-pair concentration preflight. When that preflight passes, the dashboard
copies the suggested quantity into the existing Live Paper quantity field.
The existing order API still performs its own entry checks. Calculation never
places an order and reads no broker account balance or credentials.

Critical boundary: the stop-price input is used only for sizing. It is not
attached to the paper position, monitored or automatically executed. Estimated
loss excludes slippage, commission, gaps and financing. Quantity is expressed
as base-currency units, not broker lots; contract size and broker minimum/step
rules are not validated. Stale, invalid, missing or disconnected quote sources
cause sizing to fail closed.

Not yet implemented: protective stop/take-profit orders or automatic exits,
daily-loss and drawdown circuit breakers, combined multi-currency exposure,
margin/leverage, financing, broker account-equity reads, historical-paper risk
governance, autonomous paper strategy execution, and real broker execution.
Real execution remains hard-disabled.
""")
    updates[master_path] = master

    # Compile new and patched Python before applying any project-file changes.
    compile(read(root, "apps/api/app/services/paper_risk_sizing.py"),
            str(root / "apps/api/app/services/paper_risk_sizing.py"), "exec")
    compile(updates[api_path], str(root / api_path), "exec")
    compile(read(root, "tests/test_paper_risk_sizing.py"),
            str(root / "tests/test_paper_risk_sizing.py"), "exec")
    compile(read(root, "tests/test_paper_risk_sizing_api.py"),
            str(root / "tests/test_paper_risk_sizing_api.py"), "exec")

    try:
        for relative, content in updates.items():
            atomic_write(root / relative, content)
    except (OSError, RuntimeError) as exc:
        return fail(f"Could not safely write the overlay: {exc}")

    print("Applied Nexora Build 2.5.0 successfully.")
    print("- Added live-quote USD position sizing and same-source currency conversion.")
    print("- Added portfolio preflight and Live Paper quantity handoff.")
    print("- Updated API/package versions and project handoff/inventory/safety docs.")
    print("- No .env, .data, database, archive, dependency or credential files touched.")
    print("- No broker orders, account-info calls, downloads or automatic execution added.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
