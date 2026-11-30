"""把資料庫中的「核准申請」與「可用房床」轉成引擎的 MatchingUnit／RoomSlot。

（D 文件圖 2-8：MatchingResultRepository.load_units(year)、load_rooms(year)）
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.enums import LIFESTYLE_FIELDS, MemberDecision, TeamStatus
from app.models import Student
from app.repositories.core import ApplicationRepository, DormitoryRepository
from app.services.matching.engine import MatchingUnit, RoomSlot


class DataIntegrityError(Exception):
    pass


def load_units(db: Session, year: int) -> list[MatchingUnit]:
    units = []
    for app in ApplicationRepository(db).list_approved(year):
        applicant = db.get(Student, app.application_student_id)
        student_ids = [app.application_student_id]
        if app.team_application_id:
            team = app.team
            if team.team_status != TeamStatus.FORMED.value:
                raise DataIntegrityError(f"申請 {app.application_id} 的隊伍狀態為 {team.team_status}")
            if any(m.participation_decision != MemberDecision.ACCEPT.value for m in team.members):
                raise DataIntegrityError(f"申請 {app.application_id} 的隊伍有成員未同意")
            student_ids += sorted(m.student_id for m in team.members)
        if app.lifestyle is None or len(app.preferences) != 3:
            raise DataIntegrityError(f"申請 {app.application_id} 問卷或志願不完整")
        units.append(MatchingUnit(
            unit_id=app.application_id,
            student_ids=tuple(student_ids),
            gender=applicant.gender,
            interests=frozenset(i.interest_id for i in app.interests),
            lifestyle=tuple(getattr(app.lifestyle, f) for f in LIFESTYLE_FIELDS),
            priority=app.lifestyle.matching_priority,
            preferences=tuple(p.dormitory_id for p in sorted(app.preferences, key=lambda p: p.preference_rank)),
            submitted_at=app.submitted_at,
        ))
    return units


def load_rooms(db: Session) -> list[RoomSlot]:
    rooms = []
    for r in DormitoryRepository(db).available_rooms():
        beds = sorted(r.beds, key=lambda b: b.bed_number)
        if len(beds) != r.capacity:
            raise DataIntegrityError(f"房間 {r.room_id} 床位數 {len(beds)} 與容量 {r.capacity} 不符")
        rooms.append(RoomSlot(r.room_id, r.dormitory_id, r.room_number, r.dormitory.gender_policy,
                              r.capacity, tuple(b.bed_id for b in beds)))
    return rooms
