from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.database import init_db
from .core.config import CORS_ORIGINS
from .api.routes import router
from .api.tick_research import router as tick_research_router
from .api.point_in_time import router as point_in_time_router
from .api.news_macro import router as news_macro_router
from .api.live_market import router as live_market_router
from .api.live_research import router as live_research_router
from .api.data_operations import router as data_operations_router
from .api.research_validation import router as research_validation_router
from .api.portfolio_risk import router as portfolio_risk_router
from .api.paper_protection import router as paper_protection_router
from .api.paper_circuit_breakers import router as paper_circuit_breakers_router
from .api.paper_currency_exposure import router as paper_currency_exposure_router
from .api.paper_protection_monitor import router as paper_protection_monitor_router
from .api.paper_risk_reliability import router as paper_risk_reliability_router
from .api.contract_margin import router as contract_margin_router
from .api.opportunity_journal import router as opportunity_journal_router
from .api.automation_platform import router as automation_platform_router
from .api.research_protocol import router as research_protocol_router
from .api.algorithm_engine import router as algorithm_engine_router
from .api.paper_engine import router as paper_engine_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Initialize additive paper-risk ledgers before request transactions.
    from .services.paper_circuit_breakers import ensure_circuit_schema
    ensure_circuit_schema()
    from .services.automation_store import ensure_automation_schema
    ensure_automation_schema()
    try:
        yield
    finally:
        # Stop polling and release the Python bridge cleanly on API shutdown.
        from .services.paper_automation import paper_automation_worker
        paper_automation_worker.stop(disable=False, acknowledge_pause=False)
        from .services.paper_protection_monitor import paper_protection_monitor
        paper_protection_monitor.stop()
        from .services.live_market_data import live_market_service
        live_market_service.disconnect()


app = FastAPI(
    title="Nexora Forex Research API",
    version="5.21.0",
    description=(
        "Single-user Forex research platform with provider-scoped historical quotes, "
        "point-in-time facts/bars, historical news and macro intelligence, and read-only MT5 quote snapshots. "
        "MT5 broker timestamp conversion is explicitly configurable; the local MT5 tick recorder, quote-derived bars and read-only research intelligence are available; real execution remains hard-disabled."
    ),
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
app.include_router(tick_research_router)
app.include_router(point_in_time_router)
app.include_router(news_macro_router)
app.include_router(live_market_router)
app.include_router(live_research_router)
app.include_router(data_operations_router)
app.include_router(research_validation_router)
app.include_router(portfolio_risk_router)
app.include_router(paper_protection_router)
app.include_router(paper_circuit_breakers_router)
app.include_router(paper_currency_exposure_router)
app.include_router(paper_protection_monitor_router)
app.include_router(paper_risk_reliability_router)
app.include_router(contract_margin_router)
app.include_router(opportunity_journal_router)
app.include_router(automation_platform_router)
app.include_router(research_protocol_router)
app.include_router(algorithm_engine_router)
app.include_router(paper_engine_router)


@app.get("/")
def root():
    return {
        "name": "Nexora Forex",
        "api": "/docs",
        "mode": "LOCAL_FOREX_RESEARCH_AND_PAPER",
        "live_trading_enabled": False,
        "release": "5.21.0",
    }
