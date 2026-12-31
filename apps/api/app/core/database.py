import sqlite3
from contextlib import contextmanager
from .config import DATA_DIR, DB_PATH

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS instruments (symbol TEXT PRIMARY KEY, name TEXT NOT NULL, asset_class TEXT NOT NULL, base_currency TEXT, quote_currency TEXT, research_only INTEGER NOT NULL DEFAULT 1, enabled INTEGER NOT NULL DEFAULT 1, metadata_json TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS bars (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, timestamp TEXT NOT NULL, open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'unknown', quality TEXT NOT NULL DEFAULT 'VALID', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(symbol,timeframe,timestamp));
CREATE INDEX IF NOT EXISTS idx_bars_symbol_tf_time ON bars(symbol,timeframe,timestamp);
CREATE TABLE IF NOT EXISTS data_imports (import_id TEXT PRIMARY KEY, uploaded_at TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, source TEXT NOT NULL, sha256 TEXT NOT NULL, raw_archive_path TEXT NOT NULL, rows_received INTEGER NOT NULL, rows_inserted INTEGER NOT NULL, first_timestamp TEXT NOT NULL, last_timestamp TEXT NOT NULL, validation_state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT UNIQUE NOT NULL, event_type TEXT NOT NULL, symbol TEXT, event_time TEXT NOT NULL, observed_at TEXT NOT NULL, source TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'INFO', payload_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_events_time ON events(event_time);
CREATE TABLE IF NOT EXISTS agent_runs (run_id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, parent_run_id TEXT, status TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, duration_ms REAL, input_json TEXT NOT NULL DEFAULT '{}', output_json TEXT NOT NULL DEFAULT '{}', error TEXT);
CREATE TABLE IF NOT EXISTS opportunities (candidate_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, horizon TEXT NOT NULL, strategy_id TEXT NOT NULL, direction TEXT NOT NULL, entry_price REAL NOT NULL, stop_price REAL, target_price REAL, expected_gross_bps REAL NOT NULL, estimated_cost_bps REAL NOT NULL, expected_net_bps REAL NOT NULL, confidence REAL NOT NULL, status TEXT NOT NULL, rejection_reason TEXT, trace_id TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_opportunities_created ON opportunities(created_at);
CREATE TABLE IF NOT EXISTS decisions (decision_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, trace_id TEXT NOT NULL, action TEXT NOT NULL, symbol TEXT, candidate_id TEXT, reason TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS paper_orders (order_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, candidate_id TEXT, symbol TEXT NOT NULL, side TEXT NOT NULL, quantity REAL NOT NULL, order_type TEXT NOT NULL, status TEXT NOT NULL, fill_price REAL, fill_time TEXT, estimated_cost REAL NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS paper_positions (position_id TEXT PRIMARY KEY, opened_at TEXT NOT NULL, closed_at TEXT, symbol TEXT NOT NULL, side TEXT NOT NULL, quantity REAL NOT NULL, entry_price REAL NOT NULL, exit_price REAL, realised_pnl REAL, status TEXT NOT NULL, source_order_id TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS backtest_runs (backtest_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, strategy_id TEXT NOT NULL, start_time TEXT, end_time TEXT, trades INTEGER NOT NULL, net_return_pct REAL NOT NULL, max_drawdown_pct REAL NOT NULL, win_rate REAL NOT NULL, profit_factor REAL NOT NULL, total_cost_bps REAL NOT NULL, config_json TEXT NOT NULL, result_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS research_experiments (experiment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, name TEXT NOT NULL, hypothesis TEXT NOT NULL, status TEXT NOT NULL, metrics_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS model_registry (model_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL, model_type TEXT NOT NULL, status TEXT NOT NULL, artifact_path TEXT, metrics_json TEXT NOT NULL, approval_note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS stream_watermarks (stream_id TEXT PRIMARY KEY, last_event_time TEXT, last_sequence TEXT, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS system_checkpoints (checkpoint_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, component TEXT NOT NULL, state_json TEXT NOT NULL, code_version TEXT NOT NULL, data_watermark TEXT);
CREATE TABLE IF NOT EXISTS historical_tick_days (provider_id TEXT NOT NULL, symbol TEXT NOT NULL, session_date TEXT NOT NULL, status TEXT NOT NULL, s3_key TEXT, raw_path TEXT, parquet_path TEXT, raw_sha256 TEXT, parquet_sha256 TEXT, raw_size_bytes INTEGER NOT NULL DEFAULT 0, tick_count INTEGER NOT NULL DEFAULT 0, valid_tick_count INTEGER NOT NULL DEFAULT 0, invalid_tick_count INTEGER NOT NULL DEFAULT 0, first_event_ts_ms INTEGER, last_event_ts_ms INTEGER, etag TEXT, error TEXT, attempted_at TEXT, completed_at TEXT, updated_at TEXT NOT NULL, PRIMARY KEY(provider_id,symbol,session_date));
CREATE INDEX IF NOT EXISTS idx_historical_tick_days_symbol_date ON historical_tick_days(provider_id,symbol,session_date);
CREATE INDEX IF NOT EXISTS idx_historical_tick_days_status ON historical_tick_days(provider_id,status,updated_at);
CREATE TABLE IF NOT EXISTS historical_tick_bar_days (provider_id TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, session_date TEXT NOT NULL, status TEXT NOT NULL, source_parquet_sha256 TEXT, parquet_path TEXT, parquet_sha256 TEXT, tick_count INTEGER NOT NULL DEFAULT 0, bar_count INTEGER NOT NULL DEFAULT 0, first_bucket_ts_ms INTEGER, last_bucket_ts_ms INTEGER, aggregation_version TEXT NOT NULL, error TEXT, attempted_at TEXT, completed_at TEXT, updated_at TEXT NOT NULL, PRIMARY KEY(provider_id,symbol,timeframe,session_date));
CREATE INDEX IF NOT EXISTS idx_tick_bar_days_symbol_tf_date ON historical_tick_bar_days(provider_id,symbol,timeframe,session_date);
CREATE INDEX IF NOT EXISTS idx_tick_bar_days_status ON historical_tick_bar_days(provider_id,status,updated_at);
"""

PIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS pit_facts (
 fact_id TEXT PRIMARY KEY, fact_key TEXT NOT NULL, fact_type TEXT NOT NULL, scope TEXT,
 event_time TEXT NOT NULL, published_at TEXT, public_available_at TEXT, source_available_at TEXT,
 observed_at TEXT NOT NULL, ingested_at TEXT NOT NULL, source_id TEXT NOT NULL, source_name TEXT NOT NULL,
 source_revision TEXT, revision INTEGER NOT NULL, supersedes_fact_id TEXT,
 availability_status TEXT NOT NULL, payload_sha256 TEXT NOT NULL, payload_json TEXT NOT NULL,
 UNIQUE(fact_key, revision));
CREATE INDEX IF NOT EXISTS idx_pit_facts_key_revision ON pit_facts(fact_key, revision);
CREATE INDEX IF NOT EXISTS idx_pit_facts_public_available ON pit_facts(public_available_at);
CREATE INDEX IF NOT EXISTS idx_pit_facts_observed ON pit_facts(observed_at);
CREATE INDEX IF NOT EXISTS idx_pit_facts_source_available ON pit_facts(source_available_at);
CREATE TABLE IF NOT EXISTS pit_bars (
 bar_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
 bar_open_time TEXT NOT NULL, bar_close_time TEXT NOT NULL,
 open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
 volume REAL NOT NULL DEFAULT 0, tick_count INTEGER NOT NULL DEFAULT 0,
 source_id TEXT NOT NULL, source_name TEXT NOT NULL,
 source_available_at TEXT, public_available_at TEXT, observed_at TEXT NOT NULL,
 ingested_at TEXT NOT NULL, availability_status TEXT NOT NULL, revision INTEGER NOT NULL,
 supersedes_bar_id TEXT, payload_sha256 TEXT NOT NULL,
 UNIQUE(symbol,timeframe,source_name,bar_open_time,revision));
CREATE INDEX IF NOT EXISTS idx_pit_bars_symbol_tf_close ON pit_bars(symbol,timeframe,bar_close_time);
CREATE INDEX IF NOT EXISTS idx_pit_bars_source_available ON pit_bars(source_available_at);
CREATE INDEX IF NOT EXISTS idx_pit_bars_public_available ON pit_bars(public_available_at);
CREATE INDEX IF NOT EXISTS idx_pit_bars_observed ON pit_bars(observed_at);
CREATE TABLE IF NOT EXISTS replay_sessions (
 session_id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL, started_at TEXT,
 finished_at TEXT, availability_policy TEXT NOT NULL, source_name TEXT, timeframe TEXT NOT NULL,
 symbols_json TEXT NOT NULL, start_at TEXT NOT NULL, end_at TEXT NOT NULL,
 config_json TEXT NOT NULL, result_json TEXT NOT NULL DEFAULT '{}', error TEXT);
CREATE INDEX IF NOT EXISTS idx_replay_sessions_created ON replay_sessions(created_at);
CREATE TABLE IF NOT EXISTS replay_snapshots (
 snapshot_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, simulated_at TEXT NOT NULL,
 availability_policy TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL,
 bar_ids_json TEXT NOT NULL, fact_ids_json TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(session_id) REFERENCES replay_sessions(session_id));
CREATE INDEX IF NOT EXISTS idx_replay_snapshots_session_time ON replay_snapshots(session_id,simulated_at);
CREATE TABLE IF NOT EXISTS replay_steps (
 step_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, simulated_at TEXT NOT NULL,
 snapshot_id TEXT NOT NULL, trace_id TEXT NOT NULL, action TEXT NOT NULL,
 symbol TEXT, candidate_id TEXT, fact_count INTEGER NOT NULL, bar_count INTEGER NOT NULL,
 decision_json TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(session_id) REFERENCES replay_sessions(session_id),
 FOREIGN KEY(snapshot_id) REFERENCES replay_snapshots(snapshot_id));
CREATE INDEX IF NOT EXISTS idx_replay_steps_session_time ON replay_steps(session_id,simulated_at);
CREATE TRIGGER IF NOT EXISTS pit_facts_no_update BEFORE UPDATE ON pit_facts BEGIN SELECT RAISE(ABORT, 'pit_facts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS pit_facts_no_delete BEFORE DELETE ON pit_facts BEGIN SELECT RAISE(ABORT, 'pit_facts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS pit_bars_no_update BEFORE UPDATE ON pit_bars BEGIN SELECT RAISE(ABORT, 'pit_bars are append-only'); END;
CREATE TRIGGER IF NOT EXISTS pit_bars_no_delete BEFORE DELETE ON pit_bars BEGIN SELECT RAISE(ABORT, 'pit_bars are append-only'); END;
CREATE TRIGGER IF NOT EXISTS replay_snapshots_no_update BEFORE UPDATE ON replay_snapshots BEGIN SELECT RAISE(ABORT, 'replay_snapshots are append-only'); END;
CREATE TRIGGER IF NOT EXISTS replay_snapshots_no_delete BEFORE DELETE ON replay_snapshots BEGIN SELECT RAISE(ABORT, 'replay_snapshots are append-only'); END;
CREATE TRIGGER IF NOT EXISTS replay_steps_no_update BEFORE UPDATE ON replay_steps BEGIN SELECT RAISE(ABORT, 'replay_steps are append-only'); END;
CREATE TRIGGER IF NOT EXISTS replay_steps_no_delete BEFORE DELETE ON replay_steps BEGIN SELECT RAISE(ABORT, 'replay_steps are append-only'); END;
"""


@contextmanager
def db_session():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db_session() as conn:
        conn.executescript(SCHEMA)
        conn.executescript(PIT_SCHEMA)
        conn.executescript(INTELLIGENCE_SCHEMA)

INTELLIGENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS intelligence_sync_runs (
 sync_id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, dataset_type TEXT NOT NULL,
 started_at TEXT NOT NULL, finished_at TEXT NOT NULL, status TEXT NOT NULL,
 request_json TEXT NOT NULL, records_seen INTEGER NOT NULL DEFAULT 0,
 facts_inserted INTEGER NOT NULL DEFAULT 0, duplicates_ignored INTEGER NOT NULL DEFAULT 0,
 error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_intelligence_sync_runs_time
 ON intelligence_sync_runs(finished_at DESC);
CREATE TRIGGER IF NOT EXISTS intelligence_sync_runs_no_update BEFORE UPDATE ON intelligence_sync_runs
 BEGIN SELECT RAISE(ABORT, 'intelligence_sync_runs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS intelligence_sync_runs_no_delete BEFORE DELETE ON intelligence_sync_runs
 BEGIN SELECT RAISE(ABORT, 'intelligence_sync_runs are append-only'); END;
"""
