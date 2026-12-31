from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.database import init_db
from .core.config import CORS_ORIGINS
from .api.routes import router
from .api.tick_research import router as tick_research_router
from .api.point_in_time import router as point_in_time_router
from .api.news_macro import router as news_macro_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Nexora Forex Research API",
    version="0.9.0",
    description=(
        "Single-user Forex research platform with provider-scoped historical quotes, "
        "point-in-time facts/bars, historical news and macro intelligence, chronological multi-agent replay and paper-only research. "
        "Live broker feeds and real execution remain disabled."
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


@app.get("/")
def root():
    return {
        "name": "Nexora Forex",
        "api": "/docs",
        "mode": "LOCAL_FOREX_RESEARCH_AND_PAPER",
        "live_trading_enabled": False,
        "release": "0.9.0",
    }
