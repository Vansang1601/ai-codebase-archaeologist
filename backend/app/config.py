from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelProfile(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=160)
    base_url: str
    api_key: SecretStr = SecretStr("")
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=16, le=32000)
    timeout: int = Field(default=45, ge=1, le=300)
    allow_source_data: bool = False

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        url = urlsplit(value)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.fragment or url.query:
            raise ValueError("A model profile requires an HTTP(S) base URL without credentials or a query")
        return value.rstrip("/")

    @property
    def local(self) -> bool:
        return urlsplit(self.base_url).hostname in {"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"}



class Settings(BaseSettings):
    # Cơ sở dữ liệu
    database_url: str = Field(
        default="postgresql+psycopg://archaeologist:archaeologist@localhost:5432/archaeologist",
        description="Chuỗi kết nối PostgreSQL",
    )
    cors_origins: str = "http://localhost:3000"
    public_url: str = ""
    log_level: str = "INFO"

    # Cấu hình LLM chuẩn hóa
    llm_provider: str = "openai_compatible"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_profiles: dict[str, ModelProfile] = Field(default_factory=dict)
    llm_task_profiles: dict[str, str] = Field(default_factory=dict)
    llm_temperature: float = 0.2
    llm_max_tokens: int = 2048
    llm_timeout: int = 45
    llm_timeout_seconds: int = 45
    llm_max_concurrent: int = Field(default=4, ge=1, le=64)
    llm_max_queue: int = Field(default=8, ge=0, le=512)
    llm_queue_timeout: float = Field(default=4, gt=0, le=30)
    min_evidence_score: float = 0.08

    # Xác thực & Phiên đăng nhập
    environment: str = "development"
    allow_dev_login: bool = True
    auth_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_ssl: bool = False
    llm_context_tokens: int = Field(default=2048, ge=512, le=131072)
    worker_stale_seconds: int = 300
    backend_internal_secret: str = ""

    # OAuth Login (GitHub / Google) - hỗ trợ cả tên mới và tên cũ
    auth_github_id: str = ""
    auth_github_secret: str = ""
    auth_google_id: str = ""
    auth_google_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""

    # Thùng rác & Hàng đợi phân tích
    trash_retention_days: int = 30
    analysis_max_concurrent: int = 1

    # Giới hạn tốc độ đăng nhập
    max_login_attempts: int = 5
    rate_limit_window_seconds: int = 60
    allowed_email_domains: str = ""

    # GitHub App (kết nối kho mã riêng tư)
    github_app_id: str = ""
    github_app_client_id: str = ""
    github_app_client_secret: str = ""
    github_app_private_key: str = ""
    github_app_slug: str = ""
    github_webhook_secret: str = ""
    oauth_registered_origins: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    @field_validator(
        "llm_temperature",
        "llm_max_tokens",
        "llm_timeout",
        "llm_timeout_seconds",
        "min_evidence_score",
        "max_login_attempts",
        "rate_limit_window_seconds",
        "trash_retention_days",
        "analysis_max_concurrent",
        mode="before",
    )
    @classmethod
    def _empty_num_to_default(cls, v, info):
        if v == "" or v is None:
            return cls.model_fields[info.field_name].default
        return v

    @field_validator("database_url")
    @classmethod
    def _validate_db_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Lỗi cấu hình: Thiếu biến DATABASE_URL. Vui lòng kiểm tra file .env.")
        return v.strip()

    @field_validator("llm_provider")
    @classmethod
    def _validate_provider(cls, v: str) -> str:
        val = (v or "mock").strip().lower()
        allowed = {"openai_compatible", "mock", "custom"}
        if val not in allowed:
            raise ValueError(
                f"Lỗi cấu hình: LLM_PROVIDER='{v}' không hợp lệ. Chỉ chấp nhận: {', '.join(sorted(allowed))}."
            )
        return val

    @field_validator("llm_temperature")
    @classmethod
    def _validate_temperature(cls, v: float) -> float:
        if not (0.0 <= v <= 2.0):
            raise ValueError("Lỗi cấu hình: LLM_TEMPERATURE phải nằm trong khoảng 0.0 đến 2.0.")
        return v

    @field_validator(
        "public_url",
        "cors_origins",
        "auth_secret",
        "backend_internal_secret",
        "auth_github_id",
        "auth_github_secret",
        "auth_google_id",
        "auth_google_secret",
        "github_client_id",
        "github_client_secret",
        "google_client_id",
        "google_client_secret",
        "oauth_registered_origins",
        "allowed_email_domains",
        mode="before",
    )
    @classmethod
    def _clean_secret_strings(cls, v):
        if v is None:
            return ""
        s = str(v).strip()
        if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
            s = s[1:-1].strip()
        return s

    @model_validator(mode="after")
    def _sync_aliases(self) -> "Settings":
        unknown = set(self.llm_task_profiles.values()) - self.llm_profiles.keys()
        if unknown:
            raise ValueError("Unknown model profile for an LLM task: " + ", ".join(sorted(unknown)))
        # Đồng bộ timeout và OAuth ID giữa tên mới (GITHUB_CLIENT_*) & tên cũ (AUTH_GITHUB_*)
        # Ưu tiên biến chuẩn mới (GITHUB_CLIENT_*, GOOGLE_CLIENT_*) để scripts/configure_oauth.py
        # không bị giá trị cũ ở AUTH_* che khuất.
        if self.llm_timeout != 45 and self.llm_timeout_seconds == 45:
            self.llm_timeout_seconds = self.llm_timeout
        elif self.llm_timeout_seconds != 45 and self.llm_timeout == 45:
            self.llm_timeout = self.llm_timeout_seconds
        if self.github_client_id:
            self.auth_github_id = self.github_client_id
        elif self.auth_github_id:
            self.github_client_id = self.auth_github_id
        if self.github_client_secret:
            self.auth_github_secret = self.github_client_secret
        elif self.auth_github_secret:
            self.github_client_secret = self.auth_github_secret
        if self.google_client_id:
            self.auth_google_id = self.google_client_id
        elif self.auth_google_id:
            self.google_client_id = self.auth_google_id
        if self.google_client_secret:
            self.auth_google_secret = self.google_client_secret
        elif self.auth_google_secret:
            self.google_client_secret = self.auth_google_secret
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


