"""Streaming BI5 decoder and durable Parquet tick archive.

Raw provider files are retained unchanged. Normalized Parquet is derived data,
written in bounded batches. NORMALIZER_VERSION is part of every row so older
archives can be detected and safely rebuilt after normalization fixes.
"""
from __future__ import annotations

import hashlib
import lzma
import math
import os
import struct
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Iterator

from ..core import config
from ..core.database import db_session
from ..domain.instruments import get_instrument

RECORD = struct.Struct(">IIIff")
RECORD_BYTES = RECORD.size
NORMALIZER_VERSION = "nexora.tick.v2"
MILLISECONDS_PER_DAY = 86_400_000
DEFAULT_BATCH_ROWS = 50_000


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parquet_normalizer_version(path: Path) -> str | None:
    """Read the first normalizer marker without loading the full Parquet file."""
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Parquet archive inspection requires pyarrow.") from exc
    parquet = pq.ParquetFile(Path(path))
    if parquet.metadata.num_rows == 0:
        return None
    batch = next(parquet.iter_batches(batch_size=1, columns=["normalizer_version"]), None)
    if batch is None or batch.num_rows == 0:
        return None
    return batch.column(0)[0].as_py()


def point_value_for_symbol(symbol: str) -> int:
    instrument = get_instrument(symbol)
    if not instrument:
        raise ValueError(f"Unknown active Forex pair: {symbol}")
    return 1_000 if instrument["quote"] == "JPY" else 100_000


def raw_tick_path(symbol: str, session_date: date) -> Path:
    return (
        config.DATA_DIR / "raw_ticks" / "dukascopy_s3" / symbol
        / f"{session_date.year:04d}" / f"{session_date.month:02d}"
        / f"{session_date.day:02d}_ticks.bi5"
    )


def parquet_tick_path(symbol: str, session_date: date) -> Path:
    return (
        config.DATA_DIR / "ticks" / "provider=dukascopy_s3" / f"symbol={symbol}"
        / f"year={session_date.year:04d}" / f"month={session_date.month:02d}"
        / f"day={session_date.day:02d}" / "part-00000.parquet"
    )


