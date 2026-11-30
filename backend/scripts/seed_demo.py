"""Demo 假資料：宿舍房床、當學年度期程、演算法版本、學生與住宿申請（含組隊）。

用法（在 backend 目錄，或 docker compose run --rm api ...）：
    python -m scripts.init_db --reset
    python -m scripts.seed_demo                          # 預設：申請期間、300 位學生
    python -m scripts.seed_demo --scenario matching      # 申請已截止、全部審核完，可直接執行正式媒合
    python -m scripts.seed_demo --students 400

兩種情境：
- application（申請期間）：組隊與住宿申請都還開放。約六成申請已核准、三成待審核、少數駁回；
  另有待成員確認的隊伍。學號 115000001～115000010 保留為「還沒申請」的學生，方便現場示範申請與組隊。
- matching（可媒合）：申請已截止、全部審核完成，管理員登入後可直接到「正式媒合」執行。

資料規則：宿舍男女各 3 棟（男一舍～男三舍、女一舍～女三舍），每棟 5 層、每層 8 間
（01–05 為 4 人房、06–07 為 2 人房、08 為 1 人房），每棟 125 床，總床位 750 床，一定多於學生數。
學生姓名、系所、性別由 app/adapters/mock_directory.py 依學號固定產生，與登入時查到的學籍一致。
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta, timezone

from app.adapters.mock_directory import student_profile
from app.core.database import session_scope
from app.core.enums import (
    LIFESTYLE_OPTIONS,
    MatchingPriority,
    MemberDecision,
    OperationType,
    ReviewStatus,
    Role,
    TeamStatus,
)
from app.models import (
    AlgorithmVersion,
    AnnualDeadline,
    Bed,
    DormApplication,
    DormInterest,
    Dormitory,
    DormPreference,
    LifestylePreference,
    Room,
    Student,
    TeamApplication,
    TeamMember,
)
from app.services.common import NotificationService, OperationLogService, current_year
from app.services.matching.engine import EngineParams

DORMS = [
    ("男一舍", "男", "近體育館"), ("男二舍", "男", "近學生餐廳"), ("男三舍", "男", "新建・獨立衛浴"),
    ("女一舍", "女", "近圖書館"), ("女二舍", "女", "有交誼廳"), ("女三舍", "女", "新建・獨立衛浴"),
]
FLOORS = 5
ROOM_LAYOUT = [4, 4, 4, 4, 4, 2, 2, 1]          # 每層 01～08 號房的容量
MAINTENANCE = {("男二舍", "308"), ("女一舍", "205")}   # 示範用：維修中的房間（不列入媒合）
RESERVED_FREE = 10                               # 115000001～115000010 不建立申請
ADMIN, DEV = "admin", "dev"


def build_dorms(db) -> dict[str, list[int]]:
    ids: dict[str, list[int]] = {"男": [], "女": []}
    for name, gender, desc in DORMS:
        d = Dormitory(dormitory_name=name, gender_policy=gender, total_floors=FLOORS,
                      dormitory_status="啟用", description=desc)
        db.add(d)
        db.flush()
        ids[gender].append(d.dormitory_id)
        for floor in range(1, FLOORS + 1):
            for i, cap in enumerate(ROOM_LAYOUT, start=1):
                number = f"{floor}{i:02d}"
                room = Room(dormitory_id=d.dormitory_id, room_number=number, capacity=cap,
                            room_status="維修" if (name, number) in MAINTENANCE else "可用")
                db.add(room)
                db.flush()
                db.add_all(Bed(room_id=room.room_id, bed_number=b) for b in range(1, cap + 1))
    return ids


def schedule_for(scenario: str, t: datetime) -> dict:
    d = lambda days: t + timedelta(days=days)   # noqa: E731
    if scenario == "matching":
        return dict(team_initiate_deadline=d(-20), team_reply_deadline=d(-15), application_open_at=d(-30),
                    application_deadline=d(-1), allocation_confirm_deadline=d(14))
    return dict(team_initiate_deadline=d(3), team_reply_deadline=d(5), application_open_at=d(-10),
                application_deadline=d(7), allocation_confirm_deadline=d(21))


def make_units(rnd: random.Random, ids: list[str]) -> list[list[str]]:
    """同性別學生分成媒合單位：個人或 2～4 人隊伍。"""
    units, i = [], 0
    while i < len(ids):
        size = min(rnd.choices([1, 2, 3, 4], weights=[70, 15, 8, 7])[0], len(ids) - i)
        units.append(ids[i:i + size])
        i += size
    return units


def add_application(db, rnd, year, leader, team_id, dorm_ids, submitted_at, status, reviewed_at):
    app = DormApplication(application_student_id=leader, team_application_id=team_id, academic_year=year,
                          submitted_at=submitted_at, review_status=status,
                          reviewed_by_admin=ADMIN if status != ReviewStatus.PENDING.value else None,
                          reviewed_at=reviewed_at if status != ReviewStatus.PENDING.value else None,
                          rejection_reason="志願或問卷資料填寫不完整" if status == ReviewStatus.REJECTED.value else None)
    db.add(app)
    db.flush()
    db.add(LifestylePreference(application_id=app.application_id,
                               matching_priority=rnd.choice([p.value for p in MatchingPriority]),
                               **{k: rnd.choice(v) for k, v in LIFESTYLE_OPTIONS.items()}))
    for rank, d in enumerate(rnd.sample(dorm_ids, 3), start=1):
        db.add(DormPreference(application_id=app.application_id, preference_rank=rank, dormitory_id=d))
    for i in rnd.sample(range(1, 12), rnd.randint(1, 5)):
        db.add(DormInterest(application_id=app.application_id, interest_id=i))
    return app


def main(n_students: int, scenario: str) -> None:
    rnd = random.Random(2026)
    year = current_year()
    t = datetime.now(timezone.utc).replace(microsecond=0)
    sch = schedule_for(scenario, t)
    with session_scope() as db:
        dorm_ids = build_dorms(db)
        db.add(AnnualDeadline(academic_year=year, **sch))
        db.add(AlgorithmVersion(version_code=f"v{year}.1", parameters=EngineParams().to_dict(),
                                target_academic_year=year, created_by=DEV, is_locked=False))

        # 學生（尾數奇數男、偶數女）
        all_ids = [f"{year}{n:06d}" for n in range(1, n_students + 1)]
        for sid in all_ids:
            db.add(Student(**student_profile(sid, year)))
        db.flush()

        notify, oplog = NotificationService(db), OperationLogService(db)
        reserved = set(all_ids[:RESERVED_FREE]) if scenario == "application" else set()
        stats = {"個人": 0, "組隊": 0, ReviewStatus.PENDING.value: 0, ReviewStatus.APPROVED.value: 0,
                 ReviewStatus.REJECTED.value: 0, "待成員確認隊伍": 0}
        open_at, deadline = sch["application_open_at"], min(sch["application_deadline"], t)
        span = max(int((deadline - open_at).total_seconds() // 60) - 60, 60)

        for gender in ("男", "女"):
            pool = [s for s in all_ids if student_profile(s, year)["gender"] == gender and s not in reserved]
            rnd.shuffle(pool)
            for unit in make_units(rnd, pool):
                leader, team_id = unit[0], None
                submitted = open_at + timedelta(minutes=rnd.randint(30, span))
                roll = rnd.random()

                if len(unit) > 1:
                    # 申請期間：約一成隊伍仍在「待成員確認」（尚未送申請）
                    pending_team = scenario == "application" and roll < 0.12
                    team = TeamApplication(academic_year=year, initiator_student_id=leader,
                                           team_status=(TeamStatus.PENDING if pending_team else TeamStatus.FORMED).value,
                                           team_submitted_at=submitted - timedelta(days=1))
                    db.add(team)
                    db.flush()
                    team_id = team.team_application_id
                    for j, m in enumerate(unit[1:]):
                        decided = not pending_team or j == 0
                        db.add(TeamMember(team_application_id=team_id, student_id=m,
                                          participation_decision=(MemberDecision.ACCEPT if decided
                                                                  else MemberDecision.PENDING).value,
                                          response_time=submitted - timedelta(hours=12) if decided else None))
                    if pending_team:
                        notify.team_invited([m for m in unit[1:]], student_profile(leader, year)["full_name"],
                                            sch["team_reply_deadline"])
                        stats["待成員確認隊伍"] += 1
                        continue
                    notify.team_formed(unit, leader, sch["application_deadline"])

                if scenario == "matching":
                    status = ReviewStatus.REJECTED if roll > 0.97 else ReviewStatus.APPROVED
                else:
                    status = (ReviewStatus.PENDING if roll < 0.32 else
                              ReviewStatus.REJECTED if roll > 0.96 else ReviewStatus.APPROVED)
                reviewed_at = min(submitted + timedelta(hours=rnd.randint(2, 48)), t)
                app = add_application(db, rnd, year, leader, team_id, dorm_ids[gender], submitted, status.value,
                                      reviewed_at)
                if team_id:
                    notify.application_submitted(unit[1:])
                if status != ReviewStatus.PENDING:
                    notify.review_result(unit, status == ReviewStatus.APPROVED, app.rejection_reason,
                                         scenario == "application")
                    oplog.record(year=year, operator_id=ADMIN, operator_role=Role.ADMIN.value,
                                 op_type=OperationType.REVIEW, target_type="DormApplication",
                                 target_id=app.application_id)
                stats["組隊" if team_id else "個人"] += 1
                stats[status.value] += 1

    beds = FLOORS * sum(ROOM_LAYOUT) * len(DORMS)
    print(f"已建立 {year} 學年度 Demo 資料（情境：{scenario}）")
    print(f"  宿舍 6 棟、總床位 {beds} 床（含維修中房間）；學生 {n_students} 位")
    print(f"  住宿申請：個人 {stats['個人']} 件、組隊 {stats['組隊']} 件；"
          f"待審核 {stats['待審核']}、核准 {stats['核准']}、駁回 {stats['駁回']}；"
          f"待成員確認的隊伍 {stats['待成員確認隊伍']} 支")
    if reserved:
        print(f"  尚未申請的示範學生：{min(reserved)}～{max(reserved)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=300, help="學生人數（建議 100～600，需少於床位 750）")
    ap.add_argument("--scenario", choices=["application", "matching"], default="application")
    a = ap.parse_args()
    if a.students >= FLOORS * sum(ROOM_LAYOUT) * len(DORMS):
        ap.error("學生人數必須少於總床位")
    main(a.students, a.scenario)
