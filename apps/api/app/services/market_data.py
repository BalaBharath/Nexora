import csv, io, json, hashlib
from datetime import datetime, timezone
from ..core.database import db_session
from ..core import config
from ..domain.instruments import get_instrument, validate_timeframe
from .event_store import record_event, utc_now

REQUIRED={"timestamp","open","high","low","close"}

def parse_timestamp(value: str) -> str:
    raw=value.strip().replace("Z","+00:00")
    dt=datetime.fromisoformat(raw)
    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()

def import_csv_bytes(content: bytes, symbol: str, timeframe: str, source="csv_upload"):
    symbol=symbol.upper().replace("/", "").strip()
    if not get_instrument(symbol): raise ValueError(f"Unknown research symbol: {symbol}")
    validate_timeframe(timeframe)
    try: text=content.decode("utf-8-sig")
    except UnicodeDecodeError as exc: raise ValueError("CSV must be UTF-8 encoded") from exc
    reader=csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or not REQUIRED.issubset({x.strip().lower() for x in reader.fieldnames}):
        raise ValueError("CSV requires columns timestamp, open, high, low, close; volume is optional")
    # Case-insensitive headers; validate every row before committing.
    records=[]; errors=[]
    for line, raw in enumerate(reader, start=2):
        row={k.strip().lower():v for k,v in raw.items() if k}
        try:
            ts=parse_timestamp(row["timestamp"])
            o,h,l,c=(float(row[k]) for k in ("open","high","low","close"))
            vol=float(row.get("volume") or 0)
            if min(o,h,l,c) <= 0 or vol < 0: raise ValueError("prices must be positive and volume non-negative")
            if h < max(o,c,l) or l > min(o,c,h): raise ValueError("OHLC relationship is invalid")
            records.append((symbol,timeframe,ts,o,h,l,c,vol,source,"VALID"))
        except Exception as exc: errors.append({"line":line,"error":str(exc)})
    if errors: raise ValueError(json.dumps({"invalid_rows":errors[:20],"invalid_count":len(errors)}))
    if len(records)<2: raise ValueError("At least two valid bars are required")
    records.sort(key=lambda x:x[2])
    if len({x[2] for x in records}) != len(records): raise ValueError("Duplicate timestamps in uploaded file")
    digest=hashlib.sha256(content).hexdigest()
    raw_dir=config.DATA_DIR/'raw_imports'; raw_dir.mkdir(parents=True,exist_ok=True)
    raw_path=raw_dir/f'{symbol}_{timeframe}_{digest[:16]}.csv'
    if not raw_path.exists(): raw_path.write_bytes(content)
    with db_session() as conn:
        before=conn.total_changes
        conn.executemany("""INSERT OR IGNORE INTO bars
        (symbol,timeframe,timestamp,open,high,low,close,volume,source,quality)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",records)
        inserted=conn.total_changes-before
        import_id=hashlib.sha256(f'{symbol}|{timeframe}|{digest}|{source}'.encode()).hexdigest()
        conn.execute("""INSERT OR IGNORE INTO data_imports
        (import_id,uploaded_at,symbol,timeframe,source,sha256,raw_archive_path,rows_received,rows_inserted,first_timestamp,last_timestamp,validation_state)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(import_id,utc_now(),symbol,timeframe,source,digest,str(raw_path.relative_to(config.DATA_DIR)),len(records),inserted,records[0][2],records[-1][2],'VALIDATED'))
    record_event("OBSERVATION",utc_now(),source,{"action":"MARKET_DATA_IMPORTED","symbol":symbol,"timeframe":timeframe,"rows_received":len(records),"rows_inserted":inserted,"sha256":digest,"raw_archive_path":str(raw_path.relative_to(config.DATA_DIR))},symbol)
    return {"import_id":import_id,"symbol":symbol,"timeframe":timeframe,"rows_received":len(records),"rows_inserted":inserted,"duplicates_ignored":len(records)-inserted,"first_timestamp":records[0][2],"last_timestamp":records[-1][2],"sha256":digest,"raw_archive_path":str(raw_path.relative_to(config.DATA_DIR))}

def get_bars(symbol: str, timeframe: str, limit=1000):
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
