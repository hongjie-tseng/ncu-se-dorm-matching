"""Demo 用的「校內 Portal 帳號＋校務學籍」假名冊（USE_MOCK_EXTERNAL=true 時才使用）。

文件 C 規定本系統不自行維護帳號密碼：帳號密碼由校內 Portal 驗證，學籍由校務系統提供。
這裡模擬的就是那兩個外部系統，所以密碼只存在設定檔（.env），不寫入本系統資料庫。

- 學生：任何 9 碼學號皆為 Portal 帳號，密碼統一為 MOCK_STUDENT_PASSWORD。
  姓名、系所、年級由學號決定（同一學號永遠得到同一筆資料），seed_demo 與 MockRegistrarAdapter 共用。
  學號尾數奇數為男、偶數為女；G 開頭視為已畢業、X 開頭視為休學（可用來測試拒絕登入）。
- 宿舍管理員、開發者：固定帳號 admin、dev。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.enums import EnrollmentStatus, Role

SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝郭洪曾邱廖賴周徐蘇葉莊呂江何蕭羅高"
GIVEN_MALE = ["冠宇", "承恩", "柏翰", "宇軒", "子豪", "俊傑", "博文", "冠廷", "柏宇", "家豪", "彥廷", "品睿",
              "宥廷", "哲維", "建宏", "志明", "昱翔", "定綸", "威廷", "睿哲"]
GIVEN_FEMALE = ["語晴", "品妤", "家瑜", "詩涵", "宜蓁", "佩珊", "雅婷", "欣怡", "芷若", "沛恩", "思妤", "子晴",
                "郁婷", "筱涵", "佳穎", "怡君", "婉婷", "雨萱", "宥蓁", "心妍"]
DEPARTMENTS = ["資工系", "電機系", "資管系", "企管系", "財金系", "機械系", "化學系", "外文系", "中文系", "數學系"]
YEAR_LEVELS = ["大一", "大二", "大三", "大四"]


@dataclass(frozen=True)
class StaffAccount:
    account: str
    role: str
    name: str


STAFF = {
    "admin": StaffAccount("admin", Role.ADMIN.value, "宿舍管理員"),
    "dev": StaffAccount("dev", Role.DEVELOPER.value, "系統開發者"),
}


def _h(student_id: str, salt: str) -> int:
    return int(hashlib.sha256(f"{salt}:{student_id}".encode()).hexdigest(), 16)


def gender_of(student_id: str) -> str:
    last = student_id[-1:]
    return "男" if last.isdigit() and int(last) % 2 else "女"


def enrollment_status_of(student_id: str) -> str:
    return {"G": EnrollmentStatus.GRADUATED, "X": EnrollmentStatus.SUSPENDED}.get(
        student_id[:1].upper(), EnrollmentStatus.ENROLLED).value


def student_profile(student_id: str, current_year: int) -> dict:
    """依學號產生固定的學籍資料（欄位對應 Student 表）。"""
    gender = gender_of(student_id)
    given = GIVEN_MALE if gender == "男" else GIVEN_FEMALE
    level_idx = _h(student_id, "level") % len(YEAR_LEVELS)
    return {
        "student_id": student_id,
        "full_name": SURNAMES[_h(student_id, "s") % len(SURNAMES)] + given[_h(student_id, "g") % len(given)],
        "department": DEPARTMENTS[_h(student_id, "d") % len(DEPARTMENTS)],
        "current_year_level": YEAR_LEVELS[level_idx],
        "email": f"{student_id.lower()}@example.edu",
        "gender": gender,
        "enrollment_status": enrollment_status_of(student_id),
        "admission_academic_year": current_year - level_idx,
    }


def check_password(account: str, password: str) -> StaffAccount | str | None:
    """模擬 Portal 的帳密驗證。回傳 StaffAccount（職員）、學號字串（學生）或 None（失敗）。"""
    s = get_settings()
    account = account.strip()
    if account in STAFF:
        expected = {"admin": s.mock_admin_password, "dev": s.mock_dev_password}[account]
        return STAFF[account] if password == expected else None
    if len(account) == 9 and account[1:].isdigit() and password == s.mock_student_password:
        return account.upper()
    return None