def _local_oauth(settings: Settings, root: Path) -> Settings:
    """When uvicorn runs inside backend/, read only missing local OAuth pairs.

    Do not let the root file replace runtime DB, session or LLM configuration.
    Never combine credentials from different sources.
    """
    local_env = root / ".env"
    if (
        settings.environment.lower() != "development"
        or Path.cwd().resolve() != (root / "backend").resolve()
        or not local_env.is_file()
    ):
        return settings
    raw = dotenv_values(local_env, encoding="utf-8-sig", interpolate=False)
    updates: dict[str, str] = {}
    for provider in ("github", "google"):
        prefix = provider.upper()
        canonical = (f"{prefix}_CLIENT_ID", f"{prefix}_CLIENT_SECRET")
        legacy = (f"AUTH_{prefix}_ID", f"AUTH_{prefix}_SECRET")
        fields = [key.lower() for key in (*canonical, *legacy)]
        if any(key in settings.model_fields_set or getattr(settings, key) for key in fields):
            continue
        for id_key, secret_key in (canonical, legacy):
            client = (raw.get(id_key) or "").strip()
            secret = (raw.get(secret_key) or "").strip()
            if client and secret:
                updates.update(dict(zip(fields, [client, secret, client, secret])))
                break
    return settings.model_copy(update=updates) if updates else settings


@lru_cache
def get_settings() -> Settings:
    return _local_oauth(Settings(), Path(__file__).resolve().parents[2])
