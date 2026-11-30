"""資料庫連線與交易。

正式／測試隔離：MatchingBatch 與 MatchingResult 兩張表的 schema 以佔位名稱
MATCH_SCHEMA 宣告，執行時用 SQLAlchemy 的 schema_translate_map 轉成
  - 正式媒合 → public
  - 測試媒合 → sim
同一份 ORM 模型即可寫入兩個 schema，不必維護兩套程式。
"""
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.enums import MatchingMode

MATCH_SCHEMA = "match_schema"


class Base(DeclarativeBase):
    pass


engine = create_engine(get_settings().database_url, pool_pre_ping=True, future=True)


def _translate_map(mode: MatchingMode) -> dict:
    return {MATCH_SCHEMA: "sim" if mode == MatchingMode.TEST else "public"}


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)


def make_session(mode: MatchingMode = MatchingMode.FORMAL) -> Session:
    bind = engine.execution_options(schema_translate_map=_translate_map(mode))
    return Session(bind=bind, expire_on_commit=False, future=True)


@contextmanager
def session_scope(mode: MatchingMode = MatchingMode.FORMAL) -> Iterator[Session]:
    """Service 用的交易範圍：成功 commit，任何例外整批 rollback。"""
    session = make_session(mode)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class UnitOfWork:
    """一個使用案例＝一個交易。

    Controller 依序呼叫多個可重用的 Service（期程、資格、申請、通知…），
    全部放在同一個 `with uow.transaction():` 裡，成功一起 commit、失敗一起 rollback。
    Service 本身不 commit，因此可以被不同 Controller／背景任務自由組合，不會被單一流程綁死。
    """

    def __init__(self, mode: MatchingMode = MatchingMode.FORMAL):
        self.mode = mode
        self.session = make_session(mode)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        try:
            yield self.session
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def close(self) -> None:
        self.session.close()


def get_uow() -> Iterator[UnitOfWork]:
    """FastAPI dependency：每個請求一個 UnitOfWork。"""
    uow = UnitOfWork()
    try:
        yield uow
    finally:
        uow.close()


def advisory_xact_lock(session: Session, key: int) -> None:
    """PostgreSQL 交易層級 advisory lock：交易結束自動釋放。"""
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": key})
