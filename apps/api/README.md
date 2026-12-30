# Nexora Forex API

Run from the project root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive API schema: `http://127.0.0.1:8000/docs`. The local SQLite archive is stored under `.data/` by default. The API accepts only the seven configured Forex major pairs in the active instrument registry. Live providers and real order execution are not connected in Build 0.5.0.
