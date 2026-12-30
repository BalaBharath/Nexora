from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UTF8 = "utf-8"
ORIGINALS: dict[Path, bytes | None] = {}


def remember(path: Path) -> None:
    if path not in ORIGINALS:
        ORIGINALS[path] = path.read_bytes() if path.is_file() else None


def read(rel: str) -> str:
    path = ROOT / rel
    if not path.is_file():
        raise RuntimeError(f"Required project file is missing: {rel}")
    return path.read_text(encoding=UTF8)


def write(rel: str, content: str) -> None:
    path = ROOT / rel
    remember(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding=UTF8, newline="\n")


def replace_exact(rel: str, old: str, new: str, expected: int = 1) -> None:
    content = read(rel)
    found = content.count(old)
    if found != expected:
        raise RuntimeError(
            f"Refusing an unsafe update to {rel}: expected {expected} occurrence(s), found {found}."
        )
    write(rel, content.replace(old, new))


def main() -> int:
    if not (ROOT / "apps/api/app/main.py").exists() or not (ROOT / "apps/dashboard/src/App.tsx").exists():
        raise RuntimeError("Run this updater from the Nexora project overlay; the expected source tree was not found.")

    # 1. Forex-only domain universe. Existing database rows are intentionally retained.
    write("apps/api/app/domain/instruments.py", '''INSTRUMENTS = [
    {"symbol": "EURUSD", "name": "Euro / US Dollar", "asset_class": "FOREX", "base": "EUR", "quote": "USD", "research_only": True},
    {"symbol": "GBPUSD", "name": "British Pound / US Dollar", "asset_class": "FOREX", "base": "GBP", "quote": "USD", "research_only": True},
    {"symbol": "USDJPY", "name": "US Dollar / Japanese Yen", "asset_class": "FOREX", "base": "USD", "quote": "JPY", "research_only": True},
    {"symbol": "AUDUSD", "name": "Australian Dollar / US Dollar", "asset_class": "FOREX", "base": "AUD", "quote": "USD", "research_only": True},
    {"symbol": "USDCAD", "name": "US Dollar / Canadian Dollar", "asset_class": "FOREX", "base": "USD", "quote": "CAD", "research_only": True},
    {"symbol": "USDCHF", "name": "US Dollar / Swiss Franc", "asset_class": "FOREX", "base": "USD", "quote": "CHF", "research_only": True},
    {"symbol": "NZDUSD", "name": "New Zealand Dollar / US Dollar", "asset_class": "FOREX", "base": "NZD", "quote": "USD", "research_only": True},
]

TIMEFRAMES = {
    "1m": "SHORT_TERM",
    "5m": "SHORT_TERM",
    "15m": "INTRADAY",
    "1h": "INTRADAY",
    "4h": "SWING",
    "1d": "SWING",
}


def get_instruments():
    return [dict(item) for item in INSTRUMENTS]


def get_instrument(symbol: str):
    key = symbol.upper().replace("/", "").strip()
    return next((dict(item) for item in INSTRUMENTS if item["symbol"] == key), None)


def validate_timeframe(timeframe: str):
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {timeframe}. Use {', '.join(TIMEFRAMES)}")
    return TIMEFRAMES[timeframe]
''')

    # 2. Forex-only agent catalogue. Future capabilities are explicitly labelled.
    write("apps/api/app/services/agents.py", '''AGENTS = [
    {"id": "global_orchestrator", "name": "Forex Market Orchestrator", "parent": None, "status": "IMPLEMENTED", "description": "Coordinates the local Forex scan pipeline and records a complete decision trace."},
    {"id": "market_data_quality", "name": "Market Data Quality", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Checks imported Forex bar availability and validation; live feed freshness checks are not connected yet."},
    {"id": "forex_intelligence", "name": "Forex Intelligence", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Researches the seven configured major pairs and computes a basic currency-strength proxy."},
    {"id": "currency_strength", "name": "Currency Strength Research", "parent": "forex_intelligence", "status": "PARTIAL", "description": "Computes a simple relative currency-strength estimate from available pair returns; not a trained model."},
    {"id": "pair_relationships", "name": "Pair Relationship Research", "parent": "forex_intelligence", "status": "PARTIAL", "description": "Computes rolling correlations from locally archived pair returns; regime-aware dependence is not implemented."},
    {"id": "session_intelligence", "name": "Forex Session Intelligence", "parent": "forex_intelligence", "status": "NOT_IMPLEMENTED", "description": "Planned broker-calendar-aware London, New York, Asia and overlap-session analysis."},
    {"id": "microstructure_intelligence", "name": "Forex Microstructure Intelligence", "parent": "forex_intelligence", "status": "NOT_IMPLEMENTED", "description": "Planned bid/ask tick, spread, quote-update and broker-provided market-book analysis."},
    {"id": "feature_engine", "name": "Feature Engine", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Computes EMA, RSI, ATR and recent return summaries from archived bars."},
    {"id": "regime_classifier", "name": "Market Regime Classifier", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Simple EMA trend label; no HMM or online change-point detection."},
    {"id": "strategy_pool", "name": "Forex Strategy Pool", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Generates transparent EMA-cross and RSI-extreme baseline candidates for registered Forex pairs."},
    {"id": "opportunity_competition", "name": "Opportunity Competition", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Ranks eligible candidates by expected net edge and confidence."},
    {"id": "portfolio_allocator", "name": "Currency Exposure Allocator", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Applies a simple paper-position count limit; currency-factor and portfolio optimisation are not implemented."},
    {"id": "risk_governor", "name": "Independent Risk Governor", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Applies deterministic eligibility gates; there is no ML/LLM override path."},
    {"id": "paper_execution", "name": "Paper Execution", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Creates simplified simulated paper fills and position records."},
    {"id": "market_memory", "name": "Market Memory & Event Archive", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Persists imported Forex bars, timestamped events, decisions, run traces and checkpoints."},
    {"id": "news_intelligence", "name": "Forex News & Macro Intelligence", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Manual event capture only; GDELT, official macro feeds, NLP and source verification are not connected."},
    {"id": "recovery_replay", "name": "Recovery & Replay", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Stores watermarks/checkpoints and offers read-only event replay; provider gap-fill is not connected."},
    {"id": "backtester", "name": "Historical Forex Backtester", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Bar-based baseline simulation with configurable cost and slippage assumptions."},
    {"id": "research_lab", "name": "Autonomous Forex Research Laboratory", "parent": None, "status": "RESEARCH_ONLY", "description": "Experiment/model registry metadata only; isolated from execution."},
    {"id": "evolutionary_search", "name": "Evolutionary Strategy Search", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future Forex hypothesis and parameter evolution module."},
    {"id": "reinforcement_learning", "name": "Reinforcement Learning Trainer", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "No RL training code or GPU job runner in this release."},
    {"id": "meta_learning", "name": "Meta-Learning Router", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future research candidate; no model currently trained."},
    {"id": "adversarial_simulation", "name": "Adversarial Market Simulation", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future simulation work; no Forex market digital twin is included."},
    {"id": "live_execution", "name": "Live Execution Adapter", "parent": None, "status": "DISABLED", "description": "Intentionally absent. No live order endpoint or broker credentials are supported."},
]


def get_agent_catalogue():
    return [dict(item) for item in AGENTS]
''')

    # 3. Live universe defaults and data access guardrails.
    replace_exact(
        "apps/api/app/services/orchestrator.py",
        'symbols=symbols or ["EURUSD","GBPUSD","USDJPY","AUDUSD","USDCAD","USDCHF","NZDUSD","XAUUSD"]',
        'symbols=symbols or ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]',
    )
    replace_exact(
        "apps/api/app/services/market_data.py",
        '''def get_bars(symbol: str, timeframe: str, limit=1000):
    validate_timeframe(timeframe)
    with db_session() as conn:
        rows=conn.execute("SELECT timestamp,open,high,low,close,volume,source,quality FROM bars WHERE symbol=? AND timeframe=? ORDER BY timestamp DESC LIMIT ?",(symbol.upper(),timeframe,max(2,min(int(limit),20000)))).fetchall()
    return [dict(r) for r in reversed(rows)]

def market_coverage():
    with db_session() as conn:
        rows=conn.execute("SELECT symbol,timeframe,COUNT(*) count,MIN(timestamp) first_timestamp,MAX(timestamp) last_timestamp FROM bars GROUP BY symbol,timeframe ORDER BY symbol,timeframe").fetchall()
    return [dict(r) for r in rows]
''',
        '''def get_bars(symbol: str, timeframe: str, limit=1000):
    # Low-level archive reader intentionally retains access to legacy rows so
    # existing paper positions can still be audited/closed after scope changes.
    validate_timeframe(timeframe)
    with db_session() as conn:
        rows=conn.execute("SELECT timestamp,open,high,low,close,volume,source,quality FROM bars WHERE symbol=? AND timeframe=? ORDER BY timestamp DESC LIMIT ?",(symbol.upper().replace("/", "").strip(),timeframe,max(2,min(int(limit),20000)))).fetchall()
    return [dict(r) for r in reversed(rows)]

def market_coverage():
    with db_session() as conn:
        rows=conn.execute("SELECT symbol,timeframe,COUNT(*) count,MIN(timestamp) first_timestamp,MAX(timestamp) last_timestamp FROM bars GROUP BY symbol,timeframe ORDER BY symbol,timeframe").fetchall()
    # Keep legacy non-Forex rows in SQLite for historical audit, but exclude them
    # from the active Forex universe and all current dashboard coverage views.
    return [dict(row) for row in rows if get_instrument(row["symbol"])]
''',
    )

    replace_exact(
        "apps/api/app/services/data_intelligence.py",
        '''        instrument = instrument_map.get(item["symbol"], {})
        meta = import_map.get((item["symbol"], item["timeframe"]), {})
''',
        '''        instrument = instrument_map.get(item["symbol"], {})
        if not instrument:
            # Legacy rows for deferred asset classes remain stored but are not
            # surfaced as active Forex datasets.
            continue
        meta = import_map.get((item["symbol"], item["timeframe"]), {})
''',
    )
    replace_exact(
        "apps/api/app/services/data_intelligence.py",
        '    return [dict(row) for row in rows]\n',
        '    return [dict(row) for row in rows if get_instrument(row["symbol"])]\n',
        expected=1,
    )
    replace_exact(
        "apps/api/app/services/data_intelligence.py",
        '        total_imports = conn.execute("SELECT COUNT(*) AS n FROM data_imports").fetchone()["n"]',
        '        total_imports = sum(row["import_count"] for row in imports if get_instrument(row["symbol"]))',
    )

    # 4. API naming and safety. The old cross-market URLs stay as hidden aliases.
    replace_exact(
        "apps/api/app/api/routes.py",
        'from ..domain.instruments import get_instruments, TIMEFRAMES',
        'from ..domain.instruments import get_instruments, get_instrument, TIMEFRAMES',
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        '"service": "multi-market-quant-api"',
        '"service": "nexora-forex-api"',
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        """def create_event(request: EventCreate):
    payload = {"title": request.title, "content": request.content, **request.payload}
""",
        """def create_event(request: EventCreate):
    if request.symbol and not get_instrument(request.symbol):
        raise HTTPException(400, f"Event symbol is outside the active Forex universe: {request.symbol}")
    payload = {"title": request.title, "content": request.content, **request.payload}
""",
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        """@router.get('/market/bars')
def bars(symbol: str, timeframe: str = '1h', limit: int = 500):
    try:
""",
        """@router.get('/market/bars')
def bars(symbol: str, timeframe: str = '1h', limit: int = 500):
    if not get_instrument(symbol):
        raise HTTPException(400, f"Unknown Forex research pair: {symbol}")
    try:
""",
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        '''@router.get('/cross-market/currency-strength')
def strength(timeframe: str = '1h'): return {"items": currency_strength(timeframe)}


@router.get('/cross-market/correlations')
def correlations(timeframe: str = '1h'): return {"items": rolling_pair_correlations(timeframe)}
''',
        '''@router.get('/forex/currency-strength')
@router.get('/cross-market/currency-strength', include_in_schema=False)
def strength(timeframe: str = '1h'): return {"items": currency_strength(timeframe)}


@router.get('/forex/pair-correlations')
@router.get('/cross-market/correlations', include_in_schema=False)
def correlations(timeframe: str = '1h'): return {"items": rolling_pair_correlations(timeframe)}
''',
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        "code_version='0.4.0'",
        "code_version='0.5.0'",
    )
    replace_exact(
        "apps/api/app/services/backtester.py",
        "from .market_data import get_bars\nfrom .features import ema, rsi_series",
        "from .market_data import get_bars\nfrom ..domain.instruments import get_instrument\nfrom .features import ema, rsi_series",
    )
    replace_exact(
        "apps/api/app/services/backtester.py",
        """def run_backtest(symbol,timeframe,strategy_id,initial_equity=10000,cost_bps_per_side=2.0,slippage_bps_per_side=1.0,position_fraction=.1):
    bars=get_bars(symbol,timeframe,limit=20000)
""",
        """def run_backtest(symbol,timeframe,strategy_id,initial_equity=10000,cost_bps_per_side=2.0,slippage_bps_per_side=1.0,position_fraction=.1):
    if not get_instrument(symbol):
        raise ValueError(f"Unknown Forex research pair: {symbol}")
    bars=get_bars(symbol,timeframe,limit=20000)
""",
    )
    replace_exact(
        "apps/api/app/services/paper.py",
        "from .market_data import get_bars\nimport json",
        "from .market_data import get_bars\nfrom ..domain.instruments import get_instrument\nimport json",
    )
    replace_exact(
        "apps/api/app/services/paper.py",
        '        if not row: raise ValueError("Candidate not found")\n        if row["status"]!="ELIGIBLE": raise ValueError("Only eligible candidates can be paper-traded")',
        '        if not row: raise ValueError("Candidate not found")\n        if not get_instrument(row["symbol"]): raise ValueError("Only configured Forex pairs can be paper-traded")\n        if row["status"]!="ELIGIBLE": raise ValueError("Only eligible candidates can be paper-traded")',
    )

    replace_exact(
        "apps/api/app/services/historical_paper.py",
        '"""Multi-market historical paper replay using stored OHLC bars only.',
        '"""Forex portfolio historical paper replay using stored OHLC bars only.',
    )
    replace_exact(
        "apps/api/app/services/historical_paper.py",
        'raise ValueError("Select at least one market")',
        'raise ValueError("Select at least one Forex pair")',
    )
    replace_exact(
        "apps/api/app/services/historical_paper.py",
        '"Equal sub-account per selected market; unavailable market allocations remain in cash"',
        '"Equal sub-account per selected Forex pair; unavailable pair allocations remain in cash"',
    )
    replace_exact(
        "apps/api/app/services/historical_paper.py",
        'summary["backtest_id"], summary["created_at"], "MULTI", timeframe,',
        'summary["backtest_id"], summary["created_at"], "FOREX_PORTFOLIO", timeframe,',
    )
    replace_exact(
        "apps/api/app/api/routes.py",
        '''    for path in sorted(folder.glob('*.csv')):
        symbol = path.stem.upper()
        try:
''',
        '''    for path in sorted(folder.glob('*.csv')):
        symbol = path.stem.upper()
        if not get_instrument(symbol):
            continue
        try:
''',
    )
    # 5. Forex-only dashboard and static demo fixtures.
    pair_list = "['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD','XAUUSD']"
    replace_exact(
        "apps/dashboard/src/DataHub.tsx",
        pair_list,
        "['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD']",
        expected=2,
    )
    replace_exact("apps/dashboard/src/DataHub.tsx", "DATA INTELLIGENCE / BUILD 0.3.0", "FOREX DATA INTELLIGENCE / BUILD 0.5.0")
    replace_exact("apps/dashboard/src/App.tsx", "Instrument and dataset coverage", "Forex pair and dataset coverage")
    replace_exact("apps/dashboard/src/App.tsx", "Select the stored markets and date window.", "Select Forex pairs and the date window.")
    replace_exact("apps/dashboard/src/App.tsx", "MARKETS WITH STORED DATA", "FOREX PAIRS WITH STORED DATA")
    replace_exact("apps/dashboard/src/App.tsx", "Select markets to include", "Select currency pairs to include")
    replace_exact("apps/dashboard/src/App.tsx", "Only symbols with archived bars for the selected timeframe appear here.", "Only configured Forex pairs with archived bars for the selected timeframe appear here.")
    replace_exact("apps/dashboard/src/App.tsx", "'Multi-market'", "'Forex portfolio'")
    replace_exact("apps/dashboard/src/App.tsx", "International markets", "Forex data providers")
    replace_exact("apps/dashboard/src/App.tsx", "MT5 terminal bridge for a broker demo feed, plus historical downloads from a separate provider.", "Broker-specific MT5 live feed candidate plus a separate historical tick and quote archive. Neither provider is connected yet.")
    replace_exact("apps/dashboard/src/App.tsx", "Indian markets", "Forex microstructure")
    replace_exact("apps/dashboard/src/App.tsx", "One supported Indian broker API for permitted exchange instruments, with data permissions and rate limits checked before collection.", "Broker-specific bid/ask, spread and available market-book data. OTC spot Forex has no single consolidated global order book.")
    replace_exact("apps/dashboard/src/App.tsx", "MARKET COVERAGE", "FOREX PAIR COVERAGE")
    replace_exact("apps/dashboard/src/App.tsx", "title=\"Market monitor\" subtitle=\"Stored data only. A dataset appearing here does not imply that a live feed is connected.\"", "title=\"Forex market monitor\" subtitle=\"Seven configured major pairs. Archived data is shown separately from any connected live broker feed.\"")
    replace_exact("apps/dashboard/src/App.tsx", "The current release has no MT5, broker or exchange streaming adapter.", "The current release has no connected Forex broker/MT5 streaming adapter.")

    # 6. Demo generator/test expectations. No synthetic Gold fixture is retained.
    write("scripts/generate-demo-data.py", '''from datetime import datetime, timedelta, timezone
from pathlib import Path
import csv
import math
import random

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "demo"
OUT.mkdir(parents=True, exist_ok=True)

SYMBOLS = {
    "EURUSD": 1.08,
    "GBPUSD": 1.27,
    "USDJPY": 150.0,
    "AUDUSD": 0.66,
    "USDCAD": 1.36,
    "USDCHF": 0.89,
    "NZDUSD": 0.61,
}
random.seed(20261230)

for symbol, start_price in SYMBOLS.items():
    path = OUT / f"{symbol}.csv"
    price = start_price
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for index in range(700):
            drift = 0.00003 * math.sin(index / 37) + 0.000015 * math.sin(index / 9)
            if index >= 680:
                drift += 0.0025
            shock = random.gauss(0, 0.00020 if index >= 680 else 0.00075)
            change = drift + shock
            open_price = price
            close_price = price * (1 + change)
            spread_proxy = abs(random.gauss(0.00025, 0.00008))
            high = max(open_price, close_price) * (1 + spread_proxy)
            low = min(open_price, close_price) * (1 - spread_proxy)
            timestamp = datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(hours=index)
            writer.writerow([
                timestamp.isoformat(), f"{open_price:.8f}", f"{high:.8f}",
                f"{low:.8f}", f"{close_price:.8f}", random.randint(10, 800),
            ])
            price = close_price
    print(path)
''')
    replace_exact(
        "tests/test_api.py",
        "    assert len(items)==8 and any(x['symbol']=='XAUUSD' for x in items)",
        "    assert len(items) == 7 and all(x['asset_class'] == 'FOREX' for x in items)\n    assert client.get('/api/market/bars?symbol=XAUUSD&timeframe=1h').status_code == 400",
    )
    replace_exact(
        "tests/test_api.py",
        "    assert len(response.json()['loaded'])==8",
        "    assert len(response.json()['loaded']) == 7\n    assert all(item['symbol'] != 'XAUUSD' for item in response.json()['loaded'])",
    )
    replace_exact(
        "tests/test_api.py",
        "    assert len(client.get('/api/events').json()['items'])==1",
        "    assert len(client.get('/api/events').json()['items']) == 1\n    deferred = {**payload, 'symbol': 'XAUUSD', 'title': 'Deferred asset event'}\n    assert client.post('/api/events', json=deferred).status_code == 400",
    )
    replace_exact("tests/test_api.py", "assert len(client.get('/api/events').json()['items'])>=8", "assert len(client.get('/api/events').json()['items']) >= 7")

    demo_readme = '''Nexora Build 0.5.0 — Forex-only synthetic software fixtures.

The seven CSV files represent EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD,
USDCHF and NZDUSD. They are deterministic synthetic hourly OHLC examples
used only for UI and software smoke tests. They are NOT real Forex prices,
provider history, bid/ask ticks, executable quotes or evidence of strategy
performance. Never use them for model validation, risk calibration or live
trading decisions. Replace research inputs with licensed provider data.
'''
    write("data/demo/README.txt", demo_readme)
    xau_demo = ROOT / "data/demo/XAUUSD.csv"
    if xau_demo.exists():
        ORIGINALS[xau_demo] = xau_demo.read_bytes()
        xau_demo.unlink()

    # 7. Product identity and project metadata.
    write("apps/api/app/main.py", '''from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.database import init_db
from .core.config import CORS_ORIGINS
from .api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Nexora Forex Research API",
    version="0.5.0",
    description="Single-user Forex research and simulated-paper platform. Live data adapters and real execution are not connected.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/")
def root():
    return {
        "name": "Nexora Forex",
        "api": "/docs",
        "mode": "LOCAL_FOREX_RESEARCH_AND_PAPER",
        "live_trading_enabled": False,
    }
''')
    replace_exact("pyproject.toml", 'name = "multi-market-quant"', 'name = "nexora-forex"')
    replace_exact("pyproject.toml", 'description = "Local multi-market research and simulated paper-trading foundation"', 'description = "Single-user Forex research and simulated paper-trading foundation"')

    # 8. Current documentation and provider capability matrix.
    write("README.md", r'''# Nexora — Forex Research and Autonomous Trading Platform

**Current release:** Build 0.5.0 — Forex-only scope alignment.  
**User model:** One private user.  
**Execution safety:** Historical paper is available; live paper waits for a verified feed; live-real execution remains disabled.

## Active market universe

Nexora currently includes these seven major currency pairs only:

- EUR/USD
- GBP/USD
- USD/JPY
- AUD/USD
- USD/CAD
- USD/CHF
- NZD/USD

Gold, Indian exchange instruments, crypto, global equities, indices and other commodities are outside the active scope. Existing legacy database rows are retained for audit/history but are excluded from the active instrument registry, coverage and Data Hub catalogue.

## Forex-specific data principles

Spot Forex is an over-the-counter market. Quotes and available market-book depth are specific to a broker, liquidity source or venue. Nexora must preserve provider and source identity; it must not present one broker's book as a consolidated global order book or add quantities from unrelated feeds.

The normalized data model must distinguish exchange/source event time from local receive time and retain the original provider payload. Bid/ask values and bid/ask quantities are optional fields: missing provider fields remain missing, never fabricated. Live quote capture and historical order-book reconstruction are not implemented by this release.

## Provider direction

`data/providers/forex-provider-matrix.json` records the planned provider roles and their current connection state. The present release does **not** contain working Dukascopy or MT5 adapters.

- **Historical research candidate:** Dukascopy downloadable bid/ask tick and candle history, subject to availability, reuse terms and format validation.
- **Live Forex feed candidate:** a broker's MetaTrader 5 terminal connection. MT5 is a terminal/API, not a consolidated liquidity source; the selected broker determines the quotes and depth exposed.
- **Optional macro/news sources:** FRED for selected macroeconomic time series and GDELT for news discovery. These remain unconnected.
- Twelve Data is not the primary or required source. Its free tier is not treated as production capacity.

Provider selection is a capability decision, not a hard dependency. No API key, broker login or password belongs in source control or chat. Store credentials only in the local `.env` file or a secure secret store.

## Architecture

`Provider adapters → Market Data Gateway → Validation / Normalization → Raw Archive + Feature Store → Forex Intelligence → Strategy Pool → Opportunity Competition → Independent Risk Governor → Paper / approved execution adapter`

The codebase remains a lightweight modular monolith (FastAPI, SQLite, local `.data` archive and React/Vite dashboard). Store historical files as immutable raw inputs and use compressed columnar storage for large future tick archives. Do not load years of tick data into memory on the current 8 GB machine.

## Windows setup

From `D:\Project - S`:

```powershell
python scripts\apply-build-0.5.0.py
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\run-tests.ps1
```

The backend and dashboard launchers remain `scripts\run-backend.ps1` and `scripts\run-dashboard.ps1`. API docs are at `http://127.0.0.1:8000/docs`; dashboard at `http://127.0.0.1:5173`.

## Current implementation status

Implemented: Forex-only instrument registry, historical OHLC CSV import, local archive and quality diagnostics, seven-pair currency strength and return correlations, baseline EMA/RSI research, historical-paper summary replay, agent trace catalogue and safe single-page dashboard.

Not connected: live Forex streaming, historical provider download automation, bid/ask tick archive, broker market-book capture, quote/depth recovery, authoritative Forex session calendar, provider failover, news/macro ingestion and real execution. These are not implied by the provider plan.

Synthetic demo CSV files are software fixtures only. They are not market history and must not be used to evaluate strategy performance. No profitability claim is made by any current strategy or report.

## Preserve local data and credentials

Keep `.data` and `.env` during updates. This release updater does not modify either. Legacy non-Forex rows are not deleted; the active Forex registry simply stops exposing them. Never commit `.env`, API tokens, broker passwords, terminal session files or local account data.
''')

    write("apps/api/README.md", '''# Nexora Forex API

Run from the project root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive API schema: `http://127.0.0.1:8000/docs`. The local SQLite archive is stored under `.data/` by default. The API accepts only the seven configured Forex major pairs in the active instrument registry. Live providers and real order execution are not connected in Build 0.5.0.
''')

    write("docs/ARCHITECTURE.md", '''# Nexora Forex architecture — Build 0.5.0

## Runtime shape

The current runtime is a modular monolith: one FastAPI process, SQLite in WAL mode, local files under `.data/`, and a separately served React dashboard. This keeps the current deployment light and avoids an unnecessary distributed system on the user's 8 GB machine.

## Active instrument universe

Seven Forex major pairs are registered: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD. Other asset classes are deferred. Existing legacy data remains in SQLite but is excluded from current registries, coverage and Data Hub datasets.

## Data path

`Provider adapter → Forex Data Gateway → source validation → timestamp/sequence normalisation → immutable raw archive → quote/tick and OHLC stores → features → Forex intelligence → strategy candidates → cost/eligibility gates → risk governor → paper execution`.

Every quote/trade/depth event must retain provider, broker/venue, instrument mapping, source event timestamp, local receive timestamp, sequence/update identifier when supplied, data type and raw-payload provenance. Bid, ask and book quantities are optional and must not be synthesized.

## OTC market-source identity

Spot Forex has no single consolidated global order book. Quotes, spreads, available liquidity and market-book depth belong to a broker or liquidity source. Never merge unrelated broker quantities into a synthetic global depth value. Cross-provider comparison is a reconciliation operation, not a summation operation.

## Historical and live archive

Raw inputs are immutable. Derived bars and features must retain source lineage and transformation version. A live stream collector must persist watermarks/checkpoints, detect sequence/time gaps, reconnect and backfill when the source supports it. Missing ticks or historical depth that were never captured must remain marked as unavailable.

The current code only supports validated OHLC CSV imports and OHLC-based replay. It does not yet connect the provider adapters or store tick/order-book events.

## Research and execution boundary

The research laboratory records metadata and remains separate from execution. `LIVE_TRADING_ENABLED` stays hard-disabled. A paper result or agent-catalogue entry is not proof of a live integration or profitability.
''')

    write("docs/DATA_FORMAT.md", '''# Forex data and archive contract — Build 0.5.0

## Current OHLC CSV import

Required header: `timestamp,open,high,low,close`; optional `volume`, `symbol`, `timeframe`, `source`. The instrument and timeframe are supplied separately. Offset-free timestamps are interpreted as UTC. Prices must be positive, volume non-negative, high/low consistent, timestamps unique and at least two bars must be present. Imports are validated before storage and raw CSVs are retained under `.data/raw_imports/`.

## Planned quote/tick event contract

Future provider adapters must preserve at least:

- `instrument_id`, `provider_id`, `broker_or_venue_id`, `source_symbol`;
- `event_type` (`QUOTE`, `TRADE`, `BOOK_SNAPSHOT`, `BOOK_DELTA`);
- `source_event_time` and `received_at` in UTC;
- source `sequence` / update ID when supplied;
- `bid`, `ask`, `bid_size`, `ask_size` when supplied;
- `trade_price`, `trade_size`, `trade_side` when supplied;
- `book_level`, `book_action` and source-specific level fields when supplied;
- `raw_payload_reference`, schema version and validation state.

Do not invent missing bid/ask size, trade volume, aggressor side, sequence numbers or market depth. Keep source-specific raw payloads for audit and re-normalisation.

## Forex market-data identity

A pair such as EURUSD is a normalized research instrument, not a globally fungible order book. Provider/broker/venue is part of the data identity. Do not silently blend prices, volumes or book quantities across feeds. If comparing feeds, retain both source observations and write a separate reconciliation result.

## Events and recovery

Event records keep stable de-duplication keys, event type, optional pair, event time, observed time, source, severity and JSON payload. Watermarks/checkpoints must include stream ID, provider, pair, source sequence/time and component version. Gap-fill must use provider history only when the provider exposes it; otherwise record an unrecoverable gap.

## Runtime data

SQLite database: `.data/quant_local.sqlite3`. Keep the entire `.data` folder when updating source code. Historical raw files, tick archives and credentials are not included in source ZIPs.
''')

    write("docs/DATA_INTELLIGENCE_0.3.0.md", '''# Data Intelligence — Build 0.3.0 (current Forex scope note)

The original Data Hub implementation and its diagnostic/resampling contracts are retained. Build 0.5.0 narrows its active instrument inputs to EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF and NZDUSD.

The current `/api/data/catalog` and `/api/data/imports` views include registered Forex pairs only. Legacy non-Forex rows remain in SQLite for audit/history but are not presented as active datasets. CSV OHLC import, quality diagnostics and conservative intraday resampling remain unchanged in purpose.

The weekday-gap estimate is still a simplified UTC approximation. A broker-specific Forex session calendar, DST-aware open/close schedule, provider gap-fill and tick/order-book ingestion are not implemented by Build 0.5.0. Do not interpret the Data Hub as a live collector.
''')

    write("research_lab/README.md", '''# Forex research laboratory boundary

The current code records Forex research hypotheses and model metadata in SQLite. Future components may add controlled feature discovery, evolutionary Forex strategy experiments, RL/meta-RL jobs, adversarial Forex simulation and model checkpoint management here. The research laboratory is isolated: no current module has permission to change the live strategy registry or submit broker orders.
''')

    write("docs/IMPLEMENTATION_STATUS.md", '''# Build 0.5.0 — Forex-only implementation status

## Implemented in this release

- Active instrument registry narrowed to seven Forex major pairs.
- Gold removed from active registry, synthetic fixture generation, Data Hub selectors and automated test expectations.
- Existing non-Forex rows are retained in SQLite and hidden from public market-bar access, active coverage and Data Hub catalogue/import-history views. A low-level archive reader remains available for auditing or closing pre-existing paper positions; new backtests and paper entries reject deferred assets.
- Scan defaults and agent catalogue are Forex-specific.
- Forex currency-strength and pair-correlation endpoints are published under `/api/forex/*`; the former cross-market paths remain hidden compatibility aliases.
- Dashboard language and market-monitor controls describe Forex pairs only.
- Provider capability/selection plan and OTC market-data identity rules are documented.

## Existing capabilities retained

- FastAPI API, SQLite local archive, React/Vite dashboard, CSV OHLC imports and data-quality reports.
- Currency strength proxy and rolling correlations across configured Forex pairs.
- EMA/RSI baseline candidate generation, risk gating, opportunity records and agent traces.
- Historical-paper replay over locally archived OHLC bars.
- Synthetic data generator for seven Forex pairs; synthetic data remains a software fixture only.

## Partial / prototype only

- Historical strategies remain EMA crossover and RSI-threshold baselines, not a complete autonomous strategy ensemble.
- Historical replay uses OHLC bar assumptions, not historical bid/ask ticks, broker-specific depth, queue position, latency or partial fills.
- Current market-quality diagnostics use a simplified calendar approximation; a broker-specific Forex session calendar and holiday/DST handling are not implemented.
- Currency strength and pair correlations are simple statistical summaries, not regime-aware, cost-adjusted predictive models.
- Agent hierarchy is partly executable and partly a catalogue of future work.

## Not connected / not implemented

- Dukascopy historical download automation.
- MT5 terminal or broker live quote adapter.
- Bid/ask tick ingestion, historical tick normalisation and durable quote archive.
- Broker-provided market-book capture and reconstruction.
- Provider health, redundancy, failover and historical gap-fill.
- FRED macro or GDELT news ingestion.
- Broker authentication, live order routing or live position reconciliation.
- Production-grade risk and currency exposure allocation.

A provider listed in the matrix is a planned candidate, not an integration. Live-paper stays unavailable until a feed is connected and validated. Live-real remains disabled.
''')

    write("docs/SAFETY_AND_LIMITS.md", '''# Safety, scope and limitations — Build 0.5.0

1. Active scope is the seven configured Forex major pairs only. Gold, Indian exchange instruments, crypto, global equities, indices and other commodities are deferred.
2. Spot Forex is OTC and fragmented. A broker's quotes or market-book view are source-specific, not a consolidated global order book. Preserve broker/provider identity and never sum unrelated book quantities.
3. This release has no live Forex provider adapter, no live broker order route and no live execution credentials. Historical paper is available; live paper waits for a verified stream; live-real remains disabled.
4. Dukascopy and MT5 are provider candidates only. Verify the exact historical coverage, feed fields, API/terminal requirements, licence and current broker terms before integration. MT5 is a platform interface; the broker supplies the market feed.
5. For an Indian resident, data access and demo research are distinct from permission to execute an overseas Forex product. Before any real order route, independently verify current RBI/FEMA rules, authorised persons/platforms, permitted products and broker eligibility. Do not assume offshore leveraged Forex/CFD trading is permitted.
6. EMA cross and RSI extremes are simple research baselines, not recommendations and not demonstrated profitable systems. Synthetic CSV files are software fixtures only.
7. OHLC backtests do not model bid/ask path, spread variation, queue priority, market impact, latency, partial fills, rejects, financing/swap or all broker fees. Cost assumptions must not be mistaken for actual provider prices.
8. Paper quantity/P&L are abstract simulator units until contract, lot, leverage, conversion and broker margin rules are implemented.
9. Research metadata is isolated. No RL, meta-RL, evolutionary strategy generation, neural model training, GPU worker or automated model promotion is present.
10. News/macro feeds and authoritative Forex calendars are not connected. Events currently require manual entry or are system observations.
11. API authentication is not enabled because the application is intended for loopback local use. Do not expose it publicly or to a LAN without authentication, authorisation, TLS, rate limits and operational controls.
''')

    write("docs/UPDATE_AND_REPLACE.md", '''# Build 0.5.0 update procedure

1. Download the Nexora Build 0.5.0 Forex-only overlay ZIP.
2. Close the running API and dashboard windows.
3. Extract the ZIP directly into `D:\\Project - S`, preserving the existing folder structure.
4. Run `python scripts\\apply-build-0.5.0.py` from the project root.
5. Run `scripts\\run-tests.ps1`; then open `apps\\dashboard` and run `npm run build` if the test script does not already build it.
6. Do not delete `.data`: it stores local bars, events, decisions and paper records. This release deliberately retains old non-Forex database rows but hides them from the active Forex UI and registry.
7. Do not overwrite `.env`, `.venv`, `node_modules` or user runtime files. The updater does not modify `.env` or `.data`.

No backup copies are created. The updater checks expected source snippets before changing them and stops if the local source differs from the expected Build 0.4.0 baseline. Review the error rather than forcing a partial update.
''')

    write("data/providers/README.md", '''# Forex provider adapter plan — Build 0.5.0

The provider capability matrix is `forex-provider-matrix.json`. All entries are candidates or planned sources; none is connected by Build 0.5.0.

## Provider responsibilities

- Historical candidate: Dukascopy downloadable Forex bid/ask tick and candle history, subject to pair/date/interval availability and reuse terms.
- Live candidate: a broker-specific MetaTrader 5 terminal/feed. MT5 is an API/platform connection; the selected broker determines the quote stream and whether any market-book depth is exposed.
- Macro/news candidates: FRED time series and GDELT news discovery. No ingestion worker is connected yet.
- Twelve Data is optional and is not a required or primary dependency.

## Adapter requirements

Every adapter must declare supported pairs, data types, history range/resolution, live transports, book depth, rate limits, authentication model, licence/use restrictions, timezone semantics, sequence/watermark behaviour, reconnect/recovery support and cost. Capability claims must be verified against current provider documentation and an actual account/feed.

Keep raw source events immutable. Normalize without losing provider identity. A missing quantity or depth field stays null. Never merge OTC quotes/order books from different brokers and label the result as a global book. Do not mark a provider `CONNECTED` until a live integration test verifies timestamps, bid/ask, reconnect behaviour and data provenance.
''')

    write("data/providers/forex-provider-matrix.json", '''{
  "release": "0.5.0",
  "active_scope": "FOREX_ONLY",
  "user_model": "SINGLE_PRIVATE_USER",
  "active_instruments": ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"],
  "providers": [
    {
      "provider_id": "dukascopy",
      "role": "HISTORICAL_RESEARCH_CANDIDATE",
      "status": "PLANNED_NOT_CONNECTED",
      "data_types_to_verify": ["bid_ask_ticks", "bid_volume", "ask_volume", "ohlc_candles"],
      "transport": ["historical_download"],
      "requirements": ["verify_pair_and_date_coverage", "verify_resolution", "verify_timestamp_and_timezone", "verify_download_and_reuse_terms"],
      "notes": "Historical source candidate only. Do not imply a consolidated global spot-FX order book."
    },
    {
      "provider_id": "mt5_broker_feed",
      "role": "LIVE_RESEARCH_FEED_CANDIDATE",
      "status": "PLANNED_NOT_CONNECTED",
      "data_types_to_verify": ["bid", "ask", "last", "tick_volume_if_supplied", "broker_market_book_if_supplied", "ohlc_bars"],
      "transport": ["metatrader5_terminal_api"],
      "requirements": ["select_broker", "verify_india_eligibility_and_terms", "verify_symbols_and_suffixes", "verify_market_book_support", "verify_terminal_and_reconnect_behaviour"],
      "notes": "MT5 is a platform interface, not the liquidity provider. Quotes and available depth are broker/source-specific."
    },
    {
      "provider_id": "twelvedata",
      "role": "OPTIONAL_SECONDARY_QUOTES_CANDIDATE",
      "status": "NOT_SELECTED",
      "data_types_to_verify": ["quotes", "ohlc_candles"],
      "requirements": ["verify_plan_capacity", "verify_websocket_capacity", "verify_data_rights"],
      "notes": "Not part of the required production backbone; free-tier quotas are not assumed sufficient."
    },
    {
      "provider_id": "fred",
      "role": "MACROECONOMIC_CONTEXT_CANDIDATE",
      "status": "PLANNED_NOT_CONNECTED",
      "data_types_to_verify": ["economic_time_series", "policy_rates", "macro_indicators"],
      "transport": ["rest_api"],
      "requirements": ["record_series_id", "record_release_and_observation_dates", "check_series_usage_terms"],
      "notes": "Macro context only; not a tick or executable FX price source."
    },
    {
      "provider_id": "gdelt",
      "role": "NEWS_DISCOVERY_CANDIDATE",
      "status": "PLANNED_NOT_CONNECTED",
      "data_types_to_verify": ["news_metadata", "event_discovery"],
      "transport": ["rest_api"],
      "requirements": ["preserve_original_publisher", "deduplicate_articles", "verify_material_events_from_primary_sources"],
      "notes": "Discovery layer; original publisher rights and source verification still apply."
    }
  ],
  "global_market_depth_policy": "Spot_FX_is_fragmented_OTC;_no_single_consolidated_global_order_book",
  "live_real_execution_enabled": false
}
''')

    # 9. Master handoff: supersede old market scope without deleting prior history.
    master = read("Everything about project/Everythign about Project.txt")
    master = re.sub(r"(?m)^PROJECT: .*?$", "PROJECT: NEXORA — FOREX QUANTITATIVE RESEARCH AND AUTONOMOUS TRADING SYSTEM", master, count=1)
    master = re.sub(r"(?m)^Version: .*?$", "Version: 0.5.0", master, count=1)
    master = re.sub(
        r"(?m)^Status: .*?$",
        "Status: Build 0.5.0 narrows the active product to seven Forex major pairs, removes Gold from active registry/UI/demo paths, and documents the Forex provider/data architecture. Live provider adapters and real execution remain unconnected/disabled.",
        master,
        count=1,
    )
    master = master.replace(
        "that continuously monitors Forex major pairs and Gold, researches many\ntrading strategies across multiple time horizons, compares opportunities,\nallocates risk and eventually executes approved trades automatically through\nan eligible and supported execution venue.",
        "that continuously monitors the seven configured Forex major pairs,\nresearches strategies across multiple time horizons, compares opportunities,\ncontrols shared currency exposure and eventually executes approved trades\nonly through an eligible and supported execution venue.",
    )
    master = master.replace(
        "- Multi-market intelligence.\n- Multi-timeframe and multi-horizon research.\n- Multiple specialist strategy agents.\n- Cross-market analysis.\n- Opportunity competition and portfolio allocation.",
        "- Forex-pair and currency-factor intelligence.\n- Multi-timeframe and multi-horizon Forex research.\n- Multiple specialist Forex strategy agents.\n- Pair relationship, correlation and shared-currency exposure analysis.\n- Opportunity competition and portfolio allocation.",
    )
    master = master.replace(
        "The project is not based on the assumption that Forex is always more\nvolatile or more profitable than Gold. This must be measured using comparable\ndata, time intervals, volatility measures and transaction costs.\n",
        "Gold and all other asset classes are deferred from the active product scope.\nThey may be reconsidered in a separate future release, without mixing their\ninstruments or data with the Forex universe.\n",
    )
    master = master.replace(
        "Working project name:\nMulti-Market Quantitative Research and Autonomous Trading System",
        "Working project name:\nNexora — Forex Quantitative Research and Autonomous Trading System",
    )
    master = master.replace("R5. Gold/Forex and common USD-factor relationships.", "R5. Forex common USD-factor, currency-strength and major-pair relationship research.")
    master = master.replace("Forex majors and Gold.", "the seven configured Forex major pairs.")
    master = master.replace("Gold/USD and cross-market explanatory data.", "currency strength and major-pair relationship data.")
    master = re.sub(
        r"(?ms)^2\.1 Market universe\n.*?(?=^2\.2 Operating mode)",
        "2.1 Market universe\n- Active scope: international spot Forex research only.\n- Seven configured major pairs: EUR/USD, GBP/USD, USD/JPY, AUD/USD,\n  USD/CAD, USD/CHF and NZD/USD.\n- Gold, Indian exchange instruments, crypto, global equities, indices and\n  other commodities are deferred and excluded from the active registry.\n- Pair identifiers are research identifiers, not broker symbol guarantees.\n- OTC spot-Forex quotes and available depth are broker/liquidity-source\n  specific; there is no single consolidated global order book.\n\n",
        master,
        count=1,
    )
    master = re.sub(
        r"(?ms)^E\. GOLD INTELLIGENCE\n.*?(?=^G\. MULTI-HORIZON STRATEGY POOLS)",
        "E. FOREX MICROSTRUCTURE AND SESSION INTELLIGENCE\n- Bid/ask quote and spread analysis by source.\n- Broker-specific tick and available market-book analysis.\n- London, New York, Asia and overlap-session context using a validated\n  broker/session calendar with DST handling.\n- No synthetic consolidated global book from unrelated OTC feeds.\n\nF. FOREX PAIR RELATIONSHIPS\n- Currency strength and common-currency exposure.\n- Rolling and regime-dependent pair correlations.\n- USD-factor and relative-value research across the configured pairs.\n- Cross-provider price comparison while retaining source identity.\n\n",
        master,
        count=1,
    )
    master += '''\n\n======================================================================\nBUILD 0.5.0 — FOREX-ONLY SCOPE ALIGNMENT\n======================================================================\n\nDate: 30 December 2026\nSource baseline: GitHub main commit 9b9258950c4646ce83c94a7903dc90ae87b51376.\n\nAuthoritative active scope:\n- Single private user.\n- International Forex only.\n- EUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF, NZD/USD.\n- Gold, India exchange segments, crypto, global equities, indices and all\n  other commodities are deferred until a later explicit scope decision.\n\nBuild 0.5.0 source changes:\n- Instrument registry accepts only the seven Forex pairs.\n- Scan defaults, agent catalogue, demo generation, Data Hub selectors and\n  tests are Forex-only.\n- Legacy non-Forex bars/imports in `.data` are preserved, but hidden from\n  active market coverage and Data Hub catalogue/import-history views.\n- `/api/forex/currency-strength` and `/api/forex/pair-correlations` are the\n  documented Forex endpoints. Former `/api/cross-market/*` paths remain\n  hidden compatibility aliases.\n- Provider capability matrix added at\n  `data/providers/forex-provider-matrix.json`.\n\nProvider plan, not implementation claim:\n- Dukascopy is a candidate for historical bid/ask ticks and candles; actual\n  pair/date/resolution availability and reuse terms must be verified.\n- A selected MetaTrader 5 broker terminal is a candidate live feed. MT5 is\n  an integration interface, not a consolidated liquidity provider.\n- FRED and GDELT are macro/news candidates and are not connected.\n- Twelve Data is optional and is not the required production backbone.\n- No provider adapter is connected by this release.\n\nOTC Forex data rules:\n- Quotes, spread, liquidity and any market-book depth are source-specific.\n- Preserve provider/broker identity, event time, receive time, sequence and\n  raw payload. Never sum unrelated broker depth or label it global depth.\n- Missing quantities and unavailable historical depth remain unavailable.\n- Live and historical data adapters, tick archive, market-book capture,\n  provider failover and gap-fill remain future implementation work.\n\nSafety and execution:\n- Historical-paper mode remains OHLC-based and research-only.\n- Live-paper remains paused until a real feed is connected and validated.\n- Live-real execution remains disabled.\n- Any future execution route must first pass current Indian regulatory,\n  authorised-venue, broker eligibility, product, cost and risk checks.\n\nData preservation:\n- `.data` and `.env` are not modified by the Build 0.5.0 updater.\n- Old non-Forex database records are retained for audit/history.\n- The synthetic demo dataset is a software fixture, never real market data.\n\n'''
    write("Everything about project/Everythign about Project.txt", master)

    # 10. Inventory updates: source/function totals are unchanged by this patch.
    inventory_path = ROOT / "docs/FILE_AND_FUNCTION_INVENTORY.md"
    if inventory_path.exists():
        inventory = inventory_path.read_text(encoding=UTF8)
        inventory = inventory.replace("# File and function inventory â€” build 0.3.0", "# File and function inventory — build 0.5.0")
        inventory = inventory.replace("- Python named function/method definitions: **116** (92 application, 24 tests/fixtures).", "- Python named function/method definitions: **121** (92 application, 24 tests/fixtures, 5 updater/tooling).")
        inventory = inventory.replace("- Total named function/method definitions: **141**. Anonymous inline JSX/event callbacks are not counted as named definitions.", "- Total named function/method definitions: **146**. Anonymous inline JSX/event callbacks are not counted as named definitions.")
        inventory = inventory.replace("**90** (88 project files + this inventory + the master TXT)", "**92** (90 project files + this inventory + the master TXT)")
        inventory = inventory.replace("The 84 project-file entries below", "The 86 project-file entries below")
        inventory = inventory.replace("research instrument", "Forex research pair")
        inventory = inventory.replace("the eight research instruments", "the seven Forex major-pair research instruments")
        inventory = inventory.replace("registry contains eight symbols", "Forex registry contains seven pairs")
        inventory = inventory.replace("all eight research symbols", "all seven Forex research pairs")
        inventory = inventory.replace("for all eight research symbols", "for all seven Forex research pairs")
        inventory = inventory.replace("- `data/demo/XAUUSD.csv` â€” Synthetic hourly OHLC fixture file for the named research symbol; not real market data.\n", "")
        inventory = inventory.replace("- `data/providers/README.md` â€” Defines requirements for future provider adapters; no provider is connected.\n", "- `data/providers/README.md` — Defines Forex-specific provider adapter requirements; no provider is connected.\n- `data/providers/forex-provider-matrix.json` — Machine-readable Forex provider roles, planned data types and connection states.\n")
        inventory = inventory.replace("- `docs/ARCHITECTURE.md` â€” Explains modular-monolith runtime, event flow, memory/recovery and research/execution separation.\n", "- `docs/ARCHITECTURE.md` — Explains the Forex-only modular-monolith runtime, OTC source identity, data flow and research/execution separation.\n- `docs/FOREX_SCOPE_0.5.0.md` — Defines the active Forex universe, provider plan, OTC microstructure rules and release boundaries.\n")
        inventory = inventory.replace("- `scripts/generate-demo-data.py` â€” Generates the deterministic synthetic OHLC fixture set for all eight research symbols.\n", "- `scripts/generate-demo-data.py` — Generates deterministic synthetic hourly OHLC fixtures for the seven Forex research pairs.\n")
        inventory = inventory.replace("- `scripts/apply-build-0.4.0.ps1` —", "- `scripts/apply-build-0.5.0.py` — Applies the Forex-only scope update, preserves `.data`/`.env`, updates documentation and refreshes the master handoff.\n- `scripts/apply-build-0.4.0.ps1` —")
        inventory = inventory.replace("- `apps/api/app/domain/instruments.py` â€” Research instrument registry and allowed timeframe-to-horizon mapping.", "- `apps/api/app/domain/instruments.py` — Seven-pair Forex research registry and allowed timeframe-to-horizon mapping.")
        inventory = inventory.replace("- `apps/api/app/services/agents.py` â€” Permanent agent hierarchy catalogue with honest implementation status.", "- `apps/api/app/services/agents.py` — Forex-focused agent hierarchy catalogue with honest implementation status.")
        inventory = inventory.replace("- `apps/api/app/services/cross_market.py` â€” Computes a basic currency-strength proxy and rolling pairwise return correlations.", "- `apps/api/app/services/cross_market.py` — Legacy module name; computes Forex currency-strength proxy and rolling major-pair return correlations.")
        inventory = inventory.replace("- `apps/api/app/services/market_data.py` â€” Timestamp/CSV validation, immutable raw CSV archive, import batch registry, OHLC persistence and bar queries.", "- `apps/api/app/services/market_data.py` — Timestamp/CSV validation, immutable raw CSV archive, Forex-only bar access/coverage and import provenance.")
        inventory = inventory.replace("- `apps/dashboard/src/App.tsx` â€” Dashboard navigation, overview, market monitor, Data Hub, agent tree, decision flow, candidate board, paper/risk, event and research forms.", "- `apps/dashboard/src/App.tsx` — Forex-only single-page dashboard, major-pair market monitor, historical paper, agent tree, decision, risk, event and research views.")
        inventory = inventory.replace("- `apps/dashboard/src/DataHub.tsx` â€” Renders the archive catalogue, import history, quality report and derived-timeframe controls.", "- `apps/dashboard/src/DataHub.tsx` — Renders the Forex archive catalogue, import history, quality report and derived-timeframe controls.")
        inventory = inventory.replace("â€”", "—")
        inventory += "\n## Build 0.5.0 scope update\n\n- Active instrument universe: seven Forex major pairs only.\n- Removed `data/demo/XAUUSD.csv`; other legacy `.data` records are retained but filtered from active coverage/catalogue.\n- Added `data/providers/forex-provider-matrix.json` and `docs/FOREX_SCOPE_0.5.0.md`.\n- Added `scripts/apply-build-0.5.0.py` as the guarded local overlay updater.\n- Python definition count increases by five for the updater helpers; application and test definitions are unchanged.\n- Full local pytest and Vite build must be run after applying this overlay on the user's machine.\n\n### `scripts/apply-build-0.5.0.py` — 5 named definition(s)\n- `read(rel)` — Reads a required project file using UTF-8.\n- `remember(path)` — Captures original bytes in memory once so failed updates can restore modified files without backup files.\n- `write(rel, content)` — Writes a project file and creates its parent directory.\n- `replace_exact(rel, old, new, expected=1)` — Applies a guarded exact-text replacement only when the expected occurrence count matches.\n- `main()` — Applies the Forex-only release updates and preserves local `.data` and `.env`.\n"
        write("docs/FILE_AND_FUNCTION_INVENTORY.md", inventory)

    print("Nexora Build 0.5.0 Forex-only update applied.")
    print("Updated active registry, scan defaults, agents, API identity, dashboard selectors, demo fixtures, provider matrix, documentation, master TXT and inventory.")
    print("Preserved .data and .env. Legacy non-Forex database rows were not deleted.")
    print("Next: run scripts\\run-tests.ps1 and build the dashboard.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        for path, original in ORIGINALS.items():
            try:
                if original is None:
                    if path.exists():
                        path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(original)
            except OSError as restore_error:
                print(f"Rollback warning for {path}: {restore_error}", file=sys.stderr)
        print(f"BUILD 0.5.0 UPDATE FAILED: {exc}", file=sys.stderr)
        print("Updater changes were restored from in-memory originals where possible; no backup files were created.", file=sys.stderr)
        raise SystemExit(1)
