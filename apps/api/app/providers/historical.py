"""Provider-neutral protocol for daily historical tick objects."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Protocol


class HistoricalTickProvider(Protocol):
    provider_id: str

    def object_key(self, symbol: str, day: date) -> str: ...

    def download_daily_file(
        self, symbol: str, day: date, destination: Path, force_download: bool = False
    ) -> dict[str, Any] | None: ...
