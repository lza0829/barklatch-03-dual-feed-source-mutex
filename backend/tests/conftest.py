import os
import tempfile

# 必须在导入 app 之前钉死测试库路径：config 在 import 时读环境变量
os.environ["BARKLATCH_DB"] = os.path.join(tempfile.mkdtemp(prefix="barklatch-test-"), "test.db")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def board(client):
    """每测一块新板，互不串台。返回板卡册行。"""
    r = client.post("/api/板卡", json={"name": "争用测试板", "timeout_sec": 8, "note": ""})
    assert r.status_code == 200
    return r.json()


def board_row(client, board_id: int) -> dict:
    rows = client.get("/api/板卡").json()
    return next(b for b in rows if b["id"] == board_id)
