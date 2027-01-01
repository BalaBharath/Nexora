import json
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Query, HTTPException
from ..core.database import db_session
from ..core.config import PROJECT_ROOT, DATA_DIR, DUKASCOPY_S3_ENABLED, DUKASCOPY_DATA_TERMS_CONFIRMED, DUKASCOPY_S3_BUCKET, DUKASCOPY_S3_REGION
from ..domain.instruments import get_instruments, get_instrument, TIMEFRAMES
from ..domain.schemas import EventCreate, BacktestRequest, HistoricalPaperRequest, PaperOrderRequest, ResearchExperimentCreate
from ..services.event_store import record_event, list_events, utc_now
from ..services.market_data import import_csv_bytes, get_bars, market_coverage
from ..services.data_intelligence import get_data_catalogue, get_import_history, get_data_quality, resample_bars
from ..services.features import summarize
from ..services.agents import get_agent_catalogue
from ..services.orchestrator import run_scan, list_decisions, list_opportunities
from ..services.agent_runtime import list_agent_runs
from ..services.backtester import run_backtest, list_backtests
from ..services.historical_paper import run_historical_paper, list_historical_paper_runs
from ..services.paper import create_paper_order, close_paper_position, list_paper_state
from ..services.research import create_experiment, list_experiments, list_models
from ..services.recovery import save_checkpoint, set_watermark, recovery_status, replay_events
from ..services.cross_market import currency_strength, rolling_pair_correlations
from ..services.tick_archive import get_tick_coverage

router = APIRouter(prefix="/api")


@router.get('/health')
def health():
    with db_session() as conn:
        conn.execute('SELECT 1')
    return {"status": "OK", "service": "nexora-forex-api", "mode": "LOCAL_RESEARCH_AND_PAPER", "live_trading_enabled": False, "data_directory": str(DATA_DIR), "release": "0.9.0"}


@router.get('/overview')
def overview():
    coverage = market_coverage(); state = recovery_status(); paper = list_paper_state()
    with db_session() as conn:
        counts = {table: conn.execute(f'SELECT COUNT(*) n FROM {table}').fetchone()['n'] for table in ('opportunities', 'decisions', 'backtest_runs', 'research_experiments', 'data_imports')}
    return {"coverage": coverage, "counts": {**counts, **state['counts']}, "open_positions": sum(item['status'] == 'OPEN' for item in paper['positions']), "agents": get_agent_catalogue(), "mode": "PAPER_ONLY"}


@router.get('/instruments')
def instruments(): return {"items": get_instruments(), "timeframes": TIMEFRAMES}


@router.get('/market/coverage')
def coverage(): return {"items": market_coverage()}


@router.get('/market/bars')
def bars(symbol: str, timeframe: str = '1h', limit: int = 500):
    if not get_instrument(symbol):
        raise HTTPException(400, f"Unknown Forex research pair: {symbol}")
    try:
        data = get_bars(symbol, timeframe, limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"symbol": symbol.upper(), "timeframe": timeframe, "bars": data, "features": summarize(data)}


@router.post('/data/import-csv')
async def import_csv(symbol: str, timeframe: str = '1h', file: UploadFile = File(...)):
    if not file.filename.lower().endswith('.csv'):
        raise HTTPException(400, 'Upload a .csv file')
    content = await file.read()
    try:
        return import_csv_bytes(content, symbol, timeframe, source=f'upload:{file.filename}')
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/ticks/provider-status')
def tick_provider_status():
    return {
        "provider_id": "dukascopy_s3",
        "transport": "AWS S3 Requester Pays",
        "bucket": DUKASCOPY_S3_BUCKET,
        "region": DUKASCOPY_S3_REGION,
        "enabled": DUKASCOPY_S3_ENABLED,
        "data_terms_acknowledged": DUKASCOPY_DATA_TERMS_CONFIRMED,
        "credentials": "Resolved by boto3 AWS credential chain at download time; not inspected or exposed by this endpoint.",
        "connected": False,
        "live_feed": False,
        "real_execution": False,
        "note": "This release provides the historical adapter. No live MT5 connection is implemented.",
    }


@router.get('/ticks/coverage')
def tick_coverage():
    return get_tick_coverage()


@router.post('/scan')
def scan(timeframe: str = '1h', estimated_cost_bps: float = 4.0):
    if estimated_cost_bps < 0 or estimated_cost_bps > 1000:
        raise HTTPException(400, 'Invalid cost estimate')
    try:
        return run_scan(timeframe=timeframe, estimated_cost_bps=estimated_cost_bps)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/opportunities')
def opportunities(limit: int = 100): return {"items": list_opportunities(limit)}


@router.get('/decisions')
def decisions(limit: int = 100): return {"items": list_decisions(limit)}


@router.get('/agents')
def agents(): return {"items": get_agent_catalogue()}


@router.get('/agent-runs')
def agent_runs(limit: int = 100): return {"items": list_agent_runs(limit)}


