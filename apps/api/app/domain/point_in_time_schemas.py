from pydantic import BaseModel, Field
from typing import Literal

AvailabilityPolicy = Literal[
    "PUBLIC_INFORMATION_REPLAY",
    "NEXORA_OBSERVED_REPLAY",
    "SOURCE_TIMESTAMP_RECONSTRUCTION",
]


class PointInTimeFactCreate(BaseModel):
    fact_key: str = Field(min_length=1, max_length=300)
    fact_type: Literal["NEWS", "MACRO", "MARKET_EVENT", "ECONOMIC_RELEASE", "OTHER"] = "NEWS"
    scope: str | None = Field(default=None, max_length=80)
    event_time: str
    published_at: str | None = None
    public_available_at: str | None = None
    source_available_at: str | None = None
    source_id: str = Field(min_length=1, max_length=100)
    source_name: str = Field(min_length=1, max_length=150)
    source_revision: str | None = Field(default=None, max_length=100)
    revision: int = Field(default=1, ge=1, le=100000)
    payload: dict = Field(default_factory=dict)


class ReplayRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=7)
    timeframe: Literal["1m", "5m", "15m", "1h", "4h", "1d"] = "1h"
    start_at: str
    end_at: str
    availability_policy: AvailabilityPolicy = "SOURCE_TIMESTAMP_RECONSTRUCTION"
    source_name: str | None = Field(default=None, max_length=150)
    estimated_cost_bps: float = Field(default=4.0, ge=0, le=1000)
    max_steps: int = Field(default=1000, ge=1, le=1000)
