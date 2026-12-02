"""整合測試的共用基礎：測試專用資料庫、API client、各角色登入、常用的資料準備。

- 使用獨立的資料庫 dorm_test（和開發用的 dorm 同一台 PostgreSQL），不會動到 Demo 資料。
- 每個測試開始前都會重建資料表並放入基本資料（6 棟宿舍、當學年度期程、演算法版本），測試之間互不影響。
- 媒合任務在測試中同步執行（CELERY_TASK_ALWAYS_EAGER），不需要等 Worker。

執行（在專案根目錄）：docker compose exec api pytest -q tests/integration
寫新測試請參考 test_examples.py。
"""
import os
from datetime import datetime, timedelta, timezone

import pytest

# ---- 必須在 import app 之前設定環境變數 -------------------------------------------
_base_url = os.environ.get("DATABASE_URL", "postgresql+psycopg://dorm:dorm@db:5432/dorm")
TEST_DB = os.environ.get("TEST_DATABASE_NAME", "dorm_test")
os.environ["DATABASE_URL"] = _base_url.rsplit("/", 1)[0] + f"/{TEST_DB}"
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000000"
os.environ["USE_MOCK_EXTERNAL"] = "true"


def _ensure_test_database() -> None:
    """測試資料庫不存在就建立（連到原本的資料庫下 CREATE DATABASE）。"""
    from sqlalchemy import create_engine, text
    admin = create_engine(_base_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB}).first():
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    admin.dispose()


_ensure_test_database()

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings as _settings  # noqa: E402
from app.core.database import session_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AlgorithmVersion, AnnualDeadline  # noqa: E402
from app.services.matching.engine import EngineParams  # noqa: E402
from scripts import init_db  # noqa: E402
from scripts.seed_demo import build_dorms, schedule_for  # noqa: E402

YEAR = _settings().current_academic_year
PASSWORDS = {"admin": _settings().mock_admin_password, "dev": _settings().mock_dev_password}
STUDENT_PASSWORD = _settings().mock_student_password

# 生活習慣問卷：每題都選第一個選項（測試用的合法答案）
LIFESTYLE = {
    "bedtime_preference": "22點~00點", "ac_usage_preference": "短時間", "preferred_ac_temperature": "25–26°C",
    "snoring": "否", "cleaning_frequency": "每週", "noise_tolerance": "是", "wake_up_preference": "06點~09點",
}


@pytest.fixture(autouse=True)
def fresh_db():
    """每個測試前：清空 dorm_test → 建表 → 放入宿舍、申請期間的期程、演算法版本。"""
    init_db.reset()
    init_db.main()
    with session_scope() as db:
        build_dorms(db)
        db.add(AnnualDeadline(academic_year=YEAR, **schedule_for("application", datetime.now(timezone.utc))))
        db.add(AlgorithmVersion(version_code=f"v{YEAR}.1", parameters=EngineParams().to_dict(),
                                target_academic_year=YEAR, created_by="dev", is_locked=False))
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class Api:
    """包一層 TestClient：用 as_student／as_admin／as_dev 切換身分，回傳 httpx Response。"""

    def __init__(self, client: TestClient):
        self.c = client
        self.headers: dict[str, str] = {}

    def login(self, account: str, password: str | None = None) -> "Api":
        pw = password or PASSWORDS.get(account, STUDENT_PASSWORD)
        r = self.c.post("/api/auth/login", json={"account": account, "password": pw})
        assert r.status_code == 200, r.text
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return self

    def get(self, path, **kw):
        return self.c.get(f"/api{path}", headers=self.headers, **kw)

    def post(self, path, json=None, **kw):
        return self.c.post(f"/api{path}", json=json, headers=self.headers, **kw)

    def put(self, path, json=None, **kw):
        return self.c.put(f"/api{path}", json=json, headers=self.headers, **kw)

    def patch(self, path, json=None, **kw):
        return self.c.patch(f"/api{path}", json=json, headers=self.headers, **kw)


@pytest.fixture
def as_student(client):
    """as_student("115000001") → 以該學號登入的 Api。學號尾數奇數為男、偶數為女。"""
    return lambda student_id: Api(client).login(student_id)


@pytest.fixture
def as_admin(client):
    return Api(client).login("admin")


@pytest.fixture
def as_dev(client):
    return Api(client).login("dev")


@pytest.fixture
def anon(client):
    """未登入的 Api。"""
    return Api(client)


# ---- 常用的資料準備 ---------------------------------------------------------------
def application_body(api: Api, priority: str = "生活習慣為主", interests=(1, 3, 6)) -> dict:
    """依申請人可選的宿舍組出一份合法的住宿申請。"""
    elig = api.get("/applications/eligibility")
    assert elig.status_code == 200, elig.text
    dorms = [d["dormitory_id"] for d in elig.json()["dorm_options"]][:3]
    return {"dorm_preferences": dorms, "lifestyle": dict(LIFESTYLE), "interest_ids": list(interests),
            "matching_priority": priority, "privacy_acknowledged": True}


def submit_application(api: Api, **kw) -> dict:
    r = api.post("/applications", application_body(api, **kw))
    assert r.status_code == 201, r.text
    return r.json()


def set_schedule(admin: Api, phase: str = "application") -> None:
    """application = 申請期間；closed = 申請已截止、可以執行正式媒合。"""
    now = datetime.now(timezone.utc)
    d = lambda days: (now + timedelta(days=days)).isoformat()  # noqa: E731
    body = ({"team_initiate_deadline": d(3), "team_reply_deadline": d(5), "application_open_at": d(-10),
             "application_deadline": d(7), "allocation_confirm_deadline": d(21)} if phase == "application" else
            {"team_initiate_deadline": d(-20), "team_reply_deadline": d(-15), "application_open_at": d(-30),
             "application_deadline": d(-1), "allocation_confirm_deadline": d(14)})
    r = admin.put("/admin/schedule", body)
    assert r.status_code == 200, r.text


def approve_all(admin: Api) -> int:
    pending = admin.get("/admin/applications", params={"status": "待審核"}).json()
    for a in pending:
        r = admin.post(f"/admin/applications/{a['application_id']}/review", {"approve": True})
        assert r.status_code == 200, r.text
    return len(pending)
