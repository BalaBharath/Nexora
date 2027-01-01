# File and function inventory — cumulative release appendices through Build 4.5.0

The original global totals below were measured at the Build 2.9.0–3.1.0 baseline and are historical. Per-build appendices record each later addition and its named definitions; do not treat the old totals as current.

The 86 project-file entries below are followed by the final two self-referential package entries:

## File-by-file purpose

- `.env.example` — Example local configuration keys; contains no credentials.
- `.gitignore` — Excludes environments, runtime data, secrets, caches and build output from source control.
- `README.md` — Project overview, Windows setup, run commands, demonstration workflow, data format and limits.
- `apps/api/README.md` — Backend-specific run instruction and API docs address.
- `apps/api/app/__init__.py` — Marks the API application package.
- `apps/api/app/api/__init__.py` — Marks the API routes package.
- `apps/api/app/api/routes.py` — HTTP endpoints for health, instruments, bars, CSV import, data catalogue/import history/quality/resampling, scan, events, paper, backtest, research and recovery.
- `apps/api/app/core/__init__.py` — Marks the backend core package.
- `apps/api/app/core/config.py` — Resolves project/runtime directories and local-only configuration; live trading is hard-disabled.
- `apps/api/app/core/database.py` — SQLite schema, WAL connection context manager, transaction cleanup and schema initialisation.
- `apps/api/app/domain/__init__.py` — Marks the backend domain package.
- `apps/api/app/domain/instruments.py` — Seven-pair Forex research registry and allowed timeframe-to-horizon mapping.
- `apps/api/app/domain/schemas.py` — Pydantic request models and validation/normalisation for event, backtest, paper and research requests.
- `apps/api/app/main.py` — Creates the FastAPI application, CORS policy, startup initialisation and root endpoint.
- `apps/api/app/services/__init__.py` — Marks the backend services package.
- `apps/api/app/services/agent_runtime.py` — Persists parent/child agent run records, runtime state, duration, outputs and failures.
- `apps/api/app/services/agents.py` — Forex-focused agent hierarchy catalogue with honest implementation status.
- `apps/api/app/services/backtester.py` — Runs the simple bar-based baseline backtest with cost assumptions and persists results.
- `apps/api/app/services/cross_market.py` — Legacy module name; computes Forex currency-strength proxy and rolling major-pair return correlations.
- `apps/api/app/services/event_store.py` — UTC clock, stable event de-duplication and event archive queries.
- `apps/api/app/services/features.py` — EMA, RSI, RSI series, ATR and market-state summary calculations.
- `apps/api/app/services/market_data.py` — Timestamp/CSV validation, immutable raw CSV archive, Forex-only bar access/coverage and import provenance.
- `apps/api/app/services/orchestrator.py` — Runs the market scan, records child-agent traces, candidate statuses, opportunity ranking and final decision.
- `apps/api/app/services/paper.py` — Creates simulated paper fills, closes a paper position with latest hourly close and reads ledger state.
- `apps/api/app/services/recovery.py` — Stores checkpoints/watermarks, reports archive status and returns read-only archived-event replay.
- `apps/api/app/services/research.py` — Records research hypotheses and reads the experiment/model metadata registries.
- `apps/api/app/services/risk.py` — Applies deterministic candidate eligibility rules and calculates abstract simulator quantity.
- `apps/api/app/services/strategies.py` — Generates EMA-cross and RSI-extreme baseline candidates.
- `apps/dashboard/index.html` — Browser entry document for the React dashboard.
- `apps/dashboard/package.json` — Frontend dependency declarations and Vite dev/build scripts.
- `apps/dashboard/package-lock.json` — Locked frontend dependency versions used for repeatable npm installs.
- `apps/dashboard/src/App.tsx` — Forex-only single-page dashboard, major-pair market monitor, historical paper, agent tree, decision, risk, event and research views.
- `apps/dashboard/src/api.ts` — Typed fetch wrapper and JSON POST helper for the backend API.
- `apps/dashboard/src/main.tsx` — Mounts the React application and global stylesheet.
- `apps/dashboard/src/styles.css` — Base dark operations-console visual system, tables, status indicators and desktop layouts.
- `apps/dashboard/src/responsive.css` — Breakpoint rules for tablet/mobile reflow, shrink-safe grids, wrapping and horizontally scrollable data tables.
- `apps/dashboard/src/vite-env.d.ts` — Loads Vite client type declarations for import.meta.env and Vite runtime types.
- `apps/dashboard/tsconfig.json` — Strict TypeScript compiler configuration for dashboard source.
- `apps/dashboard/tsconfig.node.json` — TypeScript configuration for Vite tooling.
- `apps/dashboard/vite.config.ts` — Configures React plugin and local Vite development/preview ports.
- `data/demo/AUDUSD.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/EURUSD.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/GBPUSD.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/NZDUSD.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/README.txt` — Labels bundled CSV fixtures as synthetic and not suitable for strategy validation.
- `data/demo/USDCAD.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/USDCHF.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/demo/USDJPY.csv` — Synthetic hourly OHLC fixture file for the named research symbol; not real market data.
- `data/providers/README.md` — Defines Forex-specific provider adapter requirements; no provider is connected.
- `data/providers/forex-provider-matrix.json` — Machine-readable Forex provider roles, planned data types and connection states.
- `docs/ARCHITECTURE.md` — Explains the Forex-only modular-monolith runtime, OTC source identity, data flow and research/execution separation.
- `docs/FOREX_SCOPE_0.5.0.md` — Defines the active Forex universe, provider plan, OTC microstructure rules and release boundaries.
- `docs/DATA_FORMAT.md` — Documents OHLC CSV, event and checkpoint/watermark data contracts.
- `docs/IMPLEMENTATION_STATUS.md` — Separates implemented, partial/prototype and not-implemented capabilities.
- `docs/SAFETY_AND_LIMITS.md` — Documents paper-only operation, Indian venue/legal checks and simulator limitations.
- `docs/UPDATE_AND_REPLACE.md` — User instructions for replacing source files while preserving .data and creating no backups.
- `docs/RESPONSIVE_UI.md` — Documents dashboard breakpoints, reflow behaviour and responsive layout safeguards.
- `pyproject.toml` — Python package metadata and pytest configuration.
- `requirements.txt` — Python API, numerical processing, multipart import and test dependencies.
- `research_lab/README.md` — Documents isolation and the metadata-only state of future autonomous research components.
- `scripts/generate-demo-data.py` — Generates the deterministic synthetic OHLC fixture set for all seven Forex research pairs.
- `scripts/run-backend.ps1` — Runs the FastAPI/uvicorn API on loopback port 8000.
- `scripts/run-dashboard.ps1` — Runs Vite dashboard on loopback port 5173.
- `scripts/run-tests.ps1` — Runs pytest and the Vite/TypeScript production build.
- `scripts/setup-windows.ps1` — Creates the Python virtual environment, checks Python 3.11+/Node 22.12+, and installs Python/npm dependencies.
- `scripts/start-local.ps1` — Opens separate local backend/frontend PowerShell windows and launches the dashboard.
- `scripts/update-handoff-0.2.1.ps1` — Updates the existing master handoff and file/function inventory for build 0.3.0.
- `tests/conftest.py` — Project support file; see its parent directory documentation.
- `tests/test_api.py` — Project support file; see its parent directory documentation.
- `tests/test_backtester.py` — Project support file; see its parent directory documentation.
- `tests/test_features.py` — Project support file; see its parent directory documentation.
- `tests/test_market_data.py` — Project support file; see its parent directory documentation.
- `tests/test_risk_and_events.py` — Project support file; see its parent directory documentation.

- `docs/BUILD_REPAIR_0.1.2.md` — Documents the JSX syntax repair for the dashboard refresh button.
- `docs/DASHBOARD_ICON_FIX.md` — Records the migration from Unicode navigation glyphs to inline SVG icons.
- `scripts/fix-dashboard-icons.ps1` — Applies the dashboard SVG icon replacement.
- `scripts/repair-dashboard-build-0.1.2.ps1` — Repairs the refresh-button JSX and makes the icon updater safer.
- `apps/api/app/services/data_intelligence.py` — Provides the stored-data catalogue, import provenance, OHLC integrity diagnostics, potential-gap estimates and conservative intraday resampling.
- `apps/dashboard/src/DataHub.tsx` — Renders the archive catalogue, import history, quality report and derived-timeframe controls.
- `apps/dashboard/src/data-hub.css` — Styles the Data Hub tables, summary cards, status states and responsive controls.
- `tests/test_data_intelligence.py` — Tests archive catalogue, import provenance, weekday/weekend gap handling and safe timeframe derivation.
- `scripts/apply-build-0.3.0.ps1` — Wires the Data Hub into the API/dashboard and updates the master handoff and function inventory.
- `docs/DATA_INTELLIGENCE_0.3.0.md` — Documents data-quality semantics, endpoint contracts and resampling constraints.
- `docs/FILE_AND_FUNCTION_INVENTORY.md` — This file; exact file/function counts and per-function purpose index.
- `Everything about project/Everythign about Project.txt` — Authoritative user handoff, decisions, implementation status, update process and full inventory appendix.

## Python function-by-function reference

### `apps/api/app/api/routes.py` — 29 named definition(s)
- `def health()` (line 23) — Checks SQLite connectivity and returns the local-only runtime status.
- `def overview()` (line 28) — Aggregates market coverage, archive counts, open paper positions and agent catalogue.
- `def instruments()` (line 35) — Returns the seven Forex research pairs and permitted timeframe mapping.
- `def coverage()` (line 38) — Returns the number and date range of imported bars by symbol/timeframe.
- `def bars(symbol: str, timeframe: str='1h', limit: int=500)` (line 41) — Returns selected OHLC bars plus the computed feature summary.
- `async def import_csv(symbol: str, timeframe: str='1h', file: UploadFile=File(...))` (line 47) — Validates and archives the uploaded CSV, then records normalised bars.
- `def scan(timeframe: str='1h', estimated_cost_bps: float=4.0)` (line 54) — Runs a scan across the configured research universe; it never submits orders.
- `def opportunities(limit: int=100)` (line 60) — Returns the most recent stored candidates and their payloads.
- `def decisions(limit: int=100)` (line 63) — Returns the audit decision records produced by scan runs.
- `def agents()` (line 66) — Returns the design-time agent/module catalogue and truthful status labels.
- `def agent_runs(limit: int=100)` (line 69) — Returns real parent/child runtime execution records and outputs/errors.
- `def create_event(request: EventCreate)` (line 72) — Validates and stores a manually supplied news/macro/market/system event.
- `def events(limit: int=100, event_type: str | None=None)` (line 77) — Queries the permanent event/observation archive.
- `def backtest(request: BacktestRequest)` (line 80) — Validates a backtest request and runs the selected baseline simulation.
- `def backtests(limit: int=50)` (line 85) — Returns persisted baseline backtest summaries.
- `def paper_order(request: PaperOrderRequest)` (line 88) — Creates a simulated fill for an existing eligible candidate.
- `def close_position(position_id: str)` (line 93) — Closes an open paper position using the latest stored 1h bar close.
- `def paper_state()` (line 98) — Returns the most recent simulated orders and positions.
- `def new_experiment(request: ResearchExperimentCreate)` (line 101) — Stores a proposed research hypothesis without training or promotion.
- `def experiments()` (line 104) — Lists stored research experiment metadata.
- `def models()` (line 107) — Lists model registry metadata; this build does not train/register an ML model.
- `def strength(timeframe: str='1h')` (line 110) — Returns a simple cross-pair currency-strength proxy for a timeframe.
- `def correlations(timeframe: str='1h')` (line 113) — Computes pairwise correlations of aligned-by-tail close-to-close returns (prototype).
- `def recovery()` (line 116) — Returns archive counts, stream watermarks and checkpoint metadata.
- `def checkpoint(component: str='orchestrator')` (line 119) — Stores a small local checkpoint marker for the named component.
- `def watermark(stream_id: str, last_event_time: str, last_sequence: str | None=None)` (line 123) — Creates/updates the saved event-time and sequence watermark for a stream.
- `def replay(limit: int=500)` (line 126) — Returns stored events in read-only replay mode without placing orders.
- `def metrics()` (line 129) — Returns process ID, data directory, disk capacity and GPU/live flags.
- `def load_demo()` (line 135) — Imports the seven bundled synthetic demo CSVs into the local archive.

