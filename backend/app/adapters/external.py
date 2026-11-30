"""外部服務介接：校內 Portal（OAuth 2.0／SSO）、校務系統（學籍 API）、Email（SMTP，選配）。

每個介接都有 Protocol + 正式實作 + Mock 實作；開發與 Demo 時 USE_MOCK_EXTERNAL=true。
"""
from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.adapters import mock_directory
from app.core.config import get_settings
from app.core.enums import Role


@dataclass(frozen=True)
class SsoIdentity:
    account: str
    name: str
    role: str                      # 角色來自 SSO
    student_id: str | None = None


@dataclass(frozen=True)
class EnrollmentInfo:
    student_id: str
    full_name: str
    department: str
    current_year_level: str
    email: str
    gender: str
    enrollment_status: str
    admission_academic_year: int


class PortalSsoClient(Protocol):
    def authorize_url(self, state: str) -> str: ...
    def exchange_code(self, code: str) -> SsoIdentity: ...


class RegistrarAdapter(Protocol):
    def get_enrollment(self, student_id: str) -> EnrollmentInfo | None: ...


# ------------------------------------------------------------------ 正式實作
class HttpPortalSsoClient:
    def __init__(self):
        self.s = get_settings()

    def authorize_url(self, state: str) -> str:
        q = httpx.QueryParams(response_type="code", client_id=self.s.sso_client_id,
                              redirect_uri=self.s.sso_redirect_uri, scope="openid profile", state=state)
        return f"{self.s.sso_authorize_url}?{q}"

    def exchange_code(self, code: str) -> SsoIdentity:
        with httpx.Client(timeout=5) as c:
            tok = c.post(self.s.sso_token_url, data={
                "grant_type": "authorization_code", "code": code,
                "redirect_uri": self.s.sso_redirect_uri,
                "client_id": self.s.sso_client_id, "client_secret": self.s.sso_client_secret,
            }).raise_for_status().json()
            info = c.get(self.s.sso_userinfo_url,
                         headers={"Authorization": f"Bearer {tok['access_token']}"}).raise_for_status().json()
        # 欄位名稱需依學校 Portal 實際規格調整
        return SsoIdentity(account=info["sub"], name=info.get("name", ""),
                           role=info.get("role", Role.STUDENT.value), student_id=info.get("student_id"))


class HttpRegistrarAdapter:
    def __init__(self):
        self.s = get_settings()

    def get_enrollment(self, student_id: str) -> EnrollmentInfo | None:
        with httpx.Client(timeout=3) as c:
            r = c.get(f"{self.s.registrar_base_url}/students/{student_id}",
                      headers={"X-API-Key": self.s.registrar_api_key})
            if r.status_code == 404:
                return None
            d = r.raise_for_status().json()
        return EnrollmentInfo(**d)


# ------------------------------------------------------------------ Mock（Demo 用）
class MockPortalSsoClient:
    """模擬校內 Portal（帳號名冊與密碼見 mock_directory.py）。"""

    def authorize_url(self, state: str) -> str:
        return f"/login?state={state}"

    def exchange_code(self, code: str) -> SsoIdentity:
        """code 直接當帳號：'admin' → 宿舍管理員，'dev' → 開發者，其餘視為學號（供測試腳本使用）。"""
        if code in mock_directory.STAFF:
            st = mock_directory.STAFF[code]
            return SsoIdentity(st.account, st.name, st.role)
        return SsoIdentity(code, "", Role.STUDENT.value, student_id=code)

    def authenticate(self, account: str, password: str) -> SsoIdentity | None:
        """模擬 Portal 的帳號密碼登入頁；失敗回傳 None。"""
        who = mock_directory.check_password(account, password)
        if who is None:
            return None
        if isinstance(who, mock_directory.StaffAccount):
            return SsoIdentity(who.account, who.name, who.role)
        return SsoIdentity(who, "", Role.STUDENT.value, student_id=who)


class MockRegistrarAdapter:
    """學號開頭 G = 已畢業、X = 休學；尾數奇數男、偶數女；姓名系所由學號固定產生。"""

    def get_enrollment(self, student_id: str) -> EnrollmentInfo | None:
        return EnrollmentInfo(**mock_directory.student_profile(student_id, get_settings().current_academic_year))


def get_sso_client() -> PortalSsoClient:
    return MockPortalSsoClient() if get_settings().use_mock_external else HttpPortalSsoClient()


def get_registrar() -> RegistrarAdapter:
    return MockRegistrarAdapter() if get_settings().use_mock_external else HttpRegistrarAdapter()


class EmailSender:
    def send(self, to: str, subject: str, body: str) -> None:
        s = get_settings()
        if not s.smtp_enabled:
            return
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
        msg.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
