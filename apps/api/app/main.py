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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Nexora Forex Research API",
    version="1.0.1",
    description=(
        "Single-user Forex research platform with provider-scoped historical quotes, "
        "point-in-time facts/bars, historical news and macro intelligence, and read-only MT5 quote snapshots. "
        "MT5 broker timestamp conversion is explicitly configurable; real execution remains hard-disabled."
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


@app.get("/")
def root():
    return {
        "name": "Nexora Forex",
        "api": "/docs",
        "mode": "LOCAL_FOREX_RESEARCH_AND_PAPER",
        "live_trading_enabled": False,
        "release": "1.0.1",
    }