- `def data_catalogue()` (near line 131) — Returns stored symbol/timeframe datasets, bar ranges, source counts and import counts.
- `def data_imports(limit: int = 50)` (near line 134) — Lists recent import-batch provenance records with a bounded result limit.
- `def data_quality(symbol: str, timeframe: str = '1h')` (near line 138) — Returns read-only OHLC integrity, off-grid and potential-gap diagnostics.
- `def resample_data(symbol: str, source_timeframe: str, target_timeframe: str)` (near line 144) — Creates complete, UTC-aligned derived intraday bars without mixing an existing target dataset.
### `apps/api/app/core/database.py` — 2 named definition(s)
- `def db_session()` (line 84) — Opens a SQLite WAL connection and commits/rolls back/closes it safely.
- `def init_db()` (line 99) — Creates the SQLite schema and required indexes if absent.

### `apps/api/app/domain/instruments.py` — 3 named definition(s)
- `def get_instruments()` (line 13) — Returns a copy of the configured Forex research pair list.
- `def get_instrument(symbol: str)` (line 16) — Looks up a Forex research pair by normalised symbol.
- `def validate_timeframe(timeframe: str)` (line 20) — Maps an allowed timeframe to its horizon or raises an error.

### `apps/api/app/domain/schemas.py` — 2 named definition(s)
- `def normalise_event_time(cls, value)` (line 16) — Parses an event timestamp and converts it to UTC ISO-8601.
- `def normalise_symbol(cls, v)` (line 31) — Uppercases and strips slash characters in a backtest symbol.

### `apps/api/app/main.py` — 2 named definition(s)
- `async def lifespan(app: FastAPI)` (line 9) — Initialises the database during API startup and yields application lifetime.
- `def root()` (line 18) — Returns the service name, API docs path and current execution mode.

### `apps/api/app/services/agent_runtime.py` — 4 named definition(s)
- `def start_agent_run(agent_id, parent_run_id=None, input_payload=None)` (line 6) — Creates a RUNNING parent/child agent execution record with input data.
- `def finish_agent_run(run_id, output_payload=None, status='SUCCEEDED')` (line 12) — Marks a run complete and stores output, status, finish time and duration.
- `def fail_agent_run(run_id, error)` (line 23) — Marks a run FAILED and records the error plus execution duration.
- `def list_agent_runs(limit=100)` (line 33) — Returns recent execution records with parsed input/output JSON.

### `apps/api/app/services/agents.py` — 1 named definition(s)
- `def get_agent_catalogue()` (line 26) — Returns the static module hierarchy and implemented/partial/future status.

### `apps/api/app/services/backtester.py` — 2 named definition(s)
- `def run_backtest(symbol, timeframe, strategy_id, initial_equity=10000, cost_bps_per_side=2.0, slippage_bps_per_side=1.0, position_fraction=0.1)` (line 8) — Runs EMA/RSI bar-close research simulation with configured costs and stores metrics/trades.
- `def list_backtests(limit=50)` (line 45) — Lists saved backtest result summaries.

### `apps/api/app/services/cross_market.py` — 2 named definition(s)
- `def currency_strength(timeframe='1h', limit=100)` (line 4) — Aggregates each pair return into base and quote currency contribution scores.
- `def rolling_pair_correlations(timeframe='1h', limit=200)` (line 13) — Calculates pairwise correlations from recent return vectors where data exists.

### `apps/api/app/services/event_store.py` — 3 named definition(s)
- `def utc_now()` (line 5) — Returns the current UTC timestamp in ISO-8601 format.
- `def record_event(event_type: str, event_time: str, source: str, payload: dict, symbol: str | None=None, severity: str='INFO', event_key: str | None=None)` (line 7) — Hashes or uses a supplied event key, inserts once and reports de-duplication.
- `def list_events(limit=100, event_type=None)` (line 20) — Reads newest archived events and parses their JSON payloads.

### `apps/api/app/services/features.py` — 5 named definition(s)
- `def ema(values, period)` (line 3) — Computes an exponential moving average series for a positive period.
- `def rsi(values, period=14)` (line 10) — Computes the final Wilder-style relative-strength index value.
- `def atr(bars, period=14)` (line 23) — Computes a Wilder-smoothed average true range value.
- `def summarize(bars)` (line 32) — Builds a compact market-state summary from OHLC bars and indicators.
- `def rsi_series(values, period=14)` (line 43) — Computes RSI at each index in linear time, returning None during warm-up.

### `apps/api/app/services/market_data.py` — 4 named definition(s)
- `def parse_timestamp(value: str)` (line 10) — Parses an ISO timestamp and normalises it to UTC; naive values are treated as UTC.
- `def import_csv_bytes(content: bytes, symbol: str, timeframe: str, source='csv_upload')` (line 16) — Validates the complete CSV, saves an immutable raw copy, records import metadata and inserts unique bars.
- `def get_bars(symbol: str, timeframe: str, limit=1000)` (line 58) — Returns chronological OHLC records for a symbol/timeframe within the row limit.
- `def market_coverage()` (line 64) — Aggregates imported bar counts and coverage timestamps.

### `apps/api/app/services/orchestrator.py` — 3 named definition(s)
- `def run_scan(symbols=None, timeframe='1h', estimated_cost_bps=4.0)` (line 11) — Runs data, feature, baseline strategy, risk and ranking modules; records observations and no-trade decisions.
- `def list_decisions(limit=100)` (line 62) — Lists recent decisions for the dashboard audit view.
- `def list_opportunities(limit=100)` (line 66) — Lists recent opportunities and parses their stored payloads.

### `apps/api/app/services/paper.py` — 3 named definition(s)
- `def create_paper_order(candidate_id, quantity)` (line 7) — Checks candidate eligibility/limits then saves an abstract immediate simulated fill and position.
- `def close_paper_position(position_id)` (line 23) — Uses the latest available 1h close to record a simulated position close and abstract P&L.
- `def list_paper_state()` (line 35) — Returns recent paper positions and orders.

### `apps/api/app/services/recovery.py` — 4 named definition(s)
- `def save_checkpoint(component, state, data_watermark=None, code_version='0.1.0')` (line 6) — Stores component state, code version and optional data watermark.
- `def set_watermark(stream_id, last_event_time, last_sequence=None)` (line 11) — Upserts the last event-time/sequence position for a data stream.
- `def recovery_status()` (line 15) — Returns watermarks, checkpoints, data counts and explicit provider-gap-fill status.
- `def replay_events(limit=500)` (line 22) — Returns a read-only collection of archived events; never executes trades.

### `apps/api/app/services/research.py` — 3 named definition(s)
- `def create_experiment(name, hypothesis, notes='')` (line 6) — Stores a PROPOSED research hypothesis and notes.
- `def list_experiments()` (line 11) — Returns stored experiment records with parsed metrics.
- `def list_models()` (line 15) — Returns registered model metadata with parsed metrics.

### `apps/api/app/services/risk.py` — 2 named definition(s)
- `def evaluate_candidate(candidate, policy=None, open_positions=0)` (line 3) — Applies deterministic net-edge, confidence, entry and open-position hard gates.
- `def calculate_quantity(equity, entry_price, position_fraction=0.1)` (line 11) — Returns a clamped abstract notional quantity for simulator use only.

### `apps/api/app/services/strategies.py` — 2 named definition(s)
- `def generate_candidates(symbol, timeframe, bars, estimated_cost_bps=4.0)` (line 9) — Creates EMA-cross and RSI-extreme research candidates from available bars.
- `def _candidate(symbol, timeframe, strategy, direction, price, gross, cost, confidence)` (line 27) — Builds the candidate record including symbol, direction, levels, costs and edge estimate.

### `tests/conftest.py` — 1 named definition(s)
- `def client(tmp_path, monkeypatch)` (line 10) — Pytest fixture that creates a temporary SQLite DB and yields a FastAPI TestClient.

### `tests/test_api.py` — 4 named definition(s)
- `def test_health_and_registry(client)` (line 1) — Checks health is paper-only and the Forex research pair Forex registry contains seven pairs.
- `def test_event_api_archives_manual_event(client)` (line 6) — Checks manual macro event submission and retrieval.
- `def test_demo_load_endpoint(client)` (line 11) — Checks bundled synthetic demo CSVs can be imported through the API.
- `def test_scan_archives_observations_without_orders(client)` (line 18) — Checks scan creates decision/agent trace and archived observations without orders.

### `tests/test_backtester.py` — 1 named definition(s)
- `def test_backtest_runs_and_persists(client)` (line 4) — Loads deterministic in-test bars, runs the backtester and checks summary fields.

### `tests/test_features.py` — 5 named definition(s)
- `def bars(values)` (line 3) — Returns selected OHLC bars plus the computed feature summary.
- `def test_ema_tracks_values()` (line 5) — Checks EMA output length and response direction for an increasing series.
- `def test_rsi_uptrend_is_100()` (line 9) — Checks RSI returns 100 for a one-way increasing sequence.
- `def test_atr_positive()` (line 11) — Checks ATR remains positive for a varying price series.
- `def test_summarize_warming_up()` (line 13) — Checks short history is labelled WARMING_UP.

### `tests/test_market_data.py` — 4 named definition(s)
- `def csv_data()` (line 5) — See the implementation and surrounding service documentation for this helper.
- `def test_import_bars_and_deduplicates(client)` (line 13) — Checks validated CSV insert, immutable raw archive and duplicate suppression.
- `def test_rejects_unknown_symbol()` (line 22) — Checks non-registry symbols are refused by the importer.
- `def test_invalid_ohlc_rejected()` (line 25) — Checks malformed high/low relationships are rejected before persistence.

