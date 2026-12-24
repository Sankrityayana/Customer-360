from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Failing here means the process never starts, which is better than failing on the first
    # request in front of someone.
    # Absolute, not ".env": a relative path resolves against the working directory, so the same
    # command works from the repository root and fails from anywhere else.
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[3] / ".env"), extra="ignore"
    )

    database_url: str = Field(min_length=1)
    database_url_direct: str | None = None
    jwt_secret: str = Field(min_length=32)
    # Empty means no cross-origin access at all, which is the normal deployment: the frontend
    # proxies /api, so the browser never calls this service from another origin. Requiring it
    # forced the frontend's URL to exist before the API could start.
    cors_origins: list[str] = Field(default_factory=list)
    app_env: str = "development"
    access_token_minutes: int = 15
    # How many proxies sit in front of the API: 1 for the Next dev server, 2 for Vercel -> Render.
    trusted_proxy_hops: int = 1
    # Set in production: the frontend adds it, so a direct caller cannot forge X-Forwarded-For.
    proxy_secret: str | None = None
    refresh_token_days: int = 14
    # Attachments live outside the database. "local" writes to a directory; "supabase" uses a
    # private Storage bucket, which is what a deployed instance needs.
    storage_backend: str = "local"
    storage_dir: str = "/tmp/customer360-attachments"
    supabase_url: str | None = None
    supabase_service_key: str | None = None
    storage_bucket: str = "case-attachments"

    @model_validator(mode="after")
    def database_must_be_postgres(self):
        # Tests run on SQLite for speed; anything else must point at Postgres, so a misconfigured
        # deployment fails at startup rather than writing to a file nobody backs up.
        if self.app_env != "test" and not self.database_url.startswith("postgresql"):
            raise ValueError("database_url must be a postgresql URL unless app_env is test")
        # The same reasoning for attachments: a deployed instance has no durable disk, so the
        # local backend would accept uploads and lose them on the next restart.
        if self.app_env == "production" and self.storage_backend == "local":
            raise ValueError("storage_backend must not be local in production")
        if self.storage_backend == "supabase" and not (
            self.supabase_url and self.supabase_service_key
        ):
            raise ValueError("supabase storage needs supabase_url and supabase_service_key")
        return self

    @property
    def migration_url(self) -> str:
        # Supabase's pooler is fine for queries and unreliable for DDL, so migrations take the
        # direct connection when one is configured.
        return self.database_url_direct or self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
