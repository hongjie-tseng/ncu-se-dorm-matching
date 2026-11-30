"""[1.1] 登入：SSO 身分 → （學生）學籍檢查（重用 EligibilityService）→ 簽發短效 JWT。"""
from __future__ import annotations

from app.adapters.external import PortalSsoClient, SsoIdentity
from app.core.enums import Role
from app.core.errors import BusinessError
from app.core.security import CurrentUser, issue_token
from app.services.eligibility_service import EligibilityService


class AuthService:
    def __init__(self, sso: PortalSsoClient, eligibility: EligibilityService):
        self.sso, self.eligibility = sso, eligibility

    def login_url(self, state: str) -> str:
        return self.sso.authorize_url(state)

    def login_with_code(self, code: str) -> dict:
        """正式流程：Portal 導回 callback 時帶 code。"""
        return self._issue(self.sso.exchange_code(code))

    def login_with_password(self, account: str, password: str) -> dict:
        """Demo 流程：由模擬 Portal 驗證帳號密碼（正式 Portal 走 OAuth 導向，不經過本系統）。"""
        authenticate = getattr(self.sso, "authenticate", None)
        if authenticate is None:
            raise BusinessError("SSO_REDIRECT_ONLY", "請由校內 Portal 登入")
        ident = authenticate(account, password)
        if ident is None:
            raise BusinessError("BAD_CREDENTIALS", "帳號或密碼錯誤", "學生請以學號登入；如忘記密碼請洽校內 Portal。")
        return self._issue(ident)

    def _issue(self, ident: SsoIdentity) -> dict:
        if ident.role == Role.STUDENT.value:
            info = self.eligibility.ensure_enrolled(ident.student_id or ident.account)
            user = CurrentUser(info.student_id, Role.STUDENT.value, info.full_name)
        else:
            user = CurrentUser(ident.account, ident.role, ident.name)
        return {"access_token": issue_token(user), "token_type": "bearer", "role": user.role, "name": user.name,
                "user_id": user.user_id}