### `tests/test_risk_and_events.py` — 2 named definition(s)
- `def test_risk_vetoes_cost_negative_edge()` (line 4) — Checks the risk governor rejects a candidate with negative net edge.
- `def test_event_store_deduplicates(client)` (line 8) — Checks a stable event key stores only one copy of the event.

### `tests/test_data_intelligence.py` — 7 named definition(s)
- `def bars_csv(timestamps, base=1.1000)` — Builds deterministic, valid OHLC test rows.
- `def test_catalogue_and_import_history(client)` — Verifies dataset catalogue totals and saved import provenance.
- `def test_quality_reports_missing_weekday_interval(client)` — Checks weekday gaps are counted and reported without changing source bars.
- `def test_quality_excludes_full_weekend_intervals(client)` — Checks full Saturday/Sunday intervals are excluded by the documented approximation.
- `def test_resample_builds_only_complete_aligned_bucket(client)` — Checks OHLC aggregation, complete-bucket filtering, volume sum and DERIVED provenance.
- `def test_resample_rejects_existing_target_and_daily_target(client)` — Checks existing target data is not mixed and daily aggregation remains disabled.
- `def test_resample_normalizes_offset_aware_timestamps(client)` — Checks offset-aware source timestamps are converted to UTC before target-bucket alignment.
## TypeScript / TSX function-by-function reference

### `apps/dashboard/src/App.tsx` — 18 named definition(s)
- `fmt` — Formats numeric dashboard values with a requested maximum number of decimal places.
- `Pill` — Renders a status label using a state-specific colour treatment.
- `Metric` — Renders one KPI value, label and optional supporting line.
- `Empty` — Renders a consistent empty-state prompt for data views.
- `App` — Owns dashboard state, loads API data, handles actions and renders the ten dashboard pages.
- `refresh` — Fetches overview, agents/runs, opportunities, decisions, events, paper, research, backtests and system status.
- `act` — Runs one API action, handles busy/error/toast state and refreshes all dashboard data.
- `loadDemo` — Requests import of the bundled synthetic demo datasets.
- `runScan` — Starts a multi-instrument scan at the selected timeframe and cost assumption.
- `upload` — Submits a selected OHLC CSV file to the validated import endpoint.
- `submitEvent` — Saves a manually entered event/news/macro record.
- `submitExperiment` — Records a research hypothesis in the experiment register.
- `runBt` — Submits selected symbol/timeframe/baseline and cost assumptions to the backtester.
- `createPaper` — Sends the chosen eligible candidate and abstract quantity to the paper broker.
- `renderPage` — Selects and builds the JSX view for the currently active workspace section.
- `Header` — Renders a consistent page title and subtitle block.
- `MarketRow` — Loads and displays one instrument/timeframe feature summary.
- `PaperTable` — Displays paper position rows and a consistent empty state.

### `apps/dashboard/src/DataHub.tsx` — 4 named definition(s)
- `DataHub` — Renders the data archive, quality and provenance workspace.
- `loadData` — Loads the stored dataset catalogue and recent CSV import batches.
- `inspectQuality` — Requests a read-only quality report for the selected symbol/timeframe.
- `resample` — Requests conservative intraday aggregation and refreshes the displayed catalogue/report.
### `apps/dashboard/src/api.ts` — 2 named definition(s)
- `api` — Performs typed fetch requests, parses JSON and raises readable API errors.
- `post` — Serialises a JSON body and sends a POST request through the API helper.

## Function-counting rule

Counts include Python function/method definitions found by Python AST, including tests and the pytest fixture. TypeScript/TSX count includes named functions, components and named callback variables documented above. Inline anonymous arrow callbacks and JSX event handlers are not assigned separate names and are not included. CSS selectors, SQL statements and declarative configuration do not count as functions.



## Build 0.4.0 additions and replacements

- `apps/dashboard/src/App.tsx` — replaces the persistent-sidebar dashboard with the single-page shell, modal menu, three execution modes, read-only Intelligence view and Historical Paper controls/results.
- `apps/dashboard/src/main.tsx` — loads the new single-page visual layer after the existing style sheets.
- `apps/dashboard/src/single-page.css` — responsive single-page header, mode selector, modal navigation, historical-paper controls, aggregate result cards and observer layouts.
- `apps/api/app/domain/schemas.py` — adds `HistoricalPaperRequest` validation and symbol normalization.
- `apps/api/app/api/routes.py` — adds POST `/historical-paper/run` and GET `/historical-paper/runs`.
- `apps/api/app/services/historical_paper.py` — `_utc_bound` parses inclusive UTC date bounds; `_signal` computes the selected baseline signal from the prior completed bar; `_simulate_symbol` replays one symbol with abstract capital and estimated costs; `run_historical_paper` coordinates multi-symbol replay, aggregates results and persists a summary; `list_historical_paper_runs` returns saved summaries without order details.
- `tests/test_historical_paper.py` — checks insufficient-data rejection, date-window historical replay, summary-only response and saved run history.
- `scripts/apply-build-0.4.0.ps1` — safely updates the master TXT version/status and this inventory after the overlay is extracted.

New named Python definitions: `HistoricalPaperRequest.normalise_symbols`, `historical_paper`, `historical_paper_runs`, `_utc_bound`, `_signal`, `_simulate_symbol`, `run_historical_paper`, `list_historical_paper_runs`, `test_historical_paper_requires_archived_data`, `test_historical_paper_returns_summary_not_order_list`.

Updated `App.tsx` named definitions: `Icon`, `Status`, `PageHeading`, `Metric`, `Empty`, `App`, `refresh`, `closeOnEscape`, `notify`, `perform`, `loadDemo`, `runHistorical`, `selectPage`, `chooseMode`, `renderHistoricalPaper`, `renderLivePaper`, `renderLiveReal`, `renderPage`.
## Build 0.5.0 scope update

- Active instrument universe: seven Forex major pairs only.
- Removed `data/demo/XAUUSD.csv`; other legacy `.data` records are retained but filtered from active coverage/catalogue.
- Added `data/providers/forex-provider-matrix.json` and `docs/FOREX_SCOPE_0.5.0.md`.
- Added `scripts/apply-build-0.5.0.py` as the guarded local overlay updater.
- Python definition count increases by five for the updater helpers; application and test definitions are unchanged.
- Full local pytest and Vite build must be run after applying this overlay on the user's machine.

### `scripts/apply-build-0.5.0.py` — 5 named definition(s)
- `read(rel)` — Reads a required project file using UTF-8.
- `remember(path)` — Captures original bytes in memory once so failed updates can restore modified files without backup files.
- `write(rel, content)` — Writes a project file and creates its parent directory.
- `replace_exact(rel, old, new, expected=1)` — Applies a guarded exact-text replacement only when the expected occurrence count matches.
- `main()` — Applies the Forex-only release updates and preserves local `.data` and `.env`.


## Build 0.6.0 additions

- `apps/api/app/providers/__init__.py` — Historical market-data provider package.
- `apps/api/app/providers/historical.py` — Provider-neutral protocol contract for daily historical tick objects.
- `apps/api/app/providers/dukascopy_s3.py` — Requester Pays S3 daily BI5 transport with atomic raw-file downloads and boto3 credential-chain support.
- `apps/api/app/services/tick_archive.py` — Streaming BI5 decoder, Parquet writer, checksums, SQLite tick-day manifests and coverage summaries.
- `apps/api/app/services/tick_ingestion.py` — Bounded resumable date-range ingestion and explicit provider/data-rights safety gates.
- `apps/api/app/api/routes.py` — Adds tick provider status and tick coverage API endpoints.
- `apps/api/app/core/database.py` — Adds `historical_tick_days` manifest table and indexes using additive `CREATE TABLE IF NOT EXISTS`.
- `apps/api/app/core/config.py` — Loads local `.env` without overriding process variables and adds disabled-by-default Dukascopy settings.
- `apps/api/app/main.py` — Reports API version 0.6.0.
- `scripts/download-forex-ticks.py` — Bounded CLI for planning, listing instruments and ingesting one pair or all seven.
- `scripts/apply-build-0.6.0.py` — Additive schema initialization and idempotent master-handoff/inventory append.
- `tests/test_historical_ticks.py` — Offline BI5 decoder, validation, Parquet and API/manifest tests.
- `data/providers/forex-provider-matrix.json` — Marks Dukascopy adapter implemented but disabled by default; leaves MT5/FRED/GDELT unconnected.
- `docs/BUILD_0.6.0_HANDOFF.txt` — Release handoff appendix for the authoritative master project record.
- `docs/BUILD_0.6.0_INVENTORY_APPENDIX.md` — Inventory entries for the 0.6.0 files and changes.

Functions added: `DukascopyS3Provider.object_key`, `DukascopyS3Provider.list_instruments`, `DukascopyS3Provider.download_daily_file`, `sha256_file`, `point_value_for_symbol`, `raw_tick_path`, `parquet_tick_path`, `iter_bi5_daily_ticks`, `write_bi5_parquet`, `upsert_tick_day`, `get_tick_day`, `get_tick_coverage`, `_now`, `assert_dukascopy_download_enabled`, `ingest_dukascopy_range`, `parse_date`, `build_parser`, `main`.


## Build 0.7.0 additions

### New and changed files

- `.github/workflows/ci.yml` — Runs backend pytest and the Vite production build for pushes and pull requests to `main`.
- `README.md` — Updated installation, tick aggregation, research API, resource limits and release boundaries.
- `apps/api/README.md` — Updated API run and Build 0.7.0 capability description.
- `apps/api/app/api/tick_research.py` — Validates read-only coverage/bar-preview requests and quote-side historical backtest requests.
- `apps/api/app/main.py` — Registers the tick-research router and reports release 0.7.0.
- `apps/api/app/providers/dukascopy_s3.py` — Supports explicit forced source refresh and checks the downloaded byte count against S3 ContentLength.
- `apps/api/app/providers/historical.py` — Adds the optional `force_download` argument to the provider-neutral daily tick protocol.
- `apps/api/app/services/tick_archive.py` — Adds normalizer-version inspection and monotonic timestamp validation; preserves and flags consecutive duplicate source records.
- `apps/api/app/services/tick_ingestion.py` — Adds raw/Parquet checksum and normalizer-version checks before idempotent skip; can re-normalize retained raw files on a normal ingestion run.
- `apps/api/app/services/tick_bars.py` — Aggregates valid quotes into UTC bid/ask/mid/spread OHLC bars, maintains provider-scoped daily manifests and performs bounded verified reads.
- `apps/api/app/services/tick_maintenance.py` — Re-normalizes retained raw BI5 files locally without network access.
- `apps/api/app/services/tick_research.py` — Runs EMA/RSI research on tick-derived bars using bid/ask-side fills, adverse slippage and additional commission assumptions.
- `apps/dashboard/src/TickResearchPanel.tsx` — Shows provider-scoped derived-bar coverage inside the Data Hub.
- `docs/ARCHITECTURE.md` — Describes the Build 0.7.0 tick-to-bar and quote-side research path.
- `docs/IMPLEMENTATION_STATUS.md` — Reconciles implemented capabilities and remaining limitations.
- `docs/BUILD_0.7.0_HANDOFF.txt` — Release handoff addendum for the authoritative master TXT.
- `docs/BUILD_0.7.0_INVENTORY_APPENDIX.md` — This source/function inventory appendix.
- `pyproject.toml` — Updates package metadata to version 0.7.0.
- `scripts/apply-build-0.7.0.py` — Applies the additive SQLite schema, API/UI wiring and handoff/inventory updates.
- `scripts/build-forex-tick-bars.py` — Runs bounded local tick-to-bar aggregation without network access.
- `scripts/rebuild-forex-tick-archive.py` — Rebuilds normalized Parquet locally from raw retained BI5.
- `tests/test_tick_research.py` — Exercises normalizer ordering, duplicate handling, UTC aggregation, idempotency, provider isolation, quote-side fills, read bounds and API validation.