@router.post('/events')
def create_event(request: EventCreate):
    if request.symbol and not get_instrument(request.symbol):
        raise HTTPException(400, f"Event symbol is outside the active Forex universe: {request.symbol}")
    payload = {"title": request.title, "content": request.content, **request.payload}
    return record_event(request.event_type, request.event_time, request.source, payload, request.symbol, request.severity)


@router.get('/events')
def events(limit: int = 100, event_type: str | None = None): return {"items": list_events(limit, event_type)}


@router.post('/backtests/run')
def backtest(request: BacktestRequest):
    try:
        return run_backtest(request.symbol, request.timeframe, request.strategy_id, request.initial_equity, request.cost_bps_per_side, request.slippage_bps_per_side, request.position_fraction)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/backtests')
def backtests(limit: int = 50): return {"items": list_backtests(limit)}


@router.post('/historical-paper/run')
def historical_paper(request: HistoricalPaperRequest):
    try:
        return run_historical_paper(
            request.symbols, request.timeframe, request.start_date, request.end_date,
            request.initial_capital, request.strategy_id, request.cost_bps_per_side,
            request.slippage_bps_per_side, request.position_fraction,
            risk_controls_enabled=request.risk_controls_enabled,
            stop_loss_pct=request.stop_loss_pct,
            take_profit_pct=request.take_profit_pct,
            risk_per_trade_pct=request.risk_per_trade_pct,
            daily_loss_limit_pct=request.daily_loss_limit_pct,
            max_drawdown_limit_pct=request.max_drawdown_limit_pct,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/historical-paper/runs')
def historical_paper_runs(limit: int = 20): return {"items": list_historical_paper_runs(limit)}


@router.post('/paper/orders')
def paper_order(request: PaperOrderRequest):
    try:
        return create_paper_order(request.candidate_id, request.quantity)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post('/paper/positions/{position_id}/close')
def close_position(position_id: str):
    try:
        return close_paper_position(position_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get('/paper/state')
def paper_state(): return list_paper_state()


@router.post('/research/experiments')
def new_experiment(request: ResearchExperimentCreate): return create_experiment(request.name, request.hypothesis, request.notes)


@router.get('/research/experiments')
def experiments(): return {"items": list_experiments()}


@router.get('/research/models')
def models(): return {"items": list_models()}


@router.get('/forex/currency-strength')
@router.get('/cross-market/currency-strength', include_in_schema=False)
def strength(timeframe: str = '1h'): return {"items": currency_strength(timeframe)}


@router.get('/forex/pair-correlations')
@router.get('/cross-market/correlations', include_in_schema=False)
def correlations(timeframe: str = '1h'): return {"items": rolling_pair_correlations(timeframe)}


@router.get('/recovery/status')
def recovery(): return recovery_status()


@router.post('/recovery/checkpoint')
def checkpoint(component: str = 'orchestrator'):
    return save_checkpoint(component, {"database_state": "LOCAL_ARCHIVE_ONLY", "timestamp": utc_now()}, code_version='0.9.0')


@router.post('/recovery/watermark')
def watermark(stream_id: str, last_event_time: str, last_sequence: str | None = None): return set_watermark(stream_id, last_event_time, last_sequence)


@router.get('/recovery/replay')
def replay(limit: int = 500): return replay_events(limit)


@router.get('/system/metrics')
def metrics():
    import os, shutil
    usage = shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else PROJECT_ROOT)
    return {"pid": os.getpid(), "data_directory": str(DATA_DIR), "disk_free_bytes": usage.free, "disk_total_bytes": usage.total, "live_trading_enabled": False, "gpu_required": False}


@router.post('/demo/load')
def load_demo():
    folder = PROJECT_ROOT / 'data' / 'demo'; results = []
    for path in sorted(folder.glob('*.csv')):
        symbol = path.stem.upper()
        if not get_instrument(symbol):
            continue
        try:
            results.append(import_csv_bytes(path.read_bytes(), symbol, '1h', source='bundled_synthetic_demo'))
        except ValueError as exc:
            if 'Duplicate timestamps' in str(exc):
                results.append({"symbol": symbol, "status": "ALREADY_LOADED"})
            else:
                raise HTTPException(400, f'{path.name}: {exc}')
    return {"loaded": results, "warning": "Synthetic demo data only. It is not live or historical market data."}


@router.get('/data/catalog')
def data_catalogue(): return get_data_catalogue()


@router.get('/data/imports')
def data_imports(limit: int = 50): return {"items": get_import_history(limit)}


@router.get('/data/quality')
def data_quality(symbol: str, timeframe: str = '1h'):
    try:
        return get_data_quality(symbol, timeframe)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post('/data/resample')
def resample_data(symbol: str, source_timeframe: str, target_timeframe: str):
    try:
        return resample_bars(symbol, source_timeframe, target_timeframe)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
