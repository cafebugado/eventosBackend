import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("info", "INFO"),
        ("Info", "INFO"),
        (" info ", "INFO"),
        ("debug", "DEBUG"),
    ],
)
def test_log_level_normalization(value: str, expected: str) -> None:
    settings = Settings(
        LOG_LEVEL=value,
        ENVIRONMENT="development",
    )

    assert settings.LOG_LEVEL == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Production", "production"),
        ("PREVIEW", "preview"),
        (" DEVELOPMENT ", "development"),
    ],
)
def test_environment_normalization(value: str, expected: str) -> None:
    settings = Settings(
        LOG_LEVEL="INFO",
        ENVIRONMENT=value,
    )

    assert settings.ENVIRONMENT == expected


def test_invalid_environment_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        Settings(
            LOG_LEVEL="INFO",
            ENVIRONMENT="staging",
        )


def test_invalid_log_level_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        Settings(
            LOG_LEVEL="TRACE",
            ENVIRONMENT="development",
        )


@pytest.fixture
def sem_env(monkeypatch):
    # Isola os testes do .env local e de variáveis da máquina.
    for name in ("LOG_LEVEL", "LOG_FORMAT", "LOG_SQL", "ENVIRONMENT", "VERCEL_ENV"):
        monkeypatch.delenv(name, raising=False)


def _settings(**kwargs: object) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("environment", "expected"),
    [("development", "DEBUG"), ("preview", "INFO"), ("production", "INFO")],
)
def test_log_level_padrao_depende_do_ambiente(sem_env, environment: str, expected: str) -> None:
    assert _settings(ENVIRONMENT=environment).effective_log_level == expected


def test_log_level_vazio_usa_o_padrao_do_ambiente(sem_env) -> None:
    settings = _settings(ENVIRONMENT="production", LOG_LEVEL="  ")

    assert settings.LOG_LEVEL is None
    assert settings.effective_log_level == "INFO"


def test_log_level_explicito_prevalece(sem_env) -> None:
    assert _settings(ENVIRONMENT="development", LOG_LEVEL="warning").effective_log_level == "WARNING"


@pytest.mark.parametrize(
    ("environment", "log_format", "expected"),
    [
        ("development", "auto", "console"),
        ("preview", "auto", "json"),
        ("production", "auto", "json"),
        ("development", " JSON ", "json"),
        ("production", "Console", "console"),
    ],
)
def test_log_format_efetivo(sem_env, environment: str, log_format: str, expected: str) -> None:
    settings = _settings(ENVIRONMENT=environment, LOG_FORMAT=log_format)

    assert settings.effective_log_format == expected


def test_log_format_invalido_raises_validation_error(sem_env) -> None:
    with pytest.raises(ValidationError):
        _settings(LOG_FORMAT="texto")


@pytest.mark.parametrize(
    ("environment", "log_sql", "expected"),
    [
        ("development", True, True),
        ("development", False, False),
        ("preview", True, False),
        ("production", True, False),
    ],
)
def test_log_sql_so_vale_em_development(sem_env, environment: str, log_sql: bool, expected: bool) -> None:
    assert _settings(ENVIRONMENT=environment, LOG_SQL=log_sql).log_sql_enabled is expected
