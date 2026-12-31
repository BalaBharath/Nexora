from pathlib import Path
import math
import os

PROJECT_ROOT = Path(__file__).resolve().parents[4]
try:
    from dotenv import load_dotenv
    # Shell/process environment always wins over the local .env file.
    load_dotenv(PROJECT_ROOT / ".env", override=False)
except ImportError:
    pass

DATA_DIR = Path(os.getenv("APP_DATA_DIR", str(PROJECT_ROOT / ".data")))
if not DATA_DIR.is_absolute():
    DATA_DIR = PROJECT_ROOT / DATA_DIR
DB_PATH = DATA_DIR / "quant_local.sqlite3"
CORS_ORIGINS = [x.strip() for x in os.getenv(
    "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
).split(",") if x.strip()]
APP_ENV = os.getenv("APP_ENV", "local")
LIVE_TRADING_ENABLED = False  # Deliberately hard-disabled in this release.
PAPER_TRADING_ENABLED = os.getenv("PAPER_TRADING_ENABLED", "true").lower() == "true"
DUKASCOPY_S3_ENABLED = os.getenv("NEXORA_DUKASCOPY_S3_ENABLED", "false").lower() == "true"
DUKASCOPY_DATA_TERMS_CONFIRMED = os.getenv("NEXORA_DUKASCOPY_DATA_TERMS_CONFIRMED", "false").lower() == "true"
DUKASCOPY_S3_BUCKET = os.getenv("DUKASCOPY_S3_BUCKET", "cfg-public-proper-wallaby")
DUKASCOPY_S3_REGION = os.getenv("DUKASCOPY_S3_REGION", "eu-west-1")

# NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE
MT5_LIVE_DATA_ENABLED = os.getenv("NEXORA_MT5_LIVE_DATA_ENABLED", "false").lower() == "true"
MT5_DATA_TERMS_CONFIRMED = os.getenv("NEXORA_MT5_DATA_TERMS_CONFIRMED", "false").lower() == "true"
MT5_TERMINAL_PATH = os.getenv("NEXORA_MT5_TERMINAL_PATH", "").strip()
MT5_MAX_QUOTE_AGE_SECONDS = max(1, int(os.getenv("NEXORA_MT5_MAX_QUOTE_AGE_SECONDS", "60")))
try:
    MT5_SERVER_UTC_OFFSET_HOURS = float(os.getenv("NEXORA_MT5_SERVER_UTC_OFFSET_HOURS", "0"))
except (TypeError, ValueError, OverflowError) as exc:
    raise ValueError("NEXORA_MT5_SERVER_UTC_OFFSET_HOURS must be between -14 and +14") from exc
if not math.isfinite(MT5_SERVER_UTC_OFFSET_HOURS) or not -14.0 <= MT5_SERVER_UTC_OFFSET_HOURS <= 14.0:
    raise ValueError("NEXORA_MT5_SERVER_UTC_OFFSET_HOURS must be between -14 and +14")
MT5_SYMBOL_MAP = {
    "EURUSD": os.getenv("NEXORA_MT5_SYMBOL_EURUSD", "EURUSD").strip() or "EURUSD",
    "GBPUSD": os.getenv("NEXORA_MT5_SYMBOL_GBPUSD", "GBPUSD").strip() or "GBPUSD",
    "USDJPY": os.getenv("NEXORA_MT5_SYMBOL_USDJPY", "USDJPY").strip() or "USDJPY",
    "AUDUSD": os.getenv("NEXORA_MT5_SYMBOL_AUDUSD", "AUDUSD").strip() or "AUDUSD",
    "USDCAD": os.getenv("NEXORA_MT5_SYMBOL_USDCAD", "USDCAD").strip() or "USDCAD",
    "USDCHF": os.getenv("NEXORA_MT5_SYMBOL_USDCHF", "USDCHF").strip() or "USDCHF",
    "NZDUSD": os.getenv("NEXORA_MT5_SYMBOL_NZDUSD", "NZDUSD").strip() or "NZDUSD",
}

# NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK
try:
    MT5_TICK_POLL_INTERVAL_SECONDS = float(os.getenv("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS", "1.0"))
except (TypeError, ValueError, OverflowError) as exc:
    raise ValueError("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS must be between 0.25 and 10") from exc
if not math.isfinite(MT5_TICK_POLL_INTERVAL_SECONDS) or not 0.25 <= MT5_TICK_POLL_INTERVAL_SECONDS <= 10:
    raise ValueError("NEXORA_MT5_TICK_POLL_INTERVAL_SECONDS must be between 0.25 and 10")
try:
    MT5_TICK_BATCH_SIZE = int(os.getenv("NEXORA_MT5_TICK_BATCH_SIZE", "1000"))
    MT5_TICK_OVERLAP_MS = int(os.getenv("NEXORA_MT5_TICK_OVERLAP_MS", "1000"))
    MT5_TICK_BOOTSTRAP_SECONDS = int(os.getenv("NEXORA_MT5_TICK_BOOTSTRAP_SECONDS", "5"))
except (TypeError, ValueError, OverflowError) as exc:
    raise ValueError("MT5 tick recorder integer settings are invalid") from exc
if not 1 <= MT5_TICK_BATCH_SIZE <= 5000:
    raise ValueError("NEXORA_MT5_TICK_BATCH_SIZE must be between 1 and 5000")
if not 0 <= MT5_TICK_OVERLAP_MS <= 10000:
    raise ValueError("NEXORA_MT5_TICK_OVERLAP_MS must be between 0 and 10000")
if not 1 <= MT5_TICK_BOOTSTRAP_SECONDS <= 60:
    raise ValueError("NEXORA_MT5_TICK_BOOTSTRAP_SECONDS must be between 1 and 60")
