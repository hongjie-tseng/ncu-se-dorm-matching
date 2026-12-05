from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "校園宿舍適性配對與室友媒合系統"
    database_url: str = "postgresql+psycopg://dorm:dorm@localhost:5432/dorm"
    redis_url: str = "redis://localhost:6379/0"
    # true = Celery 任務在同一個程序內同步執行（整合測試用；正式環境保持 false，交給 Worker 背景執行）
    celery_task_always_eager: bool = False

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30          # 短效 JWT

    # 校內 Portal（OAuth 2.0 / SSO）
    sso_authorize_url: str = "https://portal.example.edu/oauth/authorize"
    sso_token_url: str = "https://portal.example.edu/oauth/token"
    sso_userinfo_url: str = "https://portal.example.edu/oauth/userinfo"
    sso_client_id: str = ""
    sso_client_secret: str = ""
    sso_redirect_uri: str = "https://dorm.example.edu/api/auth/callback"

    # 校務系統（學籍 API）
    registrar_base_url: str = "https://registrar.example.edu/api"
    registrar_api_key: str = ""

    # 開發時可用假的 SSO 與學籍系統
    use_mock_external: bool = True
    # 假 Portal 的密碼（只在 USE_MOCK_EXTERNAL=true 時使用；本系統資料庫不存密碼）
    mock_student_password: str = "student123"
    mock_admin_password: str = "admin123"
    mock_dev_password: str = "dev123"

    # Email（選配）
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "dorm@example.edu"

    cors_origins: list[str] = ["http://localhost:5173"]
    # 每個來源 IP 每分鐘的請求上限。管理員「批次核准」會一筆一筆送出，太低會被擋
    rate_limit_per_minute: int = 600

    # 當學年度（民國年），每年由系統管理者更新設定
    current_academic_year: int = 115

    # 期限提醒提前多久（小時）
    reminder_hours_before: int = 24

    # 通知與錯誤訊息中的時間以此時區顯示（資料庫一律存 UTC）。台灣無日光節約時間，固定 UTC+8
    display_utc_offset_hours: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
