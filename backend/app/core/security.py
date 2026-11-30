"""FastAPI Middleware（合併原 API Gateway 與 Auth Gateway）：
JWT 驗證、RBAC 角色檢查、Rate Limit、請求層安全日誌。

資源擁有者檢查需查資料庫 → 交給 Service 層（見各 Service 的 _ensure_owner）。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
import redis
from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.enums import Role
from app.core.errors import Forbidden

security_log = logging.getLogger("security")

PUBLIC_PATHS = ("/api/auth/login", "/api/auth/callback", "/api/health", "/docs", "/openapi.json")

# 路徑前綴 → 允許的角色（RBAC 第一道；細部權限在路由 dependency 再檢查）
ROLE_PREFIXES: list[tuple[str, set[str]]] = [
    ("/api/admin", {Role.ADMIN.value}),
    ("/api/dev", {Role.DEVELOPER.value}),
    ("/api/stats", {Role.ADMIN.value, Role.DEVELOPER.value}),
    ("/api/applications", {Role.STUDENT.value}),
    ("/api/teams", {Role.STUDENT.value}),
    ("/api/results", {Role.STUDENT.value}),
    ("/api/notifications", {Role.STUDENT.value}),
]


@dataclass(frozen=True)
class CurrentUser:
    user_id: str          # 學生為學號；管理員／開發者為 SSO 帳號
    role: str
    name: str = ""


def issue_token(user: CurrentUser) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": user.user_id, "role": user.role, "name": user.name,
               "iat": now, "exp": now + timedelta(minutes=s.jwt_expire_minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> CurrentUser:
    s = get_settings()
    data = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    return CurrentUser(user_id=data["sub"], role=data["role"], name=data.get("name", ""))


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        s = get_settings()
        self.limit = s.rate_limit_per_minute
        try:
            self.redis = redis.Redis.from_url(s.redis_url)
        except Exception:      # Redis 不可用時不擋請求
            self.redis = None

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        # 來源 IP：經 Cloudflare Tunnel 時用 CF-Connecting-IP（由 Cloudflare 設定，使用者無法偽造）；
        # 只經過 Nginx 時用 X-Forwarded-For 的第一個位址；否則所有使用者會共用同一個 rate limit
        fwd = request.headers.get("X-Forwarded-For", "")
        client = (request.headers.get("CF-Connecting-IP", "").strip() or fwd.split(",")[0].strip()
                  or (request.client.host if request.client else "-"))

        # Rate limit（Redis 計數，每分鐘一個 key）
        if self.redis is not None:
            key = f"rl:{client}:{int(time.time() // 60)}"
            try:
                n = self.redis.incr(key)
                if n == 1:
                    self.redis.expire(key, 70)
                if n > self.limit:
                    security_log.warning("rate_limited ip=%s path=%s", client, path)
                    return JSONResponse({"code": "RATE_LIMITED", "message": "請求過於頻繁，請稍後再試"}, 429)
            except redis.RedisError:
                pass

        if path.startswith(PUBLIC_PATHS) or not path.startswith("/api"):
            return await call_next(request)

        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return JSONResponse({"code": "UNAUTHORIZED", "message": "請先登入"}, 401)
        try:
            user = decode_token(auth[7:])
        except jwt.PyJWTError:
            security_log.info("invalid_token ip=%s path=%s", client, path)
            return JSONResponse({"code": "UNAUTHORIZED", "message": "登入已逾時，請重新登入"}, 401)

        for prefix, roles in ROLE_PREFIXES:
            if path.startswith(prefix) and user.role not in roles:
                security_log.warning("forbidden user=%s role=%s path=%s", user.user_id, user.role, path)
                return JSONResponse({"code": "FORBIDDEN", "message": "您的角色沒有此功能的權限"}, 403)

        request.state.user = user
        return await call_next(request)


def current_user(request: Request) -> CurrentUser:
    return request.state.user


def require_role(*roles: Role):
    allowed = {r.value for r in roles}

    def dep(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in allowed:
            raise Forbidden("FORBIDDEN", "您的角色沒有此功能的權限")
        return user

    return dep
