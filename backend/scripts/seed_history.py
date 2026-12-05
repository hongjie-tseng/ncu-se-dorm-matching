"""模擬一份「過去學年度」的完整歷史資料（預設 114 學年度），供管理員切換年度查詢、滿意度逐年比較。

完整走過一輪作業：作業期程 → 組隊（含作廢的隊伍）→ 個人／組隊申請 → 審核（核准、駁回）→
正式媒合（v114.1，已鎖定）→ 公布 → 學生確認／放棄（含逾期由系統視為放棄）→ 滿意度 → 操作紀錄。
所有時間都落在一年前；學號用 114000001 起（與當學年度 115 開頭的 Demo 學生分開）。
不建立通知（歷史資料不打擾學生）。

用法（在 backend 目錄，或 docker compose run --rm api ...）：
    python -m scripts.seed_history                   # 114 學年度、160 位學生
    python -m scripts.seed_history --year 113 --students 200
已有該學年度的期程或正式批次時會拒絕執行，避免重複建立。
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.adapters.mock_directory import student_profile
from app.core.database import session_scope
from app.core.enums import (
    AllocationStatus,
    BatchStatus,
    MemberDecision,
    OperationType,
    ReviewStatus,
    Role,
    Satisfaction,
    TeamStatus,
)
from app.models import (
    AlgorithmVersion,
    AnnualDeadline,
    Dormitory,
    MatchingBatch,
    MatchingResult,
    OperationLog,
    Student,
    TeamApplication,
    TeamMember,
)
from app.services.common import SYSTEM_OPERATOR, current_year
from app.services.matching.engine import EngineParams, MatchingEngine, Scorer
from app.services.matching.loader import load_rooms, load_units
from app.services.matching.validator import ResultValidator
from scripts.seed_demo import ADMIN, DEV, add_application, make_units

REASONS = [
    "室友作息時間和我差很多，晚上很難入睡",
    "冷氣溫度習慣不同，常常要協調",
    "分到的宿舍不是我的志願",
    "室友常在房內講電話，比較吵",
    "整潔習慣差異大",
    "沒有共同興趣，互動很少",
    "希望能和同系同學同房",
]


def main(year: int, n_students: int) -> None:
    rnd = random.Random(year * 7 + 1)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    t0 = now - timedelta(days=365 * (current_year() - year))        # 「那一年」的今天
    d = lambda days, hours=0: t0 + timedelta(days=days, hours=hours)  # noqa: E731
    sch = dict(application_open_at=d(-40), team_initiate_deadline=d(-30), team_reply_deadline=d(-25),
               application_deadline=d(-20), allocation_confirm_deadline=d(-5))
    published_at, executed_at = d(-15), d(-16)

    with session_scope() as db:
        if db.scalar(select(AnnualDeadline).where(AnnualDeadline.academic_year == year)) or \
                db.scalar(select(MatchingBatch).where(MatchingBatch.academic_year == year)):
            raise SystemExit(f"{year} 學年度已有資料，未重複建立")
        if not db.scalar(select(Dormitory.dormitory_id).limit(1)):
            raise SystemExit("尚未建立宿舍資料，請先執行 seed_demo")
        dorm_ids = {g: list(db.scalars(select(Dormitory.dormitory_id).where(Dormitory.gender_policy == g)))
                    for g in ("男", "女")}

        logs: list[OperationLog] = []

        def log(at, op_type, target_type, target_id, operator=ADMIN, role=Role.ADMIN.value):
            logs.append(OperationLog(academic_year=year, operator_id=operator, operator_role=role,
                                     operation_type=op_type.value, target_type=target_type,
                                     target_id=str(target_id), result_status="成功", created_at=at))

        # ---- 期程、版本
        dl = AnnualDeadline(academic_year=year, **sch)
        db.add(dl)
        version = AlgorithmVersion(version_code=f"v{year}.1", parameters=EngineParams().to_dict(),
                                   target_academic_year=year, created_by=DEV, created_at=d(-60), is_locked=True)
        db.add(version)
        db.flush()
        log(d(-50), OperationType.SCHEDULE, "AnnualDeadline", dl.deadline_id)

        # ---- 學生（尾數奇數男、偶數女）
        ids = [f"{year}{n:06d}" for n in range(1, n_students + 1)]
        existing = set(db.scalars(select(Student.student_id).where(Student.student_id.in_(ids))))
        for sid in ids:
            if sid not in existing:
                db.add(Student(**student_profile(sid, year)))
        db.flush()

        stats = {"個人": 0, "組隊": 0, "作廢隊伍": 0, "核准": 0, "駁回": 0}
        span_min = int((sch["application_deadline"] - sch["application_open_at"]).total_seconds() // 60) - 120
        for gender in ("男", "女"):
            pool = [s for s in ids if student_profile(s, year)["gender"] == gender]
            rnd.shuffle(pool)
            for unit in make_units(rnd, pool):
                submitted = sch["application_open_at"] + timedelta(minutes=rnd.randint(60, span_min))
                leader, team_id = unit[0], None
                if len(unit) > 1:
                    created = submitted - timedelta(days=2)
                    cancelled = rnd.random() < 0.12          # 有成員拒絕 → 隊伍作廢，改個人申請
                    team = TeamApplication(academic_year=year, initiator_student_id=leader,
                                           team_status=(TeamStatus.CANCELLED if cancelled else TeamStatus.FORMED).value,
                                           team_submitted_at=created)
                    db.add(team)
                    db.flush()
                    log(created, OperationType.TEAM_STATUS, "TeamApplication", team.team_application_id,
                        leader, Role.STUDENT.value)
                    for j, m in enumerate(unit[1:]):
                        decision = MemberDecision.REJECT if cancelled and j == 0 else MemberDecision.ACCEPT
                        db.add(TeamMember(team_application_id=team.team_application_id, student_id=m,
                                          participation_decision=decision.value,
                                          response_time=created + timedelta(hours=6 + j)))
                    log(created + timedelta(hours=8), OperationType.TEAM_STATUS, "TeamApplication",
                        team.team_application_id, unit[1], Role.STUDENT.value)
                    if cancelled:
                        stats["作廢隊伍"] += 1
                    else:
                        team_id = team.team_application_id
                applicants = [(leader, team_id)] if team_id else [(s, None) for s in unit]
                for sid, tid in applicants:
                    rejected = rnd.random() < 0.04
                    status = ReviewStatus.REJECTED if rejected else ReviewStatus.APPROVED
                    at = submitted + timedelta(minutes=rnd.randint(0, 600))
                    reviewed = at + timedelta(hours=rnd.randint(3, 60))
                    app = add_application(db, rnd, year, sid, tid, dorm_ids[gender], at, status.value, reviewed)
                    log(reviewed, OperationType.REVIEW, "DormApplication", app.application_id)
                    stats["組隊" if tid else "個人"] += 1
                    stats[status.value] += 1
        db.flush()

        # ---- 正式媒合（與 Worker 相同：載入 → 引擎 → 驗證 → 寫入），直接記為已公布
        units, rooms = load_units(db, year), load_rooms(db)
        params = EngineParams.from_dict(version.parameters)
        output = MatchingEngine().run(units, rooms, params)
        violations = ResultValidator().validate(output.assignments, units, rooms)
        if violations:
            raise SystemExit("結果驗證未通過：" + "; ".join(map(str, violations[:5])))
        batch = MatchingBatch(academic_year=year, version_id=version.version_id,
                              params_snapshot={"engine": params.to_dict(),
                                               "data_source": {"type": "approved_applications", "academic_year": year}},
                              execution_status=BatchStatus.PUBLISHED.value, executed_at=executed_at,
                              quality_report=output.report.to_dict(), published_at=published_at, published_by=ADMIN)
        db.add(batch)
        db.flush()
        log(executed_at, OperationType.MATCHING, "MatchingBatch", batch.batch_id)
        log(executed_at + timedelta(minutes=2), OperationType.MATCHING, "MatchingBatch", batch.batch_id,
            SYSTEM_OPERATOR, Role.SYSTEM.value)
        log(published_at, OperationType.MATCHING, "MatchingBatch", batch.batch_id)

        # ---- 確認／放棄、滿意度：室友越合得來，越可能填「滿意」
        scorer = Scorer(params)
        unit_of = {sid: u for u in units for sid in u.student_ids}
        dorm_of_room = {r.room_id: r.dormitory_id for r in rooms}
        mates_of: dict[int, set] = {}
        for a in output.assignments:
            mates_of.setdefault(a.room_id, set()).add(unit_of[a.student_id])
        counts = {s.value: 0 for s in AllocationStatus} | {"填寫": 0}
        for a in output.assignments:
            u = unit_of[a.student_id]
            others = [o for o in mates_of[a.room_id] if o.unit_id != u.unit_id]
            compat = scorer.avg_with(u, others) if others else 0.6
            pref_ok = u.preferences[0] == dorm_of_room[a.room_id]
            roll = rnd.random()
            status = (AllocationStatus.CONFIRMED if roll < 0.86 else AllocationStatus.FORFEITED)
            overdue = status == AllocationStatus.FORFEITED and rnd.random() < 0.45
            r = MatchingResult(batch_id=batch.batch_id, student_id=a.student_id, bed_id=a.bed_id,
                               allocation_status=status.value)
            fill = rnd.random() < (0.82 if status == AllocationStatus.CONFIRMED else 0.0 if overdue else 0.5)
            if fill:
                p = min(0.95, 0.35 + 0.8 * compat + (0.1 if pref_ok else -0.05))
                if status == AllocationStatus.FORFEITED:
                    p -= 0.25
                ok = rnd.random() < p
                r.satisfaction = (Satisfaction.SATISFIED if ok else Satisfaction.UNSATISFIED).value
                r.dissatisfaction_reason = None if ok else rnd.choice(REASONS)
                counts["填寫"] += 1
            db.add(r)
            db.flush()
            counts[status.value] += 1
            if overdue:
                log(sch["allocation_confirm_deadline"] + timedelta(minutes=10), OperationType.ALLOCATION, "Student",
                    a.student_id, SYSTEM_OPERATOR, Role.SYSTEM.value)
            else:
                log(published_at + timedelta(hours=rnd.randint(1, 230)), OperationType.ALLOCATION, "MatchingResult",
                    r.result_id, a.student_id, Role.STUDENT.value)
        db.add_all(logs)

    rep = output.report
    print(f"已建立 {year} 學年度歷史資料：學生 {n_students} 位（{ids[0]}～{ids[-1]}）")
    print(f"  申請：個人 {stats['個人']}、組隊 {stats['組隊']}；核准 {stats['核准']}、駁回 {stats['駁回']}；"
          f"作廢隊伍 {stats['作廢隊伍']} 支")
    print(f"  正式批次（v{year}.1）已公布：分配 {rep.total_students} 人、第一志願 {rep.first_choice_rate:.1%}、"
          f"平均相容度 {rep.avg_compatibility:.1%}")
    print(f"  已確認 {counts['已確認']}、已放棄 {counts['已放棄']}；填寫滿意度 {counts['填寫']} 人；操作紀錄 {len(logs)} 筆")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="模擬過去學年度的完整歷史資料")
    ap.add_argument("--year", type=int, default=current_year() - 1)
    ap.add_argument("--students", type=int, default=160)
    a = ap.parse_args()
    if a.year >= current_year():
        ap.error("只能建立過去學年度的歷史資料")
    main(a.year, a.students)
