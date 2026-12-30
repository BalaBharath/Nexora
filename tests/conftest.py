import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from apps.api.app.core import config
from apps.api.app.core.database import init_db
from apps.api.app.core import database
from apps.api.app.main import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(config,'DATA_DIR',tmp_path)
    monkeypatch.setattr(config,'DB_PATH',tmp_path/'test.sqlite3')
    monkeypatch.setattr(database,'DATA_DIR',tmp_path)
    monkeypatch.setattr(database,'DB_PATH',tmp_path/'test.sqlite3')
    init_db()
    with TestClient(app) as c: yield c
