AGENTS = [
    {"id": "global_orchestrator", "name": "Forex Market Orchestrator", "parent": None, "status": "IMPLEMENTED", "description": "Coordinates the local Forex scan pipeline and records a complete decision trace."},
    {"id": "market_data_quality", "name": "Market Data Quality", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Checks imported Forex bar availability and validation; live feed freshness checks are not connected yet."},
    {"id": "forex_intelligence", "name": "Forex Intelligence", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Researches the seven configured major pairs and computes a basic currency-strength proxy."},
    {"id": "currency_strength", "name": "Currency Strength Research", "parent": "forex_intelligence", "status": "PARTIAL", "description": "Computes a simple relative currency-strength estimate from available pair returns; not a trained model."},
    {"id": "pair_relationships", "name": "Pair Relationship Research", "parent": "forex_intelligence", "status": "PARTIAL", "description": "Computes rolling correlations from locally archived pair returns; regime-aware dependence is not implemented."},
    {"id": "session_intelligence", "name": "Forex Session Intelligence", "parent": "forex_intelligence", "status": "NOT_IMPLEMENTED", "description": "Planned broker-calendar-aware London, New York, Asia and overlap-session analysis."},
    {"id": "microstructure_intelligence", "name": "Forex Microstructure Intelligence", "parent": "forex_intelligence", "status": "NOT_IMPLEMENTED", "description": "Planned bid/ask tick, spread, quote-update and broker-provided market-book analysis."},
    {"id": "feature_engine", "name": "Feature Engine", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Computes EMA, RSI, ATR and recent return summaries from archived bars."},
    {"id": "regime_classifier", "name": "Market Regime Classifier", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Simple EMA trend label; no HMM or online change-point detection."},
    {"id": "strategy_pool", "name": "Forex Strategy Pool", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Generates transparent EMA-cross and RSI-extreme baseline candidates for registered Forex pairs."},
    {"id": "opportunity_competition", "name": "Opportunity Competition", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Ranks eligible candidates by expected net edge and confidence."},
    {"id": "portfolio_allocator", "name": "Currency Exposure Allocator", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Applies a simple paper-position count limit; currency-factor and portfolio optimisation are not implemented."},
    {"id": "risk_governor", "name": "Independent Risk Governor", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Applies deterministic eligibility gates; there is no ML/LLM override path."},
    {"id": "paper_execution", "name": "Paper Execution", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Creates simplified simulated paper fills and position records."},
    {"id": "market_memory", "name": "Market Memory & Event Archive", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Persists imported Forex bars, timestamped events, decisions, run traces and checkpoints."},
    {"id": "news_intelligence", "name": "Forex News & Macro Intelligence", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Manual event capture only; GDELT, official macro feeds, NLP and source verification are not connected."},
    {"id": "recovery_replay", "name": "Recovery & Replay", "parent": "global_orchestrator", "status": "PARTIAL", "description": "Stores watermarks/checkpoints and offers read-only event replay; provider gap-fill is not connected."},
    {"id": "backtester", "name": "Historical Forex Backtester", "parent": "global_orchestrator", "status": "IMPLEMENTED", "description": "Bar-based baseline simulation with configurable cost and slippage assumptions."},
    {"id": "research_lab", "name": "Autonomous Forex Research Laboratory", "parent": None, "status": "RESEARCH_ONLY", "description": "Experiment/model registry metadata only; isolated from execution."},
    {"id": "evolutionary_search", "name": "Evolutionary Strategy Search", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future Forex hypothesis and parameter evolution module."},
    {"id": "reinforcement_learning", "name": "Reinforcement Learning Trainer", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "No RL training code or GPU job runner in this release."},
    {"id": "meta_learning", "name": "Meta-Learning Router", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future research candidate; no model currently trained."},
    {"id": "adversarial_simulation", "name": "Adversarial Market Simulation", "parent": "research_lab", "status": "NOT_IMPLEMENTED", "description": "Future simulation work; no Forex market digital twin is included."},
    {"id": "live_execution", "name": "Live Execution Adapter", "parent": None, "status": "DISABLED", "description": "Intentionally absent. No live order endpoint or broker credentials are supported."},
]


def get_agent_catalogue():
    return [dict(item) for item in AGENTS]