### New named Python definitions

`apps/api/app/api/tick_research.py` — 5 definitions:
- `coverage(provider_id)` — Returns provider-scoped coverage so OTC sources cannot be blended.
- `bars(symbol, timeframe, start_date, end_date, limit)` — Returns bounded UTC tick-derived bars.
- `backtest(request)` — Validates and executes a historical quote-side research run.
- `backtests(limit)` — Lists persisted tick-research summaries.
- `TickBarBacktestRequest.normalize_symbol(value)` — Normalizes a pair identifier before service validation.

`apps/api/app/services/tick_archive.py` — 1 added definition:
- `parquet_normalizer_version(path)` — Reads the normalizer marker from a Parquet file without loading the full archive.

`apps/api/app/services/tick_ingestion.py` — 1 added definition:
- `_archive_is_current(existing, raw_path, parquet_path)` — Verifies raw and normalized SHA-256 values and the normalizer version before skipping a completed day.

`apps/api/app/services/tick_bars.py` — 11 definitions:
- `tick_bar_path(...)` — Resolves the provider/pair/timeframe/day Parquet partition.
- `_safe_data_path(path)` — Prevents archive reads from escaping the configured data directory.
- `iter_valid_ticks(path, session_date)` — Streams validated ticks from one daily Parquet partition.
- `_new_bar(...)` — Creates a bid/ask/mid/spread OHLC bucket from the first quote.
- `_update_bar(bar, tick)` — Updates quote OHLC, average spread and quote-volume totals.
- `aggregate_tick_day(...)` — Converts valid ticks into UTC-aligned bars without filling empty buckets.
- `_write_bars_atomic(bars, output_path)` — Writes compressed Parquet through a temporary file and atomic replacement.
- `upsert_tick_bar_day(record)` — Persists the daily aggregation manifest.
- `build_tick_bars_range(...)` — Builds or verifies bounded day partitions for selected timeframes.
- `get_tick_bar_coverage(provider_id)` — Returns pair/timeframe coverage for exactly one provider.
- `read_tick_bars(...)` — Reads hash/version-verified bars within the 10,000-row limit.

`apps/api/app/services/tick_maintenance.py` — 1 definition:
- `rebuild_tick_archive_from_raw(symbol, start_date, end_date)` — Re-normalizes existing BI5 files without making S3 requests.

`apps/api/app/services/tick_research.py` — 6 definitions including a nested helper:
- `_signal_for_execution_index(...)` — Computes a signal from completed bars strictly before the execution bar.
- `_quote_fill(...)` — Simulates entry/exit at the appropriate bid/ask quote with adverse slippage.
- `_close_fill(...)` — Marks or closes a position at the appropriate bid/ask close.
- `run_tick_bar_backtest(...)` — Runs the bounded research simulation and persists its summary.
- `close_position(...)` — Nested helper that realizes the simulated position and commission.
- `list_tick_research_backtests(limit)` — Lists persisted tick-derived research results.

`apps/api/app/providers/dukascopy_s3.py`, `apps/api/app/providers/historical.py`, `apps/api/app/main.py` — Existing definitions were updated but no additional named definitions were introduced in these files.

### New scripts and tests

- `scripts/apply-build-0.7.0.py` — `patch_once`, `main` (2 named definitions).
- `scripts/build-forex-tick-bars.py` — `parse_date`, `main` (2 named definitions).
- `scripts/rebuild-forex-tick-archive.py` — `parse_date`, `main` (2 named definitions).
- `tests/test_tick_research.py` — 15 named definitions: `_utc_midnight_ms`, `_tick_rows`, `_setup_temp_archive`, `_write_source_ticks`, `test_normalizer_keeps_timestamp_watermark_monotonic_and_flags_duplicate`, `test_out_of_day_timestamp_does_not_poison_ordering_watermark`, `test_daily_backtest_window_can_exceed_one_aggregation_batch`, `test_tick_bar_aggregator_builds_bid_ask_mid_and_spread_ohlc`, `test_tick_bar_build_is_idempotent_and_coverage_is_pair_timeframe_scoped`, `test_tick_bar_coverage_never_mixes_provider_sources`, `test_tick_research_read_window_supports_daily_history`, `test_tick_backtest_uses_ask_for_long_entry_and_bid_for_long_exit`, `test_tick_backtest_refuses_silent_bar_truncation`, `test_tick_research_api_coverage_and_backtest_validation`, `test_tick_derived_bars_endpoint_returns_empty_before_archive`.

### New named TypeScript / TSX definition

- `apps/dashboard/src/TickResearchPanel.tsx` — `TickResearchPanel` component (1 named definition).

### Updated inventory totals

Based on the Build 0.6.0 inventory counts plus the 46 added Python definitions and one added TSX component: 167 Python definitions (117 application, 39 tests/fixtures, 11 updater/tooling), 26 TypeScript/TSX definitions, 193 total named definitions. The repository contained 103 tracked blobs at the Build 0.6.0 source baseline; Build 0.7.0 adds 12 new tracked source/documentation/workflow files, for 115 tracked blobs after the update. Runtime `.data`, `.env`, environments, package caches and generated outputs are not included.


## Build 0.8.0 additions

### New files

- `apps/api/app/api/point_in_time.py` — point-in-time fact/bar endpoints, CSV and local tick-archive import, and historical replay APIs.
- `apps/api/app/domain/point_in_time_schemas.py` — request schemas and the three allowed availability-policy names.
- `apps/api/app/services/point_in_time.py` — append-only facts and bars, timestamp validation, source identity, revisions, as-of snapshots and point-in-time archive summaries.
- `apps/api/app/services/historical_replay.py` — chronological replay clock, immutable snapshot persistence, shared-orchestrator invocation, replay session/step audit reads.
- `apps/dashboard/src/PointInTimeReplayPanel.tsx` — Data Hub UI for temporal CSV import, replay policy selection, historical run and saved session inspection.
- `tests/test_point_in_time_replay.py` — tests revision timing, unknown-availability exclusion, completed-bar gating, invalid CSV validation and shared-orchestrator replay.
- `docs/BUILD_0.8.0_HANDOFF.txt` — release addendum for the authoritative master TXT.
- `docs/BUILD_0.8.0_INVENTORY_APPENDIX.md` — this source/function inventory appendix.
- `scripts/apply-build-0.8.0.py` — additive local schema initialization, Data Hub wiring and idempotent handoff/inventory update.

### Replaced files

- `apps/api/app/core/database.py` — retains existing Build 0.7.0 schema and adds `pit_facts`, `pit_bars`, `replay_sessions`, `replay_snapshots` and `replay_steps`.
- `apps/api/app/main.py` — registers the Build 0.8.0 point-in-time/replay router and updates API metadata.
- `apps/api/app/services/agent_runtime.py` — allows agent start/finish/failure traces to use an injected logical replay clock; default live/research scans continue to use UTC wall time.
- `apps/api/app/services/orchestrator.py` — accepts a caller-supplied immutable bar snapshot and logical timestamp; regular scans keep their prior database-reading behaviour.
- `apps/dashboard/src/DataHub.tsx` — mounts point-in-time replay UI and updates its release label.
- `README.md`, `apps/api/README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_STATUS.md` — Build 0.8.0 user guidance, temporal model, API, limits and explicit boundaries.

### New named definitions

- `point_in_time.py`: `_dt`, `_canonical`, `_available`, `record_fact`, `list_facts_as_of`, `record_bar`, `import_bars_csv`, `read_bars_as_of`, `get_point_in_time_summary`, `import_tick_archive_range`.
- `historical_replay.py`: `_replay_times`, `run_historical_replay`, `list_replay_sessions`, `get_replay_session`, `list_replay_steps`.
- `point_in_time.py` API router: `point_in_time_summary`, `create_point_in_time_fact`, `point_in_time_facts`, `import_point_in_time_bars`, `import_point_in_time_tick_archive`, `point_in_time_bars`, `replay_run`, `replay_sessions`, `replay_session`, `replay_session_steps`.
- `point_in_time_schemas.py`: `PointInTimeFactCreate`, `ReplayRequest`.
- `PointInTimeReplayPanel.tsx`: `PointInTimeReplayPanel`, `refresh`, `uploadBars`, `importTickArchive`, `createFact`, `runReplay`.
- `apply-build-0.8.0.py`: `patch_once`, `main`.
- `test_point_in_time_replay.py`: `_iso`, `test_fact_revisions_only_appear_after_their_policy_availability`, `test_unknown_availability_is_not_in_public_or_source_reconstruction`, `test_pit_bar_is_hidden_until_both_bar_close_and_available_time`, `test_invalid_pit_csv_does_not_partially_import`, `test_historical_replay_runs_shared_agents_on_each_simulated_bar_close`, `test_fact_availability_between_candles_creates_its_own_replay_point`, `test_observed_policy_uses_actual_ingest_time_not_event_time`, `test_tick_archive_import_stores_mid_ohlc_and_separate_tick_count`.

### Behaviour and data-safety notes

Legacy `events` and `bars` rows are deliberately not migrated with guessed availability times. `observed_at` is assigned by Nexora at actual import/receipt time. Public replay requires `public_available_at`; source reconstruction requires explicit `source_available_at`; all bars must also have completed by `bar_close_time`. Multiple source archives require explicit source selection. Replay steps retain exact source IDs, snapshot hash, agent trace and simulated UTC time.

The temporal fact snapshot is recorded and visible to the run trace. A dedicated news/macro interpretation strategy/agent and external source connectors are explicitly deferred to Build 0.9.0. Build 0.8.0 is decision replay only and does not simulate fills or orders.


### Updated cumulative definition counts

- Python named function/method definitions: **203** (142 application, 48 tests/fixtures, 13 updater/tooling).
- TypeScript/TSX named function/component definitions: **32**.
- Total named definitions: **235**.


## Build 0.9.0 additions

### New files

