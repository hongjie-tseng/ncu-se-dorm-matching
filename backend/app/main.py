import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer

from app.api.staff import admin, dev, stats
from app.api.student import router as student_router
from app.core.config import get_settings
from app.core.errors import BusinessError, business_error_handler
from app.core.security import AuthMiddleware

logging.basicConfig(level=logging.INFO)

settings = get_settings()
# 驗證實際由 AuthMiddleware 處理；這裡宣告 Bearer scheme 只是讓 Swagger /docs 出現 Authorize 按鈕
app = FastAPI(title=settings.app_name, version="0.1.0",
              dependencies=[Depends(HTTPBearer(auto_error=False))])

# Middleware 執行順序：後加的先執行 → CORS 在最外層
app.add_middleware(AuthMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(BusinessError, business_error_handler)

app.include_router(student_router)
app.include_router(admin)
app.include_router(dev)
app.include_router(stats)