def iter_bi5_daily_ticks(
    raw_path: Path,
    symbol: str,
    session_date: date,
    read_bytes: int = 1024 * 1024,
    provider_id: str = "dukascopy_s3",
) -> Iterator[dict]:
    """Yield normalized BI5 records in bounded memory.

    Out-of-order records are preserved and flagged. The ordering watermark is
    monotonic: a late record never moves it backwards. Exact consecutive source
    duplicates are also preserved and flagged for audit instead of being hidden.
    """
    scale = point_value_for_symbol(symbol)
    day_start_ms = int(datetime.combine(session_date, time.min, tzinfo=timezone.utc).timestamp() * 1000)
    buffer = b""
    record_index = 0
    previous_max_offset = -1
    previous_record = None

    with lzma.open(Path(raw_path), mode="rb") as source:
        while True:
            chunk = source.read(max(RECORD_BYTES, read_bytes))
            if not chunk:
                break
            buffer += chunk
            complete_bytes = (len(buffer) // RECORD_BYTES) * RECORD_BYTES
            if complete_bytes == 0:
                continue
            complete = memoryview(buffer)[:complete_bytes]
            for offset_ms, ask_raw, bid_raw, ask_volume, bid_volume in struct.iter_unpack(">IIIff", complete):
                source_record = (offset_ms, ask_raw, bid_raw, ask_volume, bid_volume)
                bid = bid_raw / scale
                ask = ask_raw / scale
                if offset_ms >= MILLISECONDS_PER_DAY:
                    state = "INVALID_TIMESTAMP"
                elif offset_ms < previous_max_offset:
                    state = "OUT_OF_ORDER"
                elif source_record == previous_record:
                    state = "DUPLICATE_RECORD"
                elif not (math.isfinite(bid) and math.isfinite(ask)) or bid <= 0 or ask <= 0:
                    state = "INVALID_PRICE"
                elif ask < bid:
                    state = "INVALID_CROSSED_QUOTE"
                elif not (math.isfinite(ask_volume) and math.isfinite(bid_volume)) or ask_volume < 0 or bid_volume < 0:
                    state = "INVALID_VOLUME"
                else:
                    state = "VALID"

                yield {
                    "provider_id": provider_id,
                    "symbol": symbol,
                    "normalizer_version": NORMALIZER_VERSION,
                    "price_divisor": scale,
                    "session_date": session_date.isoformat(),
                    "event_ts_ms": day_start_ms + int(offset_ms),
                    "bid": float(bid),
                    "ask": float(ask),
                    "ask_volume_millions": float(ask_volume),
                    "bid_volume_millions": float(bid_volume),
                    "record_index": record_index,
                    "validation_status": state,
                }
                # Out-of-day timestamps are invalid and must not poison the
                # monotonic watermark for otherwise valid records that follow.
                if offset_ms < MILLISECONDS_PER_DAY and offset_ms >= previous_max_offset:
                    previous_max_offset = int(offset_ms)
                previous_record = source_record
                record_index += 1
            buffer = buffer[complete_bytes:]

    if buffer:
        raise ValueError(
            f"Malformed BI5 payload: {len(buffer)} trailing byte(s); records must be exactly {RECORD_BYTES} bytes"
        )


def write_bi5_parquet(
    raw_path: Path,
    parquet_path: Path,
    symbol: str,
    session_date: date,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    provider_id: str = "dukascopy_s3",
) -> dict:
    """Decode raw BI5 into compressed Parquet with bounded row batches."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Parquet tick storage requires pyarrow. Run: python -m pip install -r requirements.txt") from exc

    if batch_rows < 1 or batch_rows > 250_000:
        raise ValueError("batch_rows must be between 1 and 250000")

    parquet_path = Path(parquet_path)
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = parquet_path.with_suffix(parquet_path.suffix + ".part")
    temporary_path.unlink(missing_ok=True)

    schema = pa.schema([
        ("provider_id", pa.string()), ("symbol", pa.string()),
        ("normalizer_version", pa.string()), ("price_divisor", pa.int32()),
        ("session_date", pa.string()), ("event_ts_ms", pa.int64()),
        ("bid", pa.float64()), ("ask", pa.float64()),
        ("ask_volume_millions", pa.float32()), ("bid_volume_millions", pa.float32()),
        ("record_index", pa.int64()), ("validation_status", pa.string()),
    ])
    columns = {name: [] for name in schema.names}
    counts = {"tick_count": 0, "valid_tick_count": 0, "invalid_tick_count": 0}
    first_ts = None
    last_ts = None
    writer = None

    try:
        for tick in iter_bi5_daily_ticks(raw_path, symbol, session_date, provider_id=provider_id):
            for name in schema.names:
                columns[name].append(tick[name])
            counts["tick_count"] += 1
            if tick["validation_status"] == "VALID":
                counts["valid_tick_count"] += 1
            else:
                counts["invalid_tick_count"] += 1
            ts = tick["event_ts_ms"]
            first_ts = ts if first_ts is None else min(first_ts, ts)
            last_ts = ts if last_ts is None else max(last_ts, ts)

            if counts["tick_count"] % batch_rows == 0:
                table = pa.Table.from_pydict(columns, schema=schema)
                if writer is None:
                    writer = pq.ParquetWriter(
                        temporary_path, schema, compression="zstd",
                        use_dictionary=["provider_id", "symbol", "session_date", "validation_status", "normalizer_version"],
                    )
                writer.write_table(table, row_group_size=batch_rows)
                columns = {name: [] for name in schema.names}

        if any(columns[name] for name in schema.names):
            table = pa.Table.from_pydict(columns, schema=schema)
            if writer is None:
                writer = pq.ParquetWriter(
                    temporary_path, schema, compression="zstd",
                    use_dictionary=["provider_id", "symbol", "session_date", "validation_status", "normalizer_version"],
                )
            writer.write_table(table, row_group_size=batch_rows)
        if writer is not None:
            writer.close()
            writer = None

        if counts["tick_count"] == 0:
            temporary_path.unlink(missing_ok=True)
            parquet_path.unlink(missing_ok=True)
            return {**counts, "first_event_ts_ms": None, "last_event_ts_ms": None, "parquet_path": None, "parquet_sha256": None}

        os.replace(temporary_path, parquet_path)
        return {
            **counts,
            "first_event_ts_ms": first_ts,
            "last_event_ts_ms": last_ts,
            "parquet_path": str(parquet_path),
            "parquet_sha256": sha256_file(parquet_path),
        }
    except Exception:
        if writer is not None:
            writer.close()
        temporary_path.unlink(missing_ok=True)
        raise


def upsert_tick_day(record: dict) -> None:
    fields = [
        "provider_id", "symbol", "session_date", "status", "s3_key", "raw_path",
        "parquet_path", "raw_sha256", "parquet_sha256", "raw_size_bytes",
        "tick_count", "valid_tick_count", "invalid_tick_count", "first_event_ts_ms",
        "last_event_ts_ms", "etag", "error", "attempted_at", "completed_at", "updated_at",
    ]
    non_nullable_counters = {
        "raw_size_bytes", "tick_count", "valid_tick_count", "invalid_tick_count",
    }
    values = [
        0 if name in non_nullable_counters and record.get(name) is None else record.get(name)
        for name in fields
    ]
    updates = ",".join(f"{name}=excluded.{name}" for name in fields if name not in {"provider_id", "symbol", "session_date"})
    placeholders = ",".join("?" for _ in fields)
    with db_session() as conn:
        conn.execute(
            f"INSERT INTO historical_tick_days ({','.join(fields)}) VALUES ({placeholders}) "
            f"ON CONFLICT(provider_id,symbol,session_date) DO UPDATE SET {updates}",
            values,
        )


def get_tick_day(provider_id: str, symbol: str, session_date: date) -> dict | None:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM historical_tick_days WHERE provider_id=? AND symbol=? AND session_date=?",
            (provider_id, symbol, session_date.isoformat()),
        ).fetchone()
    return dict(row) if row else None


def get_tick_coverage() -> dict:
    from ..domain.instruments import get_instruments

    with db_session() as conn:
        rows = conn.execute(
            """SELECT symbol,
                      SUM(CASE WHEN status='COMPLETE' THEN 1 ELSE 0 END) AS days_with_ticks,
                      SUM(CASE WHEN status='NO_DATA' THEN 1 ELSE 0 END) AS no_data_days,
                      SUM(CASE WHEN status='NO_TICKS' THEN 1 ELSE 0 END) AS no_ticks_days,
                      SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed_days,
                      SUM(CASE WHEN status='COMPLETE' THEN tick_count ELSE 0 END) AS tick_count,
                      SUM(CASE WHEN status='COMPLETE' THEN valid_tick_count ELSE 0 END) AS valid_tick_count,
                      SUM(CASE WHEN status='COMPLETE' THEN invalid_tick_count ELSE 0 END) AS invalid_tick_count,
                      MIN(CASE WHEN status='COMPLETE' THEN session_date END) AS first_date,
                      MAX(CASE WHEN status='COMPLETE' THEN session_date END) AS last_date
               FROM historical_tick_days WHERE provider_id='dukascopy_s3' GROUP BY symbol"""
        ).fetchall()
    by_symbol = {row["symbol"]: dict(row) for row in rows}
    items = []
    for instrument in get_instruments():
        row = by_symbol.get(instrument["symbol"], {})
        items.append({
            "symbol": instrument["symbol"],
            "days_with_ticks": int(row.get("days_with_ticks") or 0),
            "no_data_days": int(row.get("no_data_days") or 0),
            "no_ticks_days": int(row.get("no_ticks_days") or 0),
            "failed_days": int(row.get("failed_days") or 0),
            "tick_count": int(row.get("tick_count") or 0),
            "valid_tick_count": int(row.get("valid_tick_count") or 0),
            "invalid_tick_count": int(row.get("invalid_tick_count") or 0),
            "first_date": row.get("first_date"),
            "last_date": row.get("last_date"),
        })
    summary = {
        "symbols_with_ticks": sum(1 for item in items if item["days_with_ticks"]),
        "days_with_ticks": sum(item["days_with_ticks"] for item in items),
        "tick_count": sum(item["tick_count"] for item in items),
        "valid_tick_count": sum(item["valid_tick_count"] for item in items),
        "invalid_tick_count": sum(item["invalid_tick_count"] for item in items),
        "no_data_days": sum(item["no_data_days"] for item in items),
        "no_ticks_days": sum(item["no_ticks_days"] for item in items),
        "failed_days": sum(item["failed_days"] for item in items),
    }
    return {"provider_id": "dukascopy_s3", "items": items, "summary": summary}
