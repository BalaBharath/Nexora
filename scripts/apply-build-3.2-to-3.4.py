from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BASE = "f3438af3c96c20178160629dd8bbe0ce405f07bb"
MARKER = "NEXORA_BUILDS_3_2_TO_3_4"
ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, text=True,
                            capture_output=True, check=False)
    if result.returncode:
        fail(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def read(rel: str) -> str:
    path = ROOT / rel
    if not path.is_file():
        fail(f"Required project file is missing: {rel}")
    return path.read_text(encoding="utf-8")


def patch_once(content: str, before: str, after: str, label: str) -> str:
    if after in content:
        return content
    count = content.count(before)
    if count != 1:
        fail(f"Safe patch stopped for {label}: expected one anchor, found {count}")
    return content.replace(before, after, 1)


def append_once(content: str, text: str, marker: str, label: str) -> str:
    if marker in content:
        return content
    if not content.endswith("\n"):
        content += "\n"
    return content + "\n" + text.rstrip() + "\n"


def write(rel: str, content: str) -> None:
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".nexora-tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def main() -> None:
    branch = git("branch", "--show-current")
    if branch != "main":
        fail(f"Expected branch main, found {branch!r}. Switch to main and retry.")
    head = git("rev-parse", "HEAD")
    # Safe repeat after successful apply but before commit.
    master_path = ROOT / "Everything about project" / "Everythign about Project.txt"
    if master_path.is_file() and MARKER in master_path.read_text(encoding="utf-8"):
        print("Builds 3.2.0–3.4.0 are already applied; no files changed.")
        return
    if head != BASE:
        fail(f"Unexpected HEAD {head}. This overlay requires exact base {BASE}.")
    if subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode != 0:
        fail("Tracked working-tree changes exist. Commit/stash them before applying this overlay.")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode != 0:
        fail("Staged changes exist. Commit/unstage them before applying this overlay.")

    required = [
        "apps/api/app/services/paper_risk_reliability.py",
        "apps/api/app/services/contract_margin.py",
        "apps/api/app/services/historical_risk_controls.py",
        "apps/api/app/api/paper_risk_reliability.py",
        "apps/api/app/api/contract_margin.py",
        "apps/dashboard/src/PaperQuoteReliabilityPanel.tsx",
        "apps/dashboard/src/ContractMarginPanel.tsx",
        "tests/test_paper_risk_reliability.py",
        "tests/test_contract_margin.py",
        "tests/test_historical_risk_controls.py",
        "tests/test_risk_controls_api.py",
        "tests/test_paper_protection_monitor_safety.py",
        "scripts/apply-build-3.2-to-3.4.py",
        "docs/BUILD_3.2_TO_3.4_HANDOFF.txt",
        "README-BUILDS-3.2-3.4-APPLY.txt",
        "NEXORA-BUILDS-3.2-3.4-MANIFEST.txt",
    ]
    for rel in required:
        if not (ROOT / rel).is_file():
            fail(f"Overlay file is missing: {rel}. Extract the complete ZIP into the project root first.")

    updates: dict[str, str] = {}

    # Fail closed: any failed protection sweep pauses the worker until an
    # operator reviews the error and explicitly starts it again.
    rel = "apps/api/app/services/paper_protection_monitor.py"
    c = read(rel)
    c = patch_once(c,
        '                if int(result.get("protected_position_count", 0)) == 0:\n',
        '                if int(result.get("error_count", 0)) > 0:\n'
        '                    with self._lock:\n'
        '                        self._state = "PAUSED_ERROR"\n'
        '                    break\n'
        '                if int(result.get("protected_position_count", 0)) == 0:\n',
        "pause monitor after per-position sweep errors")
    c = patch_once(c,
        '                if "disconnected" in str(exc).lower():\n                    break\n',
        '                with self._lock:\n'
        '                    self._state = "PAUSED_ERROR"\n'
        '                break\n',
        "pause monitor after unexpected worker error")
    c = patch_once(c,
        '        with self._lock:\n            self._state = "STOPPED"\n',
        '        with self._lock:\n'
        '            if self._state != "PAUSED_ERROR":\n'
        '                self._state = "STOPPED"\n',
        "preserve paused monitor state")
    c = patch_once(c,
        '            if not thread or not thread.is_alive():\n                self._state = "STOPPED"\n',
        '            if not thread or not thread.is_alive():\n'
        '                if self._state != "PAUSED_ERROR":\n'
        '                    self._state = "STOPPED"\n',
        "preserve paused state during disconnect cleanup")
    updates[rel] = c

    rel = "apps/dashboard/src/PaperProtectionMonitorPanel.tsx"
    c = read(rel)
    c = patch_once(c,
        "{status?.running ? 'MONITOR RUNNING' : 'MONITOR STOPPED'}",
        "{status?.running ? 'MONITOR RUNNING' : status?.state === 'PAUSED_ERROR' ? 'PAUSED · REVIEW REQUIRED' : 'MONITOR STOPPED'}",
        "monitor paused state badge")
    c = patch_once(c,
        "The monitor never starts automatically. Starting it requires a connected MT5 source and at least one ACTIVE protective level. It stops on MT5 disconnect or API shutdown and does not survive a backend restart. It checks the latest recorded broker quote at the selected polling interval; this is not a guaranteed stop, continuous tick surveillance, or a broker-side order. A quote gap or polling gap can cause a worse simulated close price. LIVE_TRADING_ENABLED remains false.",
        "The monitor never starts automatically. Starting it requires a connected MT5 source and at least one ACTIVE protective level. Any per-position sweep error or unexpected worker failure pauses it with PAUSED · REVIEW REQUIRED; inspect quote reliability and the error before manually rearming. There is no automatic retry or rearm. It stops on MT5 disconnect or API shutdown and does not survive a backend restart. It checks the latest recorded broker quote at the selected polling interval; this is not a guaranteed stop, continuous tick surveillance, or a broker-side order. A quote gap or polling gap can cause a worse simulated close price. LIVE_TRADING_ENABLED remains false.",
        "monitor manual review warning")
    updates[rel] = c

    # Register the new API routers and update release metadata.
    rel = "apps/api/app/main.py"
    c = read(rel)
    c = patch_once(c,
        "from .api.paper_protection_monitor import router as paper_protection_monitor_router\n",
        "from .api.paper_protection_monitor import router as paper_protection_monitor_router\n"
        "from .api.paper_risk_reliability import router as paper_risk_reliability_router\n"
        "from .api.contract_margin import router as contract_margin_router\n",
        "new risk API imports")
    c = patch_once(c, 'version="3.1.0"', 'version="3.4.0"', "FastAPI release version")
    c = patch_once(c,
        "app.include_router(paper_protection_monitor_router)\n",
        "app.include_router(paper_protection_monitor_router)\n"
        "app.include_router(paper_risk_reliability_router)\n"
        "app.include_router(contract_margin_router)\n",
        "risk API router registration")
    c = patch_once(c, '"release": "3.1.0",', '"release": "3.4.0",', "API root release label")
    updates[rel] = c

    # Add request fields without changing the existing defaults or semantics.
    rel = "apps/api/app/domain/schemas.py"
    c = read(rel)
    anchor = '    position_fraction: float = Field(default=0.1, gt=0, le=0.5)\n\n    @field_validator("symbols")'
    replacement = (
        '    position_fraction: float = Field(default=0.1, gt=0, le=0.5)\n'
        '    risk_controls_enabled: bool = False\n'
        '    stop_loss_pct: float = Field(default=1.0, ge=0.01, le=20.0)\n'
        '    take_profit_pct: float | None = Field(default=2.0, ge=0.01, le=100.0)\n'
        '    risk_per_trade_pct: float = Field(default=0.5, ge=0.01, le=2.0)\n'
        '    daily_loss_limit_pct: float | None = Field(default=3.0, ge=0.01, le=50.0)\n'
        '    max_drawdown_limit_pct: float | None = Field(default=10.0, ge=0.01, le=90.0)\n\n'
        '    @field_validator("symbols")'
    )
    c = patch_once(c, anchor, replacement, "historical paper risk request fields")
    updates[rel] = c

    # Hook risk parameters into the existing Historical Paper route.
    rel = "apps/api/app/api/routes.py"
    c = read(rel)
    c = patch_once(c,
        "            request.slippage_bps_per_side, request.position_fraction,\n        )\n",
        "            request.slippage_bps_per_side, request.position_fraction,\n"
        "            risk_controls_enabled=request.risk_controls_enabled,\n"
        "            stop_loss_pct=request.stop_loss_pct,\n"
        "            take_profit_pct=request.take_profit_pct,\n"
        "            risk_per_trade_pct=request.risk_per_trade_pct,\n"
        "            daily_loss_limit_pct=request.daily_loss_limit_pct,\n"
        "            max_drawdown_limit_pct=request.max_drawdown_limit_pct,\n"
        "        )\n",
        "historical-paper risk parameter forwarding")
    updates[rel] = c

    # The risk-aware simulator is selected only when the operator enables it.
    rel = "apps/api/app/services/historical_paper.py"
    c = read(rel)
    c = patch_once(c,
        "from .features import ema, rsi_series\n",
        "from .features import ema, rsi_series\n"
        "from .historical_risk_controls import simulate_historical_symbol_with_risk\n",
        "historical risk simulator import")
    c = patch_once(c,
        "    position_fraction=0.1,\n):\n",
        "    position_fraction=0.1,\n"
        "    risk_controls_enabled=False,\n"
        "    stop_loss_pct=1.0,\n"
        "    take_profit_pct=2.0,\n"
        "    risk_per_trade_pct=0.5,\n"
        "    daily_loss_limit_pct=3.0,\n"
        "    max_drawdown_limit_pct=10.0,\n):\n",
        "historical paper simulator parameters")
    c = patch_once(c,
        '    if not 0 < position_fraction <= 0.5:\n'
        '        raise ValueError("Capital allocation per entry must be greater than 0 and no more than 50%")\n',
        '    if not 0 < position_fraction <= 0.5:\n'
        '        raise ValueError("Capital allocation per entry must be greater than 0 and no more than 50%")\n'
        '    if risk_controls_enabled:\n'
        '        if not 0.01 <= float(stop_loss_pct) <= 20.0:\n'
        '            raise ValueError("stop_loss_pct must be between 0.01 and 20")\n'
        '        if take_profit_pct is not None and not 0.01 <= float(take_profit_pct) <= 100.0:\n'
        '            raise ValueError("take_profit_pct must be between 0.01 and 100")\n'
        '        if not 0.01 <= float(risk_per_trade_pct) <= 2.0:\n'
        '            raise ValueError("risk_per_trade_pct must be between 0.01 and 2")\n'
        '        if daily_loss_limit_pct is not None and not 0.01 <= float(daily_loss_limit_pct) <= 50.0:\n'
        '            raise ValueError("daily_loss_limit_pct must be between 0.01 and 50")\n'
        '        if max_drawdown_limit_pct is not None and not 0.01 <= float(max_drawdown_limit_pct) <= 90.0:\n'
        '            raise ValueError("max_drawdown_limit_pct must be between 0.01 and 90")\n',
        "historical paper risk parameter validation")
    old_call = (
        '        results.append(_simulate_symbol(\n'
        '            symbol, bars, sub_account, strategy_id,\n'
        '            float(cost_bps_per_side), float(slippage_bps_per_side), float(position_fraction),\n'
        '        ))\n'
    )
    new_call = (
        '        if risk_controls_enabled:\n'
        '            results.append(simulate_historical_symbol_with_risk(\n'
        '                symbol=symbol, bars=bars, starting_capital=sub_account, strategy_id=strategy_id,\n'
        '                cost_bps_per_side=float(cost_bps_per_side),\n'
        '                slippage_bps_per_side=float(slippage_bps_per_side),\n'
        '                position_fraction=float(position_fraction), stop_loss_pct=float(stop_loss_pct),\n'
        '                take_profit_pct=float(take_profit_pct) if take_profit_pct is not None else None,\n'
        '                risk_per_trade_pct=float(risk_per_trade_pct),\n'
        '                daily_loss_limit_pct=float(daily_loss_limit_pct) if daily_loss_limit_pct is not None else None,\n'
        '                max_drawdown_limit_pct=float(max_drawdown_limit_pct) if max_drawdown_limit_pct is not None else None,\n'
        '            ))\n'
        '        else:\n'
        '            results.append(_simulate_symbol(\n'
        '                symbol, bars, sub_account, strategy_id,\n'
        '                float(cost_bps_per_side), float(slippage_bps_per_side), float(position_fraction),\n'
        '            ))\n'
    )
    c = patch_once(c, old_call, new_call, "historical paper risk simulator selection")
    c = patch_once(c,
        '        "position_fraction": float(position_fraction),\n'
        '        "cost_bps_per_side": float(cost_bps_per_side),\n',
        '        "position_fraction": float(position_fraction),\n'
        '        "risk_controls_enabled": bool(risk_controls_enabled),\n'
        '        "stop_loss_pct": float(stop_loss_pct) if risk_controls_enabled else None,\n'
        '        "take_profit_pct": float(take_profit_pct) if risk_controls_enabled and take_profit_pct is not None else None,\n'
        '        "risk_per_trade_pct": float(risk_per_trade_pct) if risk_controls_enabled else None,\n'
        '        "daily_loss_limit_pct": float(daily_loss_limit_pct) if risk_controls_enabled and daily_loss_limit_pct is not None else None,\n'
        '        "max_drawdown_limit_pct": float(max_drawdown_limit_pct) if risk_controls_enabled and max_drawdown_limit_pct is not None else None,\n'
        '        "risk_control_summary": ({\n'
        '            "stop_loss_exits": sum(int(item.get("stop_loss_exits", 0)) for item in results),\n'
        '            "take_profit_exits": sum(int(item.get("take_profit_exits", 0)) for item in results),\n'
        '            "daily_limit_blocked_entries": sum(int(item.get("daily_limit_blocked_entries", 0)) for item in results),\n'
        '            "drawdown_limit_blocked_entries": sum(int(item.get("drawdown_limit_blocked_entries", 0)) for item in results),\n'
        '            "per_symbol": [{key: item.get(key) for key in ("symbol", "stop_loss_exits", "take_profit_exits", "max_drawdown_pct", "currency_note")} for item in results],\n'
        '        } if risk_controls_enabled else None),\n'
        '        "cost_bps_per_side": float(cost_bps_per_side),\n',
        "historical paper summary risk metrics")
    c = patch_once(c,
        '        "position_fraction": float(position_fraction),\n'
        '    }\n'
        '    with db_session() as conn:\n',
        '        "position_fraction": float(position_fraction),\n'
        '        "risk_controls_enabled": bool(risk_controls_enabled),\n'
        '        "stop_loss_pct": float(stop_loss_pct) if risk_controls_enabled else None,\n'
        '        "take_profit_pct": float(take_profit_pct) if risk_controls_enabled and take_profit_pct is not None else None,\n'
        '        "risk_per_trade_pct": float(risk_per_trade_pct) if risk_controls_enabled else None,\n'
        '        "daily_loss_limit_pct": float(daily_loss_limit_pct) if risk_controls_enabled and daily_loss_limit_pct is not None else None,\n'
        '        "max_drawdown_limit_pct": float(max_drawdown_limit_pct) if risk_controls_enabled and max_drawdown_limit_pct is not None else None,\n'
        '    }\n'
        '    with db_session() as conn:\n',
        "historical paper persisted configuration")
    c = patch_once(c,
        '    }\n\n    config = {\n        "symbols": selected,\n',
        '    }\n\n'
        '    if risk_controls_enabled:\n'
        '        summary["simulation_unit"] = "ABSTRACT_UNSPECIFIED_CAPITAL_UNITS"\n'
        '        summary["financial_unit_note"] = "Simulation-capital units only; no broker account currency, quote-currency conversion, contract size or pip-value accounting is modeled."\n'
        '        summary["max_drawdown_scope"] = "WORST_SINGLE_SYMBOL"\n'
        '        summary["per_symbol_results"] = [{\n'
        '            "symbol": item["symbol"],\n'
        '            "starting_capital_units": round(sub_account, 2),\n'
        '            "net_pnl_units": round(float(item["net_pnl"]), 2),\n'
        '            "ending_capital_units": round(float(item["ending_capital"]), 2),\n'
        '            "trade_count": int(item["trades"]),\n'
        '            "max_drawdown_pct": round(float(item["max_drawdown_pct"]), 4),\n'
        '            "stop_loss_exits": int(item.get("stop_loss_exits", 0)),\n'
        '            "take_profit_exits": int(item.get("take_profit_exits", 0)),\n'
        '            "daily_limit_blocked_entries": int(item.get("daily_limit_blocked_entries", 0)),\n'
        '            "drawdown_limit_blocked_entries": int(item.get("drawdown_limit_blocked_entries", 0)),\n'
        '        } for item in results]\n'
        '\n'
        '    config = {\n        "symbols": selected,\n',
        "historical paper per-symbol simulation results")

    rel_risk = "apps/api/app/services/historical_risk_controls.py"
    risk_source = read(rel_risk)
    risk_source = patch_once(risk_source,
        '"Per-symbol quote-currency simulation units; results are not converted into a common USD portfolio currency."',
        '"Abstract simulation-capital units only; no broker account currency, quote-currency conversion, contract size or pip-value accounting is modeled."',
        "historical simulation unit caveat")
    updates[rel_risk] = risk_source

    c = patch_once(c,
        '            "Cost and slippage are user-supplied assumptions",\n'
        '            "Not a live broker execution or profitability guarantee",\n',
        '            "Cost and slippage are user-supplied assumptions",\n'
        '            "Risk-aware mode uses OHLC protective levels; if stop and target are both touched in one candle, stop is assumed first",\n'
        '            "Risk-aware mode reports abstract simulation-capital units, not broker account currency or quote-currency P&L",\n'
        '            "Not a live broker execution or profitability guarantee",\n',
        "historical paper limitations")
    updates[rel] = c

    # Add the reliability and contract/margin panels to Data Hub.
    rel = "apps/dashboard/src/DataHub.tsx"
    c = read(rel)
    c = patch_once(c,
        "import PaperProtectionMonitorPanel from './PaperProtectionMonitorPanel'\n",
        "import PaperProtectionMonitorPanel from './PaperProtectionMonitorPanel'\n"
        "import PaperQuoteReliabilityPanel from './PaperQuoteReliabilityPanel'\n"
        "import ContractMarginPanel from './ContractMarginPanel'\n",
        "Data Hub new panel imports")
    c = patch_once(c,
        "FOREX DATA INTELLIGENCE / BUILD 3.1.0",
        "FOREX DATA INTELLIGENCE / BUILD 3.4.0",
        "Data Hub release heading")
    c = patch_once(c,
        "      <PaperProtectionMonitorPanel />\n",
        "      <PaperProtectionMonitorPanel />\n"
        "      <PaperQuoteReliabilityPanel />\n"
        "      <ContractMarginPanel />\n",
        "Data Hub new panel render")
    updates[rel] = c

    # Add optional risk configuration to the existing Historical Paper form.
    rel = "apps/dashboard/src/App.tsx"
    c = read(rel)
    c = patch_once(c,
        "  const [allocationPct, setAllocationPct] = useState('10')\n",
        "  const [allocationPct, setAllocationPct] = useState('10')\n"
        "  const [riskControlsEnabled, setRiskControlsEnabled] = useState(false)\n"
        "  const [stopLossPct, setStopLossPct] = useState('1')\n"
        "  const [takeProfitPct, setTakeProfitPct] = useState('2')\n"
        "  const [riskPerTradePct, setRiskPerTradePct] = useState('0.5')\n"
        "  const [dailyLossLimitPct, setDailyLossLimitPct] = useState('3')\n"
        "  const [maxDrawdownLimitPct, setMaxDrawdownLimitPct] = useState('10')\n",
        "Historical Paper risk state")
    c = patch_once(c,
        "        position_fraction: Number(allocationPct) / 100,\n",
        "        position_fraction: Number(allocationPct) / 100,\n"
        "        risk_controls_enabled: riskControlsEnabled,\n"
        "        stop_loss_pct: Number(stopLossPct),\n"
        "        take_profit_pct: Number(takeProfitPct),\n"
        "        risk_per_trade_pct: Number(riskPerTradePct),\n"
        "        daily_loss_limit_pct: Number(dailyLossLimitPct),\n"
        "        max_drawdown_limit_pct: Number(maxDrawdownLimitPct),\n",
        "Historical Paper risk payload")
    c = patch_once(c,
        "        <div className=\"nx-market-picker\">\n",
        "        <div className=\"nx-risk-config\">\n"
        "          <label className=\"nx-checkbox-option\"><input type=\"checkbox\" checked={riskControlsEnabled} onChange={event => setRiskControlsEnabled(event.target.checked)} /> Enable historical protective and risk controls</label>\n"
        "          {riskControlsEnabled && <div className=\"nx-form-grid\">\n"
        "            <label>Stop-loss distance (%)<input type=\"number\" min=\"0.01\" max=\"20\" step=\"0.01\" value={stopLossPct} onChange={event => setStopLossPct(event.target.value)} required /></label>\n"
        "            <label>Take-profit distance (%)<input type=\"number\" min=\"0.01\" max=\"100\" step=\"0.01\" value={takeProfitPct} onChange={event => setTakeProfitPct(event.target.value)} required /></label>\n"
        "            <label>Risk budget per trade (%)<input type=\"number\" min=\"0.01\" max=\"2\" step=\"0.01\" value={riskPerTradePct} onChange={event => setRiskPerTradePct(event.target.value)} required /></label>\n"
        "            <label>Daily realized-loss stop (%)<input type=\"number\" min=\"0.01\" max=\"50\" step=\"0.01\" value={dailyLossLimitPct} onChange={event => setDailyLossLimitPct(event.target.value)} required /></label>\n"
        "            <label>Maximum realized drawdown stop (%)<input type=\"number\" min=\"0.01\" max=\"90\" step=\"0.01\" value={maxDrawdownLimitPct} onChange={event => setMaxDrawdownLimitPct(event.target.value)} required /></label>\n"
        "            <p className=\"data-footnote\">Sizing uses risk budget divided by stop distance, then is capped by the existing capital-allocation setting. Stops are checked on OHLC bars; if stop and target are both hit in one candle, stop-loss is assumed first.</p>\n"
        "          </div>}\n"
        "        </div>\n"
        "        <div className=\"nx-market-picker\">\n",
        "Historical Paper risk controls UI")
    c = patch_once(c,
        "        <div className=\"nx-result-foot\"><span>{historicalResult.start_date} → {historicalResult.end_date} · {historicalResult.timeframe}</span><span>Allocation per entry: {fmt(historicalResult.position_fraction * 100, 0)}% · No order list displayed</span></div>\n",
        "        <div className=\"nx-result-foot\"><span>{historicalResult.start_date} → {historicalResult.end_date} · {historicalResult.timeframe}</span><span>Allocation per entry: {fmt(historicalResult.position_fraction * 100, 0)}% · No order list displayed</span></div>\n"
        "        {historicalResult.risk_controls_enabled && <div className=\"nx-inline-warning\">Risk controls active · SL exits: {historicalResult.risk_control_summary?.stop_loss_exits ?? 0} · TP exits: {historicalResult.risk_control_summary?.take_profit_exits ?? 0} · Daily-limit blocks: {historicalResult.risk_control_summary?.daily_limit_blocked_entries ?? 0} · Drawdown-limit blocks: {historicalResult.risk_control_summary?.drawdown_limit_blocked_entries ?? 0}. Results use abstract simulation-capital units, not broker currency or account P&amp;L.</div>}\n",
        "Historical Paper risk result display")
    c = patch_once(c,
        "        {historicalResult.risk_controls_enabled && <div className=\"nx-inline-warning\">Risk controls active · SL exits: {historicalResult.risk_control_summary?.stop_loss_exits ?? 0} · TP exits: {historicalResult.risk_control_summary?.take_profit_exits ?? 0} · Daily-limit blocks: {historicalResult.risk_control_summary?.daily_limit_blocked_entries ?? 0} · Drawdown-limit blocks: {historicalResult.risk_control_summary?.drawdown_limit_blocked_entries ?? 0}. Results use abstract simulation-capital units, not broker currency or account P&amp;L.</div>}\n",
        "        {historicalResult.risk_controls_enabled && <section className=\"nx-panel\"><div className=\"nx-panel-title\"><div><span className=\"nx-eyebrow\">HISTORICAL RISK MODE</span><h2>Per-pair simulation results</h2></div></div><p className=\"data-footnote\">Each pair is simulated in abstract capital units. Contract size, pip value, quote-currency conversion and broker-account currency are not modeled.</p><div className=\"nx-table-wrap\"><table><thead><tr><th>Pair</th><th>Net result (units)</th><th>Ending units</th><th>Trades</th><th>Max drawdown</th><th>SL exits</th><th>TP exits</th></tr></thead><tbody>{(historicalResult.per_symbol_results || []).map((item: any) => <tr key={item.symbol}><td><b>{item.symbol}</b></td><td>{money(item.net_pnl_units)}</td><td>{money(item.ending_capital_units)}</td><td>{fmt(item.trade_count, 0)}</td><td>{fmt(item.max_drawdown_pct, 2)}%</td><td>{item.stop_loss_exits}</td><td>{item.take_profit_exits}</td></tr>)}</tbody></table></div></section>}\n",
        "Historical Paper per-symbol results table")
    metric_patches = [
        ('<Metric label="Starting capital" value={money(historicalResult.initial_capital)} note="Simulation units" />',
         '<Metric label="Starting capital" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.initial_capital, 2) : money(historicalResult.initial_capital)} note={historicalResult.risk_controls_enabled ? "Abstract units (not USD)" : "Simulation units"} />'),
        ('<Metric label="Gross profit" value={money(historicalResult.gross_profit)} accent="positive" />',
         '<Metric label="Gross profit" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.gross_profit, 2) : money(historicalResult.gross_profit)} accent="positive" />'),
        ('<Metric label="Gross loss" value={money(historicalResult.gross_loss)} accent="negative" />',
         '<Metric label="Gross loss" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.gross_loss, 2) : money(historicalResult.gross_loss)} accent="negative" />'),
        ('<Metric label="Total cuttings" value={money(historicalResult.total_costs)} note="Cost + slippage" />',
         '<Metric label="Total costs" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.total_costs, 2) : money(historicalResult.total_costs)} note="Cost + slippage" />'),
        ("""<Metric label="Net P&L" value={money(historicalResult.net_pnl)} accent={historicalResult.net_pnl >= 0 ? 'positive' : 'negative'} note={`${fmt(historicalResult.net_return_pct, 2)}% return`} />""",
         """<Metric label="Net P&L" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.net_pnl, 2) : money(historicalResult.net_pnl)} accent={historicalResult.net_pnl >= 0 ? 'positive' : 'negative'} note={`${fmt(historicalResult.net_return_pct, 2)}% return${historicalResult.risk_controls_enabled ? ' · abstract units' : ''}`} />"""),
        ('<Metric label="Ending balance" value={money(historicalResult.ending_capital)} />',
         '<Metric label="Ending balance" value={historicalResult.risk_controls_enabled ? fmt(historicalResult.ending_capital, 2) : money(historicalResult.ending_capital)} />'),
    ]
    for before, after in metric_patches:
        c = patch_once(c, before, after, "Historical Paper currency-safe result metric")
    c = patch_once(c,
        '{money(run.net_pnl)}</strong>',
        '{run.risk_controls_enabled ? `${fmt(run.net_pnl, 2)} units` : money(run.net_pnl)}</strong>',
        "Historical Paper saved-run currency label")
    c = patch_once(c,
        '{money(item.net_pnl_units)}</td><td>{money(item.ending_capital_units)}</td>',
        '{fmt(item.net_pnl_units, 2)}</td><td>{fmt(item.ending_capital_units, 2)}</td>',
        "Historical Paper per-pair abstract-unit formatting")
    c = patch_once(c,
        '<th>Max drawdown</th>',
        '<th>Max per-pair drawdown</th>',
        "Historical Paper drawdown scope label")
    updates[rel] = c

    # Package release metadata and safety notes.
    rel = "pyproject.toml"
    c = read(rel)
    c = patch_once(c, 'version = "3.1.0"', 'version = "3.4.0"', "Python project version")
    updates[rel] = c

    rel = "README.md"
    c = read(rel)
    c = patch_once(c,
        "**Release:** Builds 2.9.0–3.1.0 — Managed Paper Protection Monitoring",
        "**Release:** Builds 3.2.0–3.4.0 — Risk Reliability and Historical Paper Controls",
        "root README release label")
    updates[rel] = c

    docs = {
        "README.md": """## Builds 3.2.0–3.4.0 — risk reliability, margin estimates and historical-paper controls

Build 3.2.0 adds local active-broker quote-quality inspection for all seven configured Forex pairs and append-only reliability audit snapshots. It does not connect MT5 or operate the tick recorder. Separately, the protection monitor pauses to PAUSED_ERROR after any failed sweep/worker exception and requires manual review/rearm. Build 3.3.0 adds an offline contract/lot/margin estimator based only on operator-entered broker specifications and conversion assumptions; it does not read broker account data. Build 3.4.0 adds opt-in stop-loss/take-profit replay, risk-budget sizing, daily realized-loss entry blocks and realized drawdown entry blocks to Historical Paper. All services are local and use existing free dependencies; there are no paid APIs, cloud services or data downloads.

Historical risk outputs are abstract simulation-capital units (not broker currency or quote-currency P&L), not a consolidated USD portfolio. Stop/target checks use OHLC bars; if both levels occur in the same candle, stop-loss is assumed first. The outputs are research diagnostics, not broker-accurate fills or evidence of profitability. Real order execution remains hard-disabled.""",
        "apps/api/README.md": """## Builds 3.2.0–3.4.0 risk tooling

- `GET /api/risk/reliability`: read-only status of latest active-broker recorded quotes across the configured pairs.
- `POST /api/risk/reliability/audit`: append an immutable local quote-quality audit.
- `GET /api/risk/reliability/history`: read recent audit snapshots.
- `POST /api/risk/contract-margin/calculate`: offline margin estimate from explicit contract, lot, leverage, price, conversion and equity assumptions.
- Historical Paper accepts optional `risk_controls_enabled`, `stop_loss_pct`, `take_profit_pct`, `risk_per_trade_pct`, `daily_loss_limit_pct` and `max_drawdown_limit_pct` fields.

Reliability inspection never connects to MT5 or starts/stops the recorder. The monitor independently pauses fail-closed after any failed sweep/worker error and requires manual review/rearm. The margin calculator does not fetch broker specifications or account equity. Historical mode remains OHLC-only and reports abstract simulation-capital units, not broker currency or quote-currency P&L. No paid service, cloud dependency, network market download or real order route is added.""",
        "docs/IMPLEMENTATION_STATUS.md": """## Builds 3.2.0–3.4.0

Implemented: local quote-quality inspection for the seven configured pairs; append-only quote reliability audit history; offline contract/lot-step/margin estimates from manually supplied specifications and conversion assumptions; optional Historical Paper risk-aware replay with risk-budget sizing, stop-loss/take-profit checks, daily realized-loss entry blocks and realized drawdown entry blocks.

Not implemented: automatic monitor recovery/rearm after an error; automatic broker contract metadata discovery; broker account equity/free-margin reads; conversion of all historical pair P&L into a common USD portfolio; tick-level historical exits; intrabar path reconstruction; financing/swap, liquidity, market impact or actual broker execution. Historical risk mode is opt-in and one-position-per-symbol. Its subaccounts are abstract simulation-capital units.""",
        "docs/SAFETY_AND_LIMITS.md": """## Builds 3.2.0–3.4.0 safety boundaries

- Quote reliability uses the latest locally recorded `live_ticks` row from the active provider/broker. It is observational only; it does not connect MT5, start/stop the tick recorder or guarantee feed continuity. The monitor separately pauses fail-closed after a failed protective sweep or unexpected worker exception; operator review and manual rearm are required. Audits are append-only SQLite records.
- Contract/margin estimates use operator-supplied contract size, minimum/step volume, leverage, price, quote-to-USD conversion and equity. These assumptions must be copied from the selected broker's instrument specification and verified by the operator. No MT5 account information or broker contract metadata is read. A passed estimate is not an order approval.
- Historical risk controls are opt-in. Entry notional is the smaller of risk budget divided by stop distance and the existing per-entry capital-allocation cap. OHLC checks use stop-first conservative handling when stop and target are both touched within one candle; gaps and intrabar sequencing cannot be reconstructed from OHLC.
- Historical runs keep equal subaccounts per selected pair. P&L uses abstract simulation-capital units only. Contract size, pip value, broker account currency and quote-currency conversion are not modeled; do not interpret results as broker-account P&L.
- Daily loss and drawdown stops use realized simulation P&L only and block later entries; they do not forcibly liquidate an open position. One open position per selected symbol is simulated; there is no portfolio-wide cross-pair concurrency or exposure governor in this historical layer.
- No paid API, hosted service, GPU or external data download is introduced. `LIVE_TRADING_ENABLED` remains hard-disabled.""",
        "docs/FILE_AND_FUNCTION_INVENTORY.md": """## Builds 3.2.0–3.4.0 inventory appendix

- `apps/api/app/services/paper_risk_reliability.py`: `ensure_reliability_schema`, `inspect_quote_reliability`, `record_quote_reliability_audit`, `list_quote_reliability_audits`; rejects non-finite quote-age thresholds.
- `apps/api/app/services/paper_protection_monitor.py`: fail-closed `PAUSED_ERROR` state on sweep/worker errors; manual review and rearm only.
- `apps/dashboard/src/PaperProtectionMonitorPanel.tsx`: PAUSED / REVIEW REQUIRED status and manual recovery guidance.
- `apps/api/app/api/paper_risk_reliability.py`: quote reliability snapshot, append-only audit and audit-history routes.
- `apps/api/app/services/contract_margin.py`: `_positive`, `calculate_contract_margin`; offline lot-step normalization, notional and margin calculation.
- `apps/api/app/api/contract_margin.py`: `ContractMarginRequest` and `contract_margin` route.
- `apps/api/app/services/historical_risk_controls.py`: `_finite`, `_bar_day`, `simulate_historical_symbol_with_risk`; OHLC protective exits, risk-budget sizing and realized circuit-breaker entry blocks.
- `apps/dashboard/src/PaperQuoteReliabilityPanel.tsx`: quote quality inspection and audit history.
- `apps/dashboard/src/ContractMarginPanel.tsx`: manually parameterized contract/margin estimate UI.
- `apps/dashboard/src/DataHub.tsx`: registers the new Data Hub panels.
- `apps/dashboard/src/App.tsx`: opt-in risk controls and result summary for Historical Paper.
- `apps/api/app/main.py`, `apps/api/app/domain/schemas.py`, `apps/api/app/api/routes.py`, `apps/api/app/services/historical_paper.py`: API wiring and optional Historical Paper risk configuration.
- Tests: `test_paper_risk_reliability.py`, `test_contract_margin.py`, `test_historical_risk_controls.py`.""",
        "Everything about project/Everythign about Project.txt": """NEXORA BUILDS 3.2.0–3.4.0 — RISK RELIABILITY, CONTRACT MODEL AND HISTORICAL RISK CONTROLS

BUILD 3.2.0 — QUOTE RELIABILITY
Local read-only inspection across the seven configured Forex pairs. Shows the
latest active-broker recorded quote as FRESH, STALE, INVALID, MISSING or
DISCONNECTED, including age and reason. Explicit audits are appended to a
separate SQLite table with immutable audit history. This does not connect MT5
or start/stop the tick recorder. The protection monitor separately pauses into
PAUSED_ERROR after a failed sweep or unexpected worker exception; manual review
and explicit rearm are required.

BUILD 3.3.0 — OFFLINE CONTRACT AND MARGIN MODEL
An offline calculator accepts operator-supplied contract size, minimum lot,
lot step, leverage, reference price, quote-to-USD conversion and account
assumptions. It normalizes lot volume down to the configured step and estimates
notional, required margin, free margin and margin usage. It makes no broker
metadata/account calls and creates no orders. Inputs must be verified against
the selected broker's current instrument contract specification.

BUILD 3.4.0 — HISTORICAL PAPER RISK CONTROLS
Opt-in OHLC replay with risk-budget position sizing, stop-loss/take-profit
levels, realized daily-loss entry blocks and realized drawdown entry blocks.
Sizing is the smaller of risk-budget/stop-distance and the existing allocation
cap. If one candle touches both stop and target, stop-loss is assumed first.
Risk exits are simulated at OHLC levels, not tick-level or guaranteed fills.

IMPORTANT HISTORICAL CURRENCY BOUNDARY
Historical risk-mode pair simulations use abstract simulation-capital units.
Contract size, pip value, broker account currency and quote-currency conversion
are not modeled. Results are not broker-account P&L.
The historical layer remains one position per pair, with no portfolio-wide
cross-pair concurrency governor or broker margin engine.

FREE / LOCAL / SAFETY
No paid APIs, cloud services, GPU requirements or market downloads are added.
No account information is read. No real broker order route is added.
LIVE_TRADING_ENABLED remains hard-disabled.

NEXORA_BUILDS_3_2_TO_3_4""",
    }
    for rel, body in docs.items():
        c = read(rel)
        updates[rel] = append_once(c, body, MARKER, rel)

    # Validate every Python file before writing anything.
    python_files = [
        "apps/api/app/main.py", "apps/api/app/domain/schemas.py",
        "apps/api/app/api/routes.py", "apps/api/app/services/historical_paper.py",
        "apps/api/app/services/paper_protection_monitor.py",
        *[p for p in required if p.endswith(".py")],
    ]
    for rel in python_files:
        source = updates.get(rel, read(rel))
        try:
            compile(source, rel, "exec")
        except SyntaxError as exc:
            fail(f"Syntax validation failed for {rel}: {exc}")

    for rel, content in updates.items():
        write(rel, content)

    print("Nexora Builds 3.2.0–3.4.0 applied successfully.")
    print("- 3.2: local quote-quality inspection, append-only audit history and fail-closed monitor pause after errors.")
    print("- 3.3: offline contract/lot-step/margin estimator using operator-supplied assumptions.")
    print("- 3.4: opt-in Historical Paper stop/target, risk sizing, realized entry circuit breakers and per-pair simulation detail.")
    print("- No paid APIs, cloud services, GPU, market downloads, broker account reads or real orders.")
    print("- Existing .env, .data, SQLite databases, MT5 settings, .venv and node_modules are preserved.")
    print("Run focused tests, full backend tests and dashboard production build before direct push to main.")


if __name__ == "__main__":
    main()
