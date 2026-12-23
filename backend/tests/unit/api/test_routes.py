"""api/：路由層（Mock 資料庫與 Service），驗證狀態碼、權限與錯誤格式轉換。"""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_uow
from app.core.errors import Conflict
from app.core.security import CurrentUser, issue_token
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[get_uow] = lambda: MagicMock()
    yield TestClient(app)
    app.dependency_overrides.clear()


def bearer(role="學生", uid="115000001"):
    return {"Authorization": f"Bearer {issue_token(CurrentUser(uid, role))}"}


def test_health_is_public(client):
    assert client.get("/api/health").json() == {"ok": True}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-token"}])
def test_unauthorized(client, headers):
    assert client.get("/api/notifications", headers=headers).status_code == 401


@pytest.mark.parametrize("role,path", [("學生", "/api/admin/applications"), ("宿舍管理員", "/api/dev/versions"),
                                       ("開發者", "/api/teams/mine"), ("學生", "/api/stats/satisfaction")])
def test_wrong_role_forbidden(client, role, path):
    assert client.get(path, headers=bearer(role)).status_code == 403


def test_422_on_missing_fields(client):
    assert client.post("/api/teams", json={}, headers=bearer()).status_code == 422


def test_business_error_becomes_json(client):
    with patch("app.api.student.NotificationService") as svc:
        svc.return_value.list_for.side_effect = Conflict("DEMO", "示範錯誤", "提示")
        r = client.get("/api/notifications", headers=bearer())
    assert r.status_code == 409 and r.json()["code"] == "DEMO" and r.json()["message"] == "示範錯誤"
