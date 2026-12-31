from pydantic import BaseModel, Field, field_validator


class GdeltNewsSyncRequest(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    start_at: str | None = None
    end_at: str | None = None
    max_records: int = Field(default=100, ge=1, le=250)


class FredSeriesSyncRequest(BaseModel):
    series_id: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    observation_start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    observation_end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("observation_end")
    @classmethod
    def validate_date_order(cls, value: str, info):
        start = info.data.get("observation_start")
        if start and value < start:
            raise ValueError("observation_end must be on or after observation_start")
        return value
