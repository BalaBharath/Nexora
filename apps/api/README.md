# API application

Run from repository root with `python -m uvicorn apps.api.app.main:app --reload --port 8000`. Interactive schema: `/docs`. The app writes its SQLite archive under `.data/` by default.