- `apps/api/app/api/news_macro.py` — provider status, news sync, macro sync, calendar CSV import and recent fact endpoints.
- `apps/api/app/domain/news_macro_schemas.py` — validated GDELT/FRED request models.
- `apps/api/app/services/news_macro_connectors.py` — GDELT DOC and bounded GKG 2.1 ingestion, FRED/ALFRED, revision-safe fact ingestion, timestamped calendar CSV and provider sync auditing.
- `apps/api/app/services/news_macro_intelligence.py` — deterministic currency/pair relevance routing, heuristic impact tiers, categorical source/timestamp provenance assessment and replay-context summarization.
- `apps/dashboard/src/NewsMacroPanel.tsx` — Data Hub UI for news sync, macro import and recent fact review.
- `tests/test_news_macro_intelligence.py` — offline tests for currency routing, pair mapping, impact tier semantics, replay fact summaries and provider timestamp handling.
- `docs/BUILD_0.9.0_HANDOFF.txt` — complete release addendum.
- `docs/BUILD_0.9.0_INVENTORY_APPENDIX.md` — this inventory appendix.
- `docs/PROVIDER_SETUP_BUILD_0.9.0.md` — provider setup, API boundaries and data-use cautions.
- `scripts/apply-build-0.9.0.py` — idempotent API/UI wiring, additive sync audit schema, release metadata and handoff update.
- `scripts/import-gdelt-gkg.py` — explicit, bounded GDELT GKG daily archive importer with plan-only mode.
- `BUILD_0.9.0_FILE_MANIFEST.txt` — overlay file list, size and SHA-256.

### Existing files patched by updater

- `apps/api/app/core/database.py` — adds append-only `intelligence_sync_runs` audit table/index/triggers; does not alter historical fact/bar schemas.
- `apps/api/app/main.py` — registers the new API router and updates release metadata.
- `apps/api/app/services/orchestrator.py` — invokes `news_macro_intelligence` using facts in the already-created historical point-in-time snapshot, or server-observed facts for a current scan; passes symbol-scoped context to agent trace and records it with the decision. Existing strategy and risk functions are unchanged.
- `apps/dashboard/src/DataHub.tsx` — mounts the news/macro panel.
- `apps/api/app/api/routes.py` — updates health/checkpoint release metadata.
- `pyproject.toml` — updates package version if present.
- `.env.example` — adds an empty optional `NEXORA_FRED_API_KEY` placeholder; the actual `.env` is never modified.
- `README.md`, `apps/api/README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_STATUS.md` — append Build 0.9.0 guidance.
- `Everything about project/Everythign about Project.txt` — updates the authoritative master handoff version/status and appends the release record.
- `docs/FILE_AND_FUNCTION_INVENTORY.md` — appends the Build 0.9.0 source/function inventory.

### Operational boundaries

- No `.env`, `.data`, raw data, API key, broker credentials, caches, virtual environments or build output is included.
- `httpx` is already present in baseline requirements; no new dependency is introduced.
- GDELT DOC/FRED are contacted only by explicit UI/API actions. GDELT GKG daily archive downloads occur only when its CLI script is run without `--plan-only`. No startup network calls or scheduled downloads are added.
- GDELT `seendate` is treated as source first-seen time, not verified publisher publication time.
- FRED/ALFRED day-level vintage timestamps are conservatively mapped to UTC end-of-day for source-time replay.
- Unverified availability is not promoted into public-information replay. GKG `V2.1DATE` supplies source-reported `published_at`/`public_available_at` when present; the GDELT record-batch timestamp is retained as provenance only and is not treated as source availability. `event_time` is a publication-time proxy, not the real-world event occurrence time.
- News/macro relevance is context-only; no directional prediction, signal override or automatic order is created.

## Build 0.9.0 Fix 1 additions

### Updated implementation

- `apps/api/app/services/orchestrator.py` — restores the complete Build 0.8.0 shared orchestration path and attaches point-in-time-safe news/macro context to the root, per-symbol agent, candidate and decision traces.
- `scripts/apply-build-0.9.0.py` — validates the complete orchestrator integration instead of using an ambiguous partial string replacement that could target the wrong dictionary.

### Added regression tests

- `test_live_scan_runs_news_macro_agent_without_breaking_the_shared_pipeline` — confirms normal scans initialize current observed news/macro context and still complete without orders.
- `test_historical_news_macro_agent_uses_only_facts_available_in_each_snapshot` — confirms historical replay excludes a future fact and exposes it only at its point-in-time availability instant.

### Safety boundary

News/macro routing remains deterministic, context-only triage. It does not infer trade direction or change strategy/risk decisions. Historical replay is fail-closed and receives no present-day fallback facts.

NEXORA_BUILD_1_0_0_MT5_READ_ONLY_QUOTE_BRIDGE

# Build 1.0.0 inventory appendix

New files:

- `apps/api/app/providers/mt5_live.py` — lazy, read-only MT5 terminal provider. Named methods: `_module`, `connect`, `_get`, `snapshot`, `disconnect`.
- `apps/api/app/services/live_market_data.py` — configuration gates, connection lifecycle, append-only quote snapshot persistence and retrieval. Named functions/methods: `_utc_now`, `LiveMarketDataService.__init__`, `_ensure_schema`, `_guard_configuration`, `connect`, `capture_snapshot`, `disconnect`, `status`, `history`, `reset_for_tests`.
- `apps/api/app/api/live_market.py` — read-only live-market status, connect, snapshot, disconnect and history routes. Named functions: `status`, `connect`, `snapshot`, `disconnect`, `snapshots`.
- `apps/dashboard/src/LiveMarketPanel.tsx` — Data Hub panel for explicit connection/snapshot controls and seven-pair quote display. Named helpers/components: `formatPrice`, `formatTime`, `LiveMarketPanel`.
- `tests/test_live_market_data.py` — fake-provider and fake-terminal regression tests.
- `requirements-mt5.txt` — optional Windows-only MetaTrader5 wheel; it is not part of the standard offline/CI requirements.
- `docs/BUILD_1.0.0_HANDOFF.txt` — scope, setup, API, constraints and validation boundary.

- `scripts/apply-build-1.0.0.py` — named functions: `write_text`, `patch_once`, `append_once`, `patch_config`, `patch_main`, `patch_dashboard`, `patch_env_example`, `patch_provider_matrix`, `patch_project_docs`, `patch_master_handoff`, `validate_target_layout`, `main` (12).

Named-definition counts added by this overlay: provider methods 5; service functions/methods 10; API route functions 5; dashboard named helpers/components 3; test functions 5 plus fixture `fake_mt5_bridge`; updater functions 12. These counts exclude anonymous callbacks and imported library methods.

This is an appendix for Build 1.0.0. The existing full inventory remains authoritative for earlier builds. Generated Python/TypeScript caches and runtime data are excluded from the source overlay.

NEXORA_BUILD_1_0_1_MT5_SERVER_TIMESTAMP_CORRECTION

NEXORA BUILD 1.0.1 FILE / FUNCTION INVENTORY APPENDIX
====================================================

Release change set: 13 overlay files, including 6 runtime/source files,
1 updater, 3 release documentation files and 3 root metadata/manifest files.
The updater also appends this appendix to the existing complete inventory and
master handoff without replacing their historical content.

Changed runtime/source files
----------------------------
1. apps/api/app/core/config.py
   - MT5_SERVER_UTC_OFFSET_HOURS: parses and bounds the signed server offset.
   - Existing MT5 enablement, terms, terminal path, age and symbol settings are retained.
2. apps/api/app/providers/mt5_live.py
   - MetaTrader5QuoteProvider.__init__: validates and stores the configured offset.
   - MetaTrader5QuoteProvider._module: loads the optional Windows MT5 package.
   - MetaTrader5QuoteProvider.connect: initializes terminal and records non-account metadata.
   - MetaTrader5QuoteProvider._get: reads mapping/object fields.
   - MetaTrader5QuoteProvider._finite_float: rejects non-finite numeric values.
   - MetaTrader5QuoteProvider.snapshot: preserves raw timestamp, corrects UTC timestamp,
     computes age and validates the seven broker quotes.
   - MetaTrader5QuoteProvider.disconnect: closes the terminal bridge.
3. apps/api/app/services/live_market_data.py
   - _utc_now: returns a timezone-aware UTC timestamp.
   - LiveMarketDataService.__init__: initializes provider/session state and lock.
   - LiveMarketDataService._ensure_schema: creates schema and performs additive column migration.
   - LiveMarketDataService._guard_configuration: enforces explicit opt-in and data-terms gates.
   - LiveMarketDataService.connect: creates the provider with the configured server offset.
   - LiveMarketDataService.capture_snapshot: persists corrected and raw timestamp provenance.
   - LiveMarketDataService.disconnect: closes the provider and clears session state.
   - LiveMarketDataService.status: returns connection state and latest quote rows.
   - LiveMarketDataService.history: returns bounded append-only quote history.
   - LiveMarketDataService.reset_for_tests: resets test state.
4. apps/api/app/main.py
   - API metadata/root release version advanced to 1.0.1; routers remain unchanged.
5. apps/dashboard/src/LiveMarketPanel.tsx
   - formatPrice, formatTime, formatUtcTime and formatUtcOffset display quote data and configured offset; UTC quote labels now display actual UTC, while session times remain local.
   - LiveMarketPanel displays UTC correction and the corrected UTC quote time.
6. tests/test_live_market_data.py
   - Existing read-only and append-only coverage retained.
   - Added correction/provenance, fractional-offset and invalid-offset tests.

New configuration
-----------------
NEXORA_MT5_SERVER_UTC_OFFSET_HOURS defaults to 0 and accepts -14..+14,
including fractional hours. The updater adds value 2 to the local .env only
when the setting is absent, based on the observed MetaQuotes-Demo offset.

Compatibility
-------------
Existing quote records are not updated. The SQLite migration only adds the
source_event_ts_ms and server_utc_offset_seconds columns. The existing
append-only triggers remain in place. The raw MT5 timestamp is also retained
in payload_json for each new snapshot.

Tests added
-----------
- UTC+2 correction converts a simulated raw future timestamp into UTC.
- Raw source timestamp remains unchanged for audit.
- Corrected event age and VALID classification are checked.
- Fractional offsets are supported.
- NaN and offsets outside the supported range are rejected.
- Existing fake-provider connect/snapshot/history and append-only tests remain.

Runtime safety
--------------
No order or position methods are introduced. LIVE_TRADING_ENABLED remains
hard-disabled. No .data database file or snapshot is packaged in this ZIP.

NEXORA_BUILD_1_1_0_TO_1_3_0_LIVE_RESEARCH_STACK

NEXORA BUILDS 1.1.0–1.3.0 FILE / FUNCTION INVENTORY
==================================================

Combined overlay contents (runtime additions and integration updates)
--------------------------------------------------------------------
Modified runtime files:
1. apps/api/app/providers/mt5_live.py
2. apps/api/app/services/live_market_data.py
3. apps/api/app/core/config.py (updated by updater)
4. apps/api/app/main.py (updated by updater)
5. apps/dashboard/src/DataHub.tsx (updated by updater)

