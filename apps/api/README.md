# Nexora API

Run from the project root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive API schema: `http://127.0.0.1:8000/docs`. The local SQLite archive and raw/Parquet research archives are stored under `.data/` by default. The API accepts only the seven configured Forex major pairs. Build 0.7.0 adds local tick-derived bid/ask/mid/spread bars and quote-side historical research endpoints. It does not connect to a live provider or place broker orders.
