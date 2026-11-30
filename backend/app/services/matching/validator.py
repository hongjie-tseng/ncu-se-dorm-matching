"""ResultValidator（Service 層）：與演算法分開實作，逐條重驗硬性限制。

任一條不通過 → 不寫入任何結果，批次記為「失敗」。
宿舍是否在志願內屬評分目標，不在此驗證（記在品質報告的 unpreferred_count）。

本檔不依賴資料庫，可直接單元測試。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from app.services.matching.engine import Assignment, MatchingUnit, RoomSlot


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.rule}] {self.detail}"


class ResultValidator:
    def validate(self, assignments: list[Assignment], units: list[MatchingUnit],
                 rooms: list[RoomSlot]) -> list[Violation]:
        v: list[Violation] = []
        room_by_id = {r.room_id: r for r in rooms}
        bed_to_room = {b: r.room_id for r in rooms for b in r.bed_ids}
        unit_by_student = {sid: u for u in units for sid in u.student_ids}

        # 1. 只分配核准的申請（units 只由「核准」申請組成，由 Repository 載入時保證）
        for a in assignments:
            if a.student_id not in unit_by_student:
                v.append(Violation("僅核准申請", f"學生 {a.student_id} 不在核准申請中"))

        # 2. 每人一床
        per_student = Counter(a.student_id for a in assignments)
        for sid, n in per_student.items():
            if n > 1:
                v.append(Violation("每人一床", f"學生 {sid} 被分配 {n} 個床位"))
        for sid in unit_by_student:
            if sid not in per_student:
                v.append(Violation("每人一床", f"核准申請的學生 {sid} 沒有床位"))

        # 3. 每床一人、床位屬於該房間
        per_bed = Counter(a.bed_id for a in assignments)
        for bed, n in per_bed.items():
            if n > 1:
                v.append(Violation("每床一人", f"床位 {bed} 分給 {n} 人"))
        for a in assignments:
            if bed_to_room.get(a.bed_id) != a.room_id:
                v.append(Violation("房內組合合法", f"床位 {a.bed_id} 不屬於房間 {a.room_id}"))
            room = room_by_id.get(a.room_id)
            if room is None:
                v.append(Violation("房內組合合法", f"房間 {a.room_id} 不是可用房間"))
                continue
            if room.dormitory_id != a.dormitory_id:
                v.append(Violation("房內組合合法", f"房間 {a.room_id} 不屬於宿舍 {a.dormitory_id}"))
            # 4. 性別符合宿舍規定
            u = unit_by_student.get(a.student_id)
            if u and u.gender != room.gender:
                v.append(Violation("性別相符", f"學生 {a.student_id}（{u.gender}）分到{room.gender}生宿舍"))

        # 5. 不超過房間容量
        per_room = defaultdict(list)
        for a in assignments:
            per_room[a.room_id].append(a)
        for room_id, lst in per_room.items():
            room = room_by_id.get(room_id)
            if room and len(lst) > room.capacity:
                v.append(Violation("不超容量", f"房間 {room_id} 容量 {room.capacity}，分配 {len(lst)} 人"))

        # 6. 隊伍同房（不同床由「每床一人」保證）
        room_of = {a.student_id: a.room_id for a in assignments}
        for u in units:
            if u.size >= 2:
                rs = {room_of.get(s) for s in u.student_ids}
                if len(rs) != 1 or None in rs:
                    v.append(Violation("隊伍同房", f"申請 {u.unit_id} 的隊伍被拆到 {sorted(map(str, rs))}"))
        return v
