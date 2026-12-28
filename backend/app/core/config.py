from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-before-production"  # noqa: S105 (refused in production)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENV: str = "development"  # "production" turns on strict checks
    DATABASE_URL: str = "sqlite+aiosqlite:///./dev.db"
    SECRET_KEY: str = DEV_SECRET
    SESSION_HOURS: int = 8
    COOKIE_SECURE: bool | None = None  # defaults to True in production
    ALLOW_SIGNUP: bool = True
    SEED_DEMO: bool = False
    DEMO_PASSWORD: str = "demo-password-123"  # noqa: S105 (demo only)
    TRUST_PROXY: bool = False  # read the client IP from X-Forwarded-For

    STORAGE_DIR: str = "storage"
    MAX_UPLOAD_MB: int = 20
    ANALYSES_PER_HOUR: int = 30
    RUN_WORKER: bool = True  # run background jobs inside the API process
    WORKER_CONCURRENCY: int = 3  # jobs at once per API process (PostgreSQL only)
    METRICS_TOKEN: str | None = None  # /metrics is off until this is set

    APP_URL: str = "http://localhost:3000"  # used in emailed links
    SMTP_HOST: str | None = None  # optional; STARTTLS
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    MAIL_FROM: str = "VentureLens <no-reply@example.com>"

    OIDC_ISSUER: str | None = None  # single sign-on; needs all three
    OIDC_CLIENT_ID: str | None = None
    OIDC_CLIENT_SECRET: str | None = None
    OIDC_NAME: str = "single sign-on"  # shown on the button
    # Microsoft Entra sends no email_verified claim. Set true only for a provider limited to
    # your own organisation, where nobody can register an address they do not own.
    OIDC_TRUST_EMAIL: bool = False

    S3_BUCKET: str | None = None  # unset: files stay in STORAGE_DIR
    S3_ENDPOINT_URL: str | None = None  # for non-AWS storage
    S3_REGION: str | None = None

    VOYAGE_API_KEY: str | None = None  # unset: keyword search only
    EMBEDDING_MODEL: str = "voyage-4"

    ANTHROPIC_API_KEY: str | None = None
    LLM_MODEL: str = "claude-opus-5-6"
    LLM_EFFORT: str = "medium"

    @property
    def sso_enabled(self) -> bool:
        # Accounts are matched by email. With open sign-up, a stranger could register someone's
        # address first and receive them into the stranger's firm, so the two never run together.
        configured = self.OIDC_ISSUER and self.OIDC_CLIENT_ID and self.OIDC_CLIENT_SECRET
        return bool(configured) and not self.ALLOW_SIGNUP

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production if self.COOKIE_SECURE is None else self.COOKIE_SECURE

    @property
    def database_url(self) -> str:
        url = self.DATABASE_URL
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+asyncpg://" + url[len(prefix):]
        return url

    @model_validator(mode="after")
    def refuse_weak_production_config(self):
        if self.is_production:
            if self.SECRET_KEY == DEV_SECRET or len(self.SECRET_KEY) < 32:
                raise ValueError("Set SECRET_KEY to a random value of 32+ characters in production.")
            if self.SEED_DEMO:
                raise ValueError("SEED_DEMO must be off in production.")
        return self


settings = Settings()