New runtime files:
6. apps/api/app/services/live_tick_recorder.py
7. apps/api/app/services/live_tick_bars.py
8. apps/api/app/services/live_paper.py
9. apps/api/app/api/live_research.py
10. apps/dashboard/src/LiveRecorderPanel.tsx
11. apps/dashboard/src/LivePaperPanel.tsx
12. tests/test_live_research.py
13. scripts/apply-build-1.3.0.py

Release documentation:
14. docs/BUILD_1.1.0_HANDOFF.txt
15. docs/BUILD_1.2.0_HANDOFF.txt
16. docs/BUILD_1.3.0_HANDOFF.txt
17. docs/BUILD_1.1_TO_1.3.0_INVENTORY.txt
18. docs/PROVIDER_SETUP_BUILDS_1.1_TO_1.3.md
19. NEXORA-BUILD-1.1-1.3.0-FILE-MANIFEST.txt

Existing documentation/metadata updated by updater:
- .env.example
- README.md
- apps/api/README.md
- pyproject.toml
- docs/ARCHITECTURE.md
- docs/IMPLEMENTATION_STATUS.md
- docs/FILE_AND_FUNCTION_INVENTORY.md
- Everything about project/Everythign about Project.txt

Function and method inventory
-----------------------------
apps/api/app/providers/mt5_live.py
- MetaTrader5QuoteProvider.__init__: validates provider options, symbol map and server UTC offset.
- MetaTrader5QuoteProvider._module: lazy-loads the optional Windows MetaTrader5 package.
- MetaTrader5QuoteProvider.connect: initializes the local terminal and stores non-account metadata only.
- MetaTrader5QuoteProvider._get: reads dict, structured NumPy record or object fields.
- MetaTrader5QuoteProvider._finite_float: converts only finite numeric values.
- MetaTrader5QuoteProvider._timestamp_fields: preserves source time and computes normalized UTC time.
- MetaTrader5QuoteProvider.snapshot: reads and validates the seven latest bid/ask quotes.
- MetaTrader5QuoteProvider.read_ticks_from: requests a bounded UTC-cursor tick batch and normalizes each tick.
- MetaTrader5QuoteProvider.disconnect: shuts down the local terminal session.

apps/api/app/services/live_market_data.py
- _utc_now: produces an aware UTC ISO timestamp.
- LiveMarketDataService.__init__: initializes provider/session state and synchronization lock.
- LiveMarketDataService._ensure_schema: creates quote snapshot table and additive Build 1.0.1 columns.
- LiveMarketDataService._guard_configuration: enforces adapter opt-in and data-use acknowledgement.
- LiveMarketDataService.connect: connects to MT5 without passing account credentials.
- LiveMarketDataService.capture_snapshot: stores append-only broker quote snapshots.
- LiveMarketDataService.read_ticks_from: serializes access to the connected provider's bounded tick API.
- LiveMarketDataService.disconnect: stops the recorder before closing the terminal bridge.
- LiveMarketDataService.status: reports configuration, connection and latest quote state.
- LiveMarketDataService.history: retrieves bounded quote snapshot history.
- LiveMarketDataService.reset_for_tests: resets service state for test fixtures.

apps/api/app/services/live_tick_recorder.py
- _utc_now: creates the recorder observation timestamp.
- _hash_tick: generates a deterministic SHA-256 tick identity for duplicate suppression.
- LiveTickRecorder.__init__: initializes worker lifecycle state and locks.
- LiveTickRecorder._ensure_schema: creates append-only tick storage and mutable poll-state tables.
- LiveTickRecorder.start: validates MT5 connection and starts the manually requested polling worker.
- LiveTickRecorder.stop: signals and joins the worker without discarding saved data.
- LiveTickRecorder._run: repeatedly polls at the configured interval until stopped and aggregates cycle-level/per-symbol errors.
- LiveTickRecorder._record_cycle_error: persists per-symbol polling errors.
- LiveTickRecorder.poll_once: retrieves bounded batches, overlap-deduplicates and persists ticks; periodically requests a 1m bar build.
- LiveTickRecorder.status: reports running state, counts, last tick/poll, FRESH/STALE/NO_DATA state and per-symbol errors.

apps/api/app/services/live_tick_bars.py
- _iso: converts an epoch-millisecond value to UTC ISO format.
- LiveTickBarService._ensure_schema: creates append-only live bar revision storage.
- LiveTickBarService.build_bars: builds complete UTC-aligned midpoint and bid/ask OHLC bars and appends revisions on changed content.
- LiveTickBarService.list_bars: returns the latest revision per symbol/timeframe/bucket.

apps/api/app/services/live_paper.py
- _now: gets an aware UTC datetime.
- _iso: formats the current or supplied datetime.
- _ensure_schema: creates simulated orders, positions and append-only fill events.
- _current_source: reads active MT5 provider identity before a SQLite transaction to preserve lock ordering.
- _quote: retrieves the latest valid fresh recorded quote from one source and validates age/price sides.
- create_live_paper_order: creates idempotent simulated entry fill using ask for LONG or bid for SHORT.
- close_live_paper_position: simulates exit using bid for LONG or ask for SHORT and calculates quote-currency P&L/costs.
- live_paper_state: returns bounded paper order, position and fill history.

apps/api/app/api/live_research.py
- BarBuildRequest: validates supported bar timeframe and bounded lookback.
- PaperOrderRequest: validates paper entry side, base-unit size, cost assumptions and idempotency key.
- PaperCloseRequest: validates exit cost assumptions and idempotency key.
- recorder_status: returns recorder health and per-symbol progress.
- recorder_start: starts manual tick polling.
- recorder_stop: stops polling while retaining stored ticks.
- build_live_bars: requests completed quote-bar aggregation.
- get_live_bars: returns latest bar revisions.
- create_paper_order: exposes simulated entry only.
- close_paper_position: exposes simulated close only.
- get_paper_state: returns the simulated-only ledger.

apps/dashboard/src/LiveRecorderPanel.tsx
- LiveRecorderPanel: displays recorder state, controls start/stop, refreshes status, requests higher-timeframe bar builds and displays completed bars.
- refresh (component callback): loads recorder status and bars.
- control (component callback): starts/stops the recorder.
- buildBars (component callback): requests selected completed-bar aggregation.

apps/dashboard/src/LivePaperPanel.tsx
- LivePaperPanel: exposes explicit simulated-only entry/exit controls and paper state.
- refresh (component callback): loads paper positions, orders and fills.
- openPosition (component callback): sends user-entered paper entry parameters with a unique idempotency key.
- closePosition (component callback): prompts for exit slippage/commission and simulates the close.

scripts/apply-build-1.3.0.py
- write_text: writes normalized UTF-8 text.
- replace_once: performs an exact one-anchor text patch.
- append_once: appends a marked documentation/config block once.
- patch_config: adds validated recorder polling settings.
- patch_main: wires the API router, stops the recorder and releases the MT5 bridge during API shutdown; advances release metadata.
- patch_dashboard: wires recorder/paper panels into Data Hub.
- patch_metadata: updates .env.example, README, API README and pyproject version.
- patch_master: advances the existing master handoff and appends the release inventory.
- validate_layout: verifies expected existing project paths.
- main: applies patches, syntax-compiles release modules and verifies router/panel wiring.

Automated release test functions
---------------------------------
- test_recorder_persists_ticks_and_deduplicates
- test_recorder_watermarks_are_scoped_to_broker_source
- test_live_bars_are_completed_midpoint_ohlc_and_append_only
- test_live_bars_do_not_blend_different_brokers
- test_live_paper_entry_and_exit_use_correct_quote_sides
- test_paper_entry_prefers_currently_connected_broker_source
- test_paper_slippage_and_commission_are_applied_adversely
- test_paper_order_idempotency_and_quote_staleness
- test_mt5_tick_history_reader_uses_utc_cursor_and_preserves_raw_time
- test_recorder_and_paper_routes_are_wired

Database tables introduced by the new services
-----------------------------------------------
- live_ticks: append-only raw/normalized tick records, unique by provider/broker/symbol/tick hash.
- live_tick_recorder_state: source-scoped poll watermarks and health state keyed by provider/broker/symbol.
- live_tick_bars: append-only completed bar revisions, independently keyed per provider/broker/symbol/timeframe/bucket.
- live_paper_orders: idempotent simulated entry orders with quote-source attribution.
- live_paper_positions: current open/closed paper position projection, bound to the entry quote source.
- live_paper_fills: append-only paper entry/exit audit fills with quote-source attribution.

No existing tables are dropped or rewritten. The overlay/updater does not
include, delete or modify .data, .env, .venv, node_modules or historical data.

NEXORA_BUILDS_1_4_TO_1_8_LIVE_INTELLIGENCE_STACK

NEXORA BUILDS 1.4.0–1.8.0 — FILE AND FUNCTION INVENTORY
=======================================================

Release range: 1.4.0 through 1.8.0
Base source revision: 5ee13cd97c0c43a4bfd616697040e84d5d190156
Scope: live quote-paper integration and read-only Forex research intelligence.

OVERLAY FILES
-------------
New:
- apps/api/app/services/live_intelligence.py
- apps/dashboard/src/LiveIntelligencePanel.tsx
- tests/test_live_intelligence.py
- docs/BUILD_1.4.0_HANDOFF.txt
- docs/BUILD_1.5.0_HANDOFF.txt
- docs/BUILD_1.6.0_HANDOFF.txt
- docs/BUILD_1.7.0_HANDOFF.txt
- docs/BUILD_1.8.0_HANDOFF.txt
- docs/BUILD_1.4_TO_1.8.0_INVENTORY.txt
- scripts/apply-build-1.4-to-1.8.py
- README-BUILDS-1.4-1.8-APPLY.txt
- NEXORA-BUILD-1.4-1.8.0-FILE-MANIFEST.txt

Replaced in overlay:
- apps/api/app/api/live_research.py
- apps/dashboard/src/LivePaperPanel.tsx

Patched by the apply script in the user's existing root:
- apps/api/app/services/live_paper.py
- apps/dashboard/src/App.tsx
- apps/dashboard/src/DataHub.tsx
- apps/dashboard/src/LiveRecorderPanel.tsx
- apps/api/app/main.py
- pyproject.toml
- README.md (release line and release addendum)
- apps/api/README.md (API endpoint and safety addendum)
- docs/ARCHITECTURE.md (live research data-flow addendum)
- docs/IMPLEMENTATION_STATUS.md (implemented vs not-implemented scope)
- docs/SAFETY_AND_LIMITS.md (active-source paper-fill limits)
- docs/FILE_AND_FUNCTION_INVENTORY.md (release appendix and recalculated counts)
- Everything about project/Everythign about Project.txt (same master document,
  version advanced and release/inventory addendum plus project-wide counts)

