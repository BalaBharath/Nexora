from pydantic import BaseModel, Field, field_validator
from typing import Literal
from datetime import datetime, timezone


class EventCreate(BaseModel):
    event_type: Literal["NEWS", "MACRO", "MARKET_EVENT", "OBSERVATION", "SYSTEM"] = "NEWS"
    symbol: str | None = None
    event_time: str
    source: str = "manual"
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = "INFO"
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(default="", max_length=5000)
    payload: dict = Field(default_factory=dict)

    @field_validator("event_time")
    @classmethod
    def normalise_event_time(cls, value):
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()


class BacktestRequest(BaseModel):
    symbol: str
    timeframe: str = "1h"
    strategy_id: Literal["ema_trend", "rsi_reversion"] = "ema_trend"
    initial_equity: float = Field(default=10000, gt=0)
    cost_bps_per_side: float = Field(default=2.0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=1.0, ge=0, le=1000)
    position_fraction: float = Field(default=0.1, gt=0, le=1)

    @field_validator("symbol")
    @classmethod
    def normalise_symbol(cls, value):
        return value.upper().replace("/", "").strip()


class HistoricalPaperRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=20)
    timeframe: str = "1h"
    start_date: str
    end_date: str
    initial_capital: float = Field(default=100000, gt=0, le=1_000_000_000_000)
    strategy_id: Literal["ema_trend", "rsi_reversion"] = "ema_trend"
    cost_bps_per_side: float = Field(default=2.0, ge=0, le=1000)
    slippage_bps_per_side: float = Field(default=1.0, ge=0, le=1000)
    position_fraction: float = Field(default=0.1, gt=0, le=0.5)
    risk_controls_enabled: bool = False
    stop_loss_pct: float = Field(default=1.0, ge=0.01, le=20.0)
    take_profit_pct: float | None = Field(default=2.0, ge=0.01, le=100.0)
    risk_per_trade_pct: float = Field(default=0.5, ge=0.01, le=2.0)
    daily_loss_limit_pct: float | None = Field(default=3.0, ge=0.01, le=50.0)
    max_drawdown_limit_pct: float | None = Field(default=10.0, ge=0.01, le=90.0)

    @field_validator("symbols")
    @classmethod
    def normalise_symbols(cls, values):
        cleaned = [str(value).upper().replace("/", "").strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("Symbols cannot be empty")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Duplicate symbols are not allowed")
        return cleaned


class PaperOrderRequest(BaseModel):
    candidate_id: str
    quantity: float = Field(gt=0, le=1000000)


class ResearchExperimentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    hypothesis: str = Field(min_length=5, max_length=2000)
    notes: str = Field(default="", max_length=3000)
