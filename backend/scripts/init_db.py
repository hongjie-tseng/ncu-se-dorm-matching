"""建立資料表（public + sim schema，含 sim.sim_dataset）、OperationLog 只可新增的 trigger、11 類興趣。

正式專案建議改用 Alembic 管理 migration；這支腳本供開發與 Demo 快速建庫。
用法：python -m scripts.init_db            # 建表（已存在的表不動）
      python -m scripts.init_db --reset    # 清空所有資料後重建（Demo 重來用）
"""
from sqlalchemy import text

from app import models  # noqa: F401  註冊所有模型
from app.core.database import MATCH_SCHEMA, Base, engine
from app.models import Interest, MatchingBatch, MatchingResult

# 名稱依文件 B（interest_name 欄位說明）；id 固定 1～11，申請資料只存 id，改名稱不影響既有申請
INTERESTS = ["運動(打籃球、棒球...)", "追星", "聽音樂", "遊戲", "跳舞", "閱讀", "賽事追蹤", "手作", "夜生活", "社交活動",
             "表演與視覺藝術類(繪畫、攝影、樂器演奏、歌唱、戲劇表演)"]

APPEND_ONLY_TRIGGER = """
CREATE OR REPLACE FUNCTION forbid_oplog_change() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'operation_log 只可新增，不可修改或刪除'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_oplog_append_only ON operation_log;
CREATE TRIGGER trg_oplog_append_only BEFORE UPDATE OR DELETE ON operation_log
  FOR EACH ROW EXECUTE FUNCTION forbid_oplog_change();
"""


def reset() -> None:
    """清空所有資料（public 與 sim schema 整個刪掉重建）。只用於開發與 Demo。"""
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS sim CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    print("已清空資料庫")


def main() -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS sim"))

    formal = engine.execution_options(schema_translate_map={MATCH_SCHEMA: "public"})
    Base.metadata.create_all(formal)

    sim = engine.execution_options(schema_translate_map={MATCH_SCHEMA: "sim"})
    MatchingBatch.__table__.create(sim, checkfirst=True)
    MatchingResult.__table__.create(sim, checkfirst=True)

    with engine.begin() as conn:
        # 模擬學生不在 public.student，測試結果表不需要（也不能有）學生外鍵
        conn.execute(text("ALTER TABLE sim.matching_result "
                          "DROP CONSTRAINT IF EXISTS matching_result_student_id_fkey"))

    with engine.begin() as conn:
        conn.execute(text(APPEND_ONLY_TRIGGER))
        if not conn.execute(text("SELECT 1 FROM interest LIMIT 1")).first():
            conn.execute(Interest.__table__.insert(),
                         [{"interest_id": i, "interest_name": n} for i, n in enumerate(INTERESTS, start=1)])
        else:   # 已建好的資料庫：同步興趣名稱（重跑 init_db 即可，不需 --reset）
            for i, n in enumerate(INTERESTS, start=1):
                conn.execute(text("UPDATE interest SET interest_name = :n WHERE interest_id = :i"), {"n": n, "i": i})
    print("資料庫初始化完成")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="建立資料表；加 --reset 會先清空所有資料")
    ap.add_argument("--reset", action="store_true")
    if ap.parse_args().reset:
        reset()
    main()