Backend functions and methods
-----------------------------
apps/api/app/services/live_intelligence.py
- _finite(value): returns a finite float or None for invalid/missing input.
- _mean(values): calculates an arithmetic mean for a non-empty sequence.
- _std(values): calculates population standard deviation for at least two values.
- _ema(values, period): calculates an exponential moving average.
- _rsi(values, period=14): calculates Wilder RSI with warm-up validation.
- _atr(bars, period=14): calculates Wilder-smoothed average true range.
- compute_live_features(source_bars): validates/sorts completed bars and
  calculates EMA, RSI, ATR, return, realised-volatility, efficiency and spread
  features with a 50-bar minimum warm-up.
- classify_live_regime(source_bars, features): produces deterministic trend,
  range, volatility, transitional or insufficient-data labels with reasons.
- generate_strategy_candidates(symbol, timeframe, bars, features, regime):
  creates trend continuation, range mean-reversion and prior-range breakout
  candidates. It does not create orders.
- LiveIntelligenceService._active_source(): reads active MT5 provider/broker
  identity under the existing terminal lock.
- LiveIntelligenceService.paper_readiness(symbol): returns active-adapter,
  recorder, quote validity/freshness and paper-fill readiness diagnostics.
- LiveIntelligenceService.snapshot(timeframe): reads source-scoped completed
  bars and ticks, computes features/regimes/candidates across seven pairs and
  ranks candidates by transparent rule strength.

apps/api/app/api/live_research.py
- BarBuildRequest: validates supported bar timeframe and bounded lookback.
- PaperOrderRequest: validates side, quantity, costs and idempotency key.
- PaperCloseRequest: validates exit costs and idempotency key.
- recorder_status / recorder_start / recorder_stop: recorder API controls.
- build_live_bars / get_live_bars: completed live-bar API controls.
- paper_readiness: returns explicit readiness for one selected pair.
- create_paper_order / close_paper_position / get_paper_state: simulated fill
  and ledger API controls.
- intelligence_snapshot: returns read-only per-pair intelligence snapshot.

Dashboard components
--------------------
- LivePaperPanel: refreshes paper state and pair readiness, displays active
  MT5 source, recorder state and bid/ask; only enables entry when readiness is
  true; records/refreshes simulated entry/exit history.
- LiveIntelligencePanel: selects timeframe, refreshes per-pair features and
  regimes, displays strategy candidates and their rank/reasons.
- App.tsx renderLivePaper: composes the actual MT5, recorder, paper and
  intelligence panels instead of the stale pre-integration lock screen.
- DataHub.tsx: adds the new intelligence panel to the existing Data Hub.
- LiveRecorderPanel timeText: formats recorder/bar event times explicitly in
  UTC instead of browser-local time.

Automated test functions added
------------------------------
tests/test_live_intelligence.py
- test_live_features_are_finite_and_warm_up_before_50_bars
- test_regime_classifier_identifies_persistent_directional_move
- test_regime_classifier_abstains_with_insufficient_data
- test_strategy_candidates_are_research_only_and_not_execution_instructions
- test_breakout_reference_excludes_current_completed_bar
- test_live_readiness_and_snapshot_routes_report_actual_disconnected_state

Safety and data guarantees
--------------------------
- Live paper orders continue to use recorded MT5 quote bid/ask sides.
- New entry fills require the currently active MT5 adapter. New close fills
  require the same active provider and broker identity as the entry.
- Previously recorded idempotent fills can be replayed without a new fill.
- Feature, regime, strategy and ranking endpoints are read-only.
- Research candidates are not connected to paper order endpoints.
- No live broker order function was added; LIVE_TRADING_ENABLED remains false.
- Only completed recorded MT5 quote bars feed this intelligence panel. The
  bundled synthetic demo dataset is not a live source and is not used here.
- MT5 tick-history polling is not guaranteed lossless streaming. No claim of
  trading profitability, strategy validity or live-trading readiness is made.

NEXORA_BUILD_1_8_0_RECALCULATED_COUNTS

PROJECT-WIDE INVENTORY TOTALS — REGENERATED BY BUILD 1.8.0 APPLY SCRIPT
----------------------------------------------------------------------
Project code/documentation files scanned (runtime data, environments, caches and build output excluded): 185
Python source files scanned: 82
Python named function/method definitions (including nested/test/tooling definitions): 477
TypeScript/TSX files scanned: 13
TypeScript/TSX named function/component declarations (function + named arrow declarations): 63
Scan roots: the complete project folder, excluding .git, .venv, .data, node_modules, caches, dist and build.

<!-- NEXORA_BUILDS_1_9_TO_2_2 -->
## Builds 1.9.0–2.2.0 inventory appendix

New service modules:
- `apps/api/app/services/data_operations.py`: `_safe_data_path`, `_file_sizes`, `_bytes_at`, `_archive_rows`, `get_data_operations_summary`, `plan_tick_download`, `import_tick_archive_batch_to_pit`.
- `apps/api/app/services/tick_cost_sensitivity.py`: `run_tick_cost_sensitivity`.
- `apps/api/app/services/walk_forward.py`: `_segment_metrics`, `run_walk_forward_validation`, `list_walk_forward_runs`.

New API modules:
- `apps/api/app/api/data_operations.py`: `PitArchiveBatchRequest`, `data_operations_summary`, `historical_download_plan`, `import_local_tick_bars_to_pit`.
- `apps/api/app/api/research_validation.py`: `ValidationRequest`, `WalkForwardRequest`, `cost_sensitivity`, `walk_forward`, `walk_forward_runs`.

New dashboard panels:
- `DataOperationsPanel.tsx`: local storage categories, pair-level archive measurements, dry-run download estimates and local PIT batch import.
- `ResearchValidationPanel.tsx`: tick-bar commission/slippage sensitivity and chronological walk-forward results.

Existing files extended by the updater: `apps/api/app/main.py`, `apps/api/app/services/tick_research.py`, `apps/dashboard/src/DataHub.tsx`, root/API documentation and the master project TXT.

Tests added: `tests/test_data_operations.py`, `tests/test_research_validation.py`.

## Builds 2.3.0–2.4.0 inventory appendix

- `apps/api/app/services/portfolio_risk.py`: `_open_positions`, `portfolio_risk_snapshot`, `evaluate_paper_entry`.
- `apps/api/app/api/portfolio_risk.py`: `PaperRiskPreflightRequest`, `portfolio_risk`, `paper_preflight`.
- `apps/dashboard/src/PortfolioRiskPanel.tsx`: read-only live-paper portfolio concentration display.
- `tests/test_portfolio_risk.py`: initial policy contract check.
- `apps/api/app/services/live_paper.py`: new entries invoke the governor within the existing order transaction before quote-side simulated fill creation.
- `apps/api/app/main.py` and `apps/dashboard/src/DataHub.tsx`: register the new router and panel.
NEXORA_BUILDS_2_3_TO_2_4

## Build 2.5.0 inventory appendix

- `apps/api/app/services/paper_risk_sizing.py`: `calculate_size_from_prices` (pure stop-distance sizing); `_active_source`; `_fresh_quote`; `calculate_live_paper_size` (fresh source quote, USD conversion and concentration preflight).
- `apps/api/app/api/portfolio_risk.py`: `PaperPositionSizeRequest`, `paper_position_size`; adds `POST /api/risk/size`.
- `apps/dashboard/src/LivePaperPanel.tsx`: USD-equity/risk/stop-reference inputs, live-quote size request, preflight status and approved quantity handoff to the existing paper form.
- `tests/test_paper_risk_sizing.py`: USD and JPY conversion math, stop-side validation, risk ceiling and non-finite input tests.
- `tests/test_paper_risk_sizing_api.py`: endpoint contract and request validation tests.
- `apps/api/app/main.py`, `pyproject.toml`, root/API README, implementation/safety docs and the master project TXT: release metadata and scope documentation.

NEXORA_BUILD_2_5_0_LIVE_PAPER_RISK_SIZING

## Builds 2.6.0–2.8.0 inventory appendix

- `apps/api/app/services/paper_protection.py`: `ensure_protection_schema`, `_finite_optional`, `protection_trigger`, `list_protections`, `set_protection`, `check_and_execute_protection`.
- `apps/api/app/services/paper_circuit_breakers.py`: `ensure_circuit_schema`, `calculate_realized_risk_metrics`, `record_realized_close`, `evaluate_paper_circuit_breakers`, `configure_paper_circuit_breakers`, `get_paper_circuit_breaker_snapshot`.
- `apps/api/app/services/paper_currency_exposure.py`: `calculate_currency_exposure_units`, `_usd_conversion`, `currency_exposure_snapshot`.
- `apps/api/app/api/paper_protection.py`: protection list/set/check routes and request schemas.
- `apps/api/app/api/paper_circuit_breakers.py`: policy status/configure routes and request schema.
- `apps/api/app/api/paper_currency_exposure.py`: read-only exposure route.
- `apps/dashboard/src/PaperProtectionPanel.tsx`: user-managed paper protective levels and explicit trigger checks.
- `apps/dashboard/src/PaperCircuitBreakerPanel.tsx`: operator-configured realized daily-loss and drawdown limits.
- `apps/dashboard/src/PaperCurrencyExposurePanel.tsx`: active-broker currency exposure report.
- `apps/api/app/services/live_paper.py`: records close-time USD-converted realized P&L in the exit transaction.
- `apps/api/app/services/portfolio_risk.py`: enforces enabled circuit breakers alongside existing concentration limits.
- `apps/api/app/main.py` and `apps/dashboard/src/DataHub.tsx`: register API routers and dashboard panels.
- Tests: `test_paper_protection.py`, `test_paper_circuit_breakers.py`, `test_paper_currency_exposure.py`, and `test_paper_risk_controls_api.py`.

NEXORA_BUILDS_2_6_TO_2_8

## Builds 2.9.0–3.1.0 inventory appendix

- `apps/api/app/services/paper_protection_monitor.py`: `_validate_cost`, `check_all_protections`, `PaperProtectionMonitor`, `status`, `start`, `_run`, `stop`; serializes batch checks and manages the explicit process-local worker.
- `apps/api/app/api/paper_protection_monitor.py`: `ProtectionSweepRequest`, `ProtectionMonitorStartRequest`, `check_all`, `monitor_status`, `monitor_start`, `monitor_stop`.
- `apps/dashboard/src/PaperProtectionMonitorPanel.tsx`: batch check controls, explicit monitor start/stop, polling interval and exit-cost inputs, run/trigger/error counters and health display.
- `apps/api/app/main.py`: registers the monitor API router and advances the release metadata.
- `apps/api/app/services/live_market_data.py`: stops the paper protection monitor before closing the active MT5 adapter.
- `apps/dashboard/src/DataHub.tsx`: renders the monitor panel.
- `apps/dashboard/src/PaperProtectionPanel.tsx`: clarifies that single-position checks remain manual while the optional monitor is separately armed.
- `tests/test_paper_protection_monitor.py`: batch filtering, per-position failure isolation, input limits and default-off monitor behaviour.
- `tests/test_paper_protection_monitor_api.py`: route and request-validation checks.
NEXORA_BUILDS_2_9_TO_3_1

