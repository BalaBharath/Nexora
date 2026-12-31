# Nexora API

Run from the project root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive API schema: `http://127.0.0.1:8000/docs`. The local SQLite archive and raw/Parquet research archives are stored under `.data/` by default. The API accepts only the seven configured Forex major pairs.

Build 0.8.0 adds append-only point-in-time fact/bar archives and chronological replay through the shared research orchestrator. The API exposes strict public-information, Nexora-observed and source-timestamp reconstruction policies. It does not retroactively assign availability to legacy bars/events, connect to a live provider or place broker orders.
