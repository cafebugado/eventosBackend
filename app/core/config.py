from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "imagens"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"

    # GitHub
    GITHUB_TOKEN: str = ""
    GITHUB_REPO: str = "cafebugado/agendas_eventos"
    GITHUB_REPO_BACKEND: str = "cafebugado/backendEventos"

    # Observability
    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _normaliza_log_level(cls, value: object) -> object:
        # Vazio (ex.: "LOG_LEVEL=" no .env) vale como "não definido": usa o padrão do ambiente.
        if isinstance(value, str):
            return value.strip().upper() or None
        return value

    @field_validator("ENVIRONMENT", "LOG_FORMAT", mode="before")
    @classmethod
    def _normaliza_minusculo(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    SENTRY_DSN: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_EXPORTER_OTLP_HEADERS: str = ""
    SERVICE_NAME: str = "backend-eventos"
    ENVIRONMENT: Literal["development", "preview", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("ENVIRONMENT", "VERCEL_ENV"),
    )
    # None = padrão do ambiente: DEBUG em development, INFO nos demais (ver effective_log_level).
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] | None = None
    # auto = console (legível, colorido) em development e JSON nos demais.
    LOG_FORMAT: Literal["auto", "json", "console"] = "auto"
    # Loga o SQL gerado pelo SQLAlchemy. Só tem efeito em development (o SQL leva parâmetros).
    LOG_SQL: bool = False

    # OAuth
    OAUTH_REDIRECT_URL: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:4200"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def effective_log_level(self) -> str:
        if self.LOG_LEVEL is not None:
            return self.LOG_LEVEL
        return "DEBUG" if self.ENVIRONMENT == "development" else "INFO"

    @property
    def effective_log_format(self) -> Literal["json", "console"]:
        if self.LOG_FORMAT != "auto":
            return self.LOG_FORMAT
        return "console" if self.ENVIRONMENT == "development" else "json"

    @property
    def log_sql_enabled(self) -> bool:
        return self.LOG_SQL and self.ENVIRONMENT == "development"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.SUPABASE_URL}/auth/v1/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