## Builds 3.2.0–3.4.0 inventory appendix

- `apps/api/app/services/paper_risk_reliability.py`: `ensure_reliability_schema`, `inspect_quote_reliability`, `record_quote_reliability_audit`, `list_quote_reliability_audits`; rejects non-finite quote-age thresholds.
- `apps/api/app/services/paper_protection_monitor.py`: fail-closed `PAUSED_ERROR` state on sweep/worker errors; manual review and rearm only.
- `apps/dashboard/src/PaperProtectionMonitorPanel.tsx`: PAUSED / REVIEW REQUIRED status and manual recovery guidance.
- `apps/api/app/api/paper_risk_reliability.py`: quote reliability snapshot, append-only audit and audit-history routes.
- `apps/api/app/services/contract_margin.py`: `_positive`, `calculate_contract_margin`; offline lot-step normalization, notional and margin calculation.
- `apps/api/app/api/contract_margin.py`: `ContractMarginRequest` and `contract_margin` route.
- `apps/api/app/services/historical_risk_controls.py`: `_finite`, `_bar_day`, `simulate_historical_symbol_with_risk`; OHLC protective exits, risk-budget sizing and realized circuit-breaker entry blocks.
- `apps/dashboard/src/PaperQuoteReliabilityPanel.tsx`: quote quality inspection and audit history.
- `apps/dashboard/src/ContractMarginPanel.tsx`: manually parameterized contract/margin estimate UI.
- `apps/dashboard/src/DataHub.tsx`: registers the new Data Hub panels.
- `apps/dashboard/src/App.tsx`: opt-in risk controls and result summary for Historical Paper.
- `apps/api/app/main.py`, `apps/api/app/domain/schemas.py`, `apps/api/app/api/routes.py`, `apps/api/app/services/historical_paper.py`: API wiring and optional Historical Paper risk configuration.
- Tests: `test_paper_risk_reliability.py`, `test_contract_margin.py`, `test_historical_risk_controls.py`.

## Build 3.5.0 additions

- `apps/dashboard/src/TradingCockpit.tsx` — mode-aware read-only chart workspace; loads archived bars, source-filtered live quote bars, live research candidates, simulated ledger records and historical run summaries.
- `apps/dashboard/src/trading-cockpit.css` — responsive cockpit layout and SVG chart presentation.
- `apps/dashboard/src/App.tsx` — adds the Trading Cockpit page to Workspace navigation and passes the selected execution mode into the cockpit.

The cockpit reuses existing API routes; no backend service or database schema is added.

NEXORA_BUILD_3_5_0_TRADING_COCKPIT

## Build 3.6.0 dashboard changes

- `apps/dashboard/src/TradingCockpit.tsx` — seven-pair 1m monitor, candidate ordering, source-scoped data loading, five-timeframe selected-pair view and read-only quote/ledger sidebars.
- `apps/dashboard/src/trading-cockpit.css` — responsive pair-monitor cards, three-zone workstation and five-chart layout.
- `docs/PRODUCT_WORKSPACE_SPEC.md` — agreed product target, architecture, safety gates, current implementation boundary and future requirements.

No backend Python source, route, schema or dependency changes are part of this release.

NEXORA_BUILD_3_6_0_OPPORTUNITY_WORKSTATION

## Build 3.7.0 additions

- `apps/api/app/services/opportunity_journal.py` — append-only opportunity event schema, source-scoped candidate lifecycle capture, data-state transition capture, invalidation rules, history and status readers.
- `apps/api/app/api/opportunity_journal.py` — explicit capture, recent-event and status endpoints.
- `apps/dashboard/src/OpportunityJournalPanel.tsx` — operator-controlled 15-second capture and event-history display.
- `apps/dashboard/src/opportunity-journal.css` — responsive journal presentation.
- `apps/dashboard/src/App.tsx` — composes the journal into the Trading Cockpit.
- `tests/test_opportunity_journal.py` — source-scoped idempotency key, data-state transition and safe-invalidation helper tests.
- `apps/api/app/main.py` — registers the journal router and updates API release metadata.

The existing project-wide function/count figures at the top of this inventory were not regenerated by this overlay. Do not treat those older figures as Build 3.7.0 totals.

NEXORA_BUILD_3_7_0_OPPORTUNITY_JOURNAL

## Combined Builds 3.8.0–4.3.0 additions

- `apps/api/app/services/automation_store.py`: automation schema; default-OFF persisted settings; bounded validation (including whole-number controls); append-only automation events; idempotent candidate attempts; replay and forward-report persistence.
- `apps/api/app/services/strategy_council.py`: specialist evaluation, rule votes and candidate council snapshot.
- `apps/api/app/services/historical_trade_replay.py`: date/source validation, local archive coverage inspection, next-bar-open trade simulation, stop-first OHLC exits, per-trade ledger, per-pair equity/drawdown and saved replay reads.
- `apps/api/app/services/paper_automation.py`: explicit single-process worker, current-source verification, candidate idempotency, risk sizing/preflight, paper order creation, protection attachment, fail-closed pause and manual stop/reset.
- `apps/api/app/services/paper_recovery.py`: read-only local attempt/position/protection reconciliation.
- `apps/api/app/services/paper_forward_validation.py`: closed-paper-trade normalization, per-pair/aggregate diagnostic metrics and persisted assessment.
- `apps/api/app/api/automation_platform.py`: council, controls, worker, events, attempts, recovery, historical coverage/replay and forward-assessment endpoints.
- `apps/dashboard/src/AutomationCenterPanel.tsx` and `automation-center.css`: controls, council votes, worker/monitor status, recovery report, replay form/history and paper-forward evidence.
- `docs/NEXORA_3.8_TO_4.3_COMBINED_SPEC.md`: milestone scope, local history-data requirements, architecture and safety boundaries.

This release adds no Python or JavaScript third-party dependency. Run the combined focused tests listed in `README-BUILD-3.8-4.3-APPLY.txt`, then the complete project suite and dashboard production build.

<!-- NEXORA_BUILD_4_4_0_DATA_PIPELINE_INVENTORY -->
## Build 4.4.0 — Resumable historical data pipeline

New files:
- `apps/api/app/services/data_pipeline.py` — zero-network planning, bounded date chunking, safe PIT chunk sizing, storage preflight, serial orchestration of existing Dukascopy ingestion/tick-bar/PIT services, atomic per-run JSON reports. Named definitions: `_normalise_symbols`, `_normalise_timeframes`, `split_date_range`, `pit_chunk_days`, `_weekday_count`, `_storage_preflight`, `build_data_pipeline_plan`, `_write_run_report`, `run_data_pipeline`, nested `checkpoint` (10).
- `scripts/run-forex-data-pipeline.py` — all-pair defaults, historical date-range plan, explicit execute/download/PIT flags and progress output. Named definitions: `parse_date`, `build_parser`, `main` (3).
- `scripts/apply-build-4.4.0.py` — idempotent overlay validation and source/document patching. Named definitions: `patch_once`, `append_once`, `validate_overlay`, `main` (4).
- `tests/test_data_pipeline.py` — date-chunk, PIT safety-cap, plan, acknowledgement, local-run and orchestration tests. Named test definitions: 12.
- `docs/BUILD_4.4.0_DATA_PIPELINE.md` — design, run commands, provider rights, storage and acceptance limitations.
- `README-BUILD-4.4.0.txt` — concise apply/run quick-start.

Modified files:
- `apps/api/app/domain/instruments.py` — adds the canonical 30m intraday timeframe.
- `apps/api/app/services/tick_bars.py` — adds UTC 30m tick-bar aggregation.
- `apps/api/app/api/data_operations.py` — allows 30m PIT import requests.
- `apps/api/app/api/tick_research.py` — exposes 30m in tick research endpoints/backtest schema.
- `apps/api/app/main.py` — release version 4.4.0.
- `README.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/FILE_AND_FUNCTION_INVENTORY.md`, and this master TXT — Build 4.4.0 documentation.

The pipeline composes existing services rather than reimplementing the downloader/normalizer. The all-range command chunks work at 31 days or fewer; 1m PIT import is further divided into six-day batches to stay below the existing 10,000-bar-per-pair ceiling. New runtime manifests are written under `.data/pipeline_runs/` and are excluded from Git/ZIPs.

Limitations retained: Dukascopy remains AWS S3 Requester Pays and disabled unless both local gates and CLI acknowledgements are supplied; every download requires an explicit local-storage-risk acknowledgement and is blocked when the sampled raw+Parquet estimate reaches 95% of free disk space; missing weekend/holiday objects are reported rather than fabricated. Optional PIT preparation imports mid-OHLC only with reconstructed source availability, not historical Nexora observation. This milestone does not yet connect Build 4.0 Historical-Paper trade execution to PIT quote-side bars, does not train models, and does not change Live-Paper or Live-Real execution. Real execution remains hard-disabled.

<!-- NEXORA_BUILD_4_5_0_DATA_QUALITY_INVENTORY -->
## Build 4.5.0 — Historical data quality gate

New files:
- `apps/api/app/services/data_quality.py` — read-only daily tick and tick-bar integrity audit using SQLite mode=ro; safe path containment; optional SHA-256 checks; Parquet schema, row-count, metadata, UTC bucket, quote OHLC and manifest reconciliation; orphaned bars and weekend/missing/NO_DATA/NO_TICKS/FAILED distinction. Named definitions: `_normalise_symbols`, `_normalise_timeframes`, `_safe_data_path`, `_day_start_ms`, `_missing_day_kind`, `_error`, `_valid_sha256`, `_inspect_tick_parquet`, `_inspect_bar_parquet`, `audit_historical_tick_archive` (10).
- `scripts/audit-forex-data-quality.py` — bounded command-line audit for selected pairs, dates and timeframes; checksums enabled by default. Named definitions: `parse_date`, `build_parser`, `main` (3).
- `scripts/apply-build-4.5.0.py` — idempotent overlay checks and route/version/document patching. Named definitions: `patch_once`, `append_once`, `validate_overlay`, `main` (4).
- `tests/test_data_quality.py` — scope validation, weekday/weekend classification, failed manifests, a complete Parquet+bar audit and checksum mismatch regression tests.
- `docs/BUILD_4.5.0_DATA_QUALITY.md` and `README-BUILD-4.5.0.txt` — usage, semantics and acceptance limitations.

Modified files:
- `apps/api/app/api/data_operations.py` — adds read-only `GET /api/data-ops/quality`.
- `apps/api/app/main.py`, `pyproject.toml`, `README.md`, `docs/IMPLEMENTATION_STATUS.md`, this inventory and the project master TXT — release metadata and implementation records.

No database schema, provider settings, download permissions, strategy behavior, paper automation, broker connection or real execution setting is changed. The audit uses bounded Parquet batches and processes up to 31 calendar days per invocation.
