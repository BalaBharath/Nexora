from pathlib import Path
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
