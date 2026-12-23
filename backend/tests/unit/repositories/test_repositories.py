"""repositories/：Mock Session，驗證寫入呼叫與查詢條件的產生。"""
from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql

from app.repositories.core import OperationLogRepository, TeamRepository


def test_operation_log_is_append_only():
    db = MagicMock()
    OperationLogRepository(db).append(entry := object())
    db.add.assert_called_once_with(entry)
    assert not any(hasattr(OperationLogRepository, n) for n in ("update", "delete", "remove"))


def test_lock_team_uses_for_update():
    db = MagicMock()
    TeamRepository(db).lock_team(1)
    stmt = next(c.args[0] for c in db.method_calls if c.args)
    assert "FOR UPDATE" in str(stmt.compile(dialect=postgresql.dialect()))
