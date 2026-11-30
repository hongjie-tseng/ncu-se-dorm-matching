"""業務錯誤：Service 拋出，統一轉成「明確原因 + 處理方式」的 JSON 回應。"""
from fastapi import Request
from fastapi.responses import JSONResponse


class BusinessError(Exception):
    status_code = 400

    def __init__(self, code: str, message: str, hint: str | None = None, details: dict | None = None):
        self.code, self.message, self.hint, self.details = code, message, hint, details or {}
        super().__init__(message)


class NotFound(BusinessError):
    status_code = 404


class Forbidden(BusinessError):
    status_code = 403


class Conflict(BusinessError):
    status_code = 409


async def business_error_handler(_: Request, exc: BusinessError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "hint": exc.hint, "details": exc.details},
    )
