import logging
import sys

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

from app.core.config import settings

HANDLER_NAME = "app-stdout"

# Bibliotecas que despejam detalhes de protocolo em DEBUG. Ficam em INFO mesmo quando o
# LOG_LEVEL é DEBUG, para o log de desenvolvimento continuar útil.
_NOISY_LOGGERS = (
    "asyncio",
    "h2",
    "hpack",
    "httpcore",
    "multipart",
    "PIL",
    "python_multipart",
    "watchfiles",
)


class _DynamicStdout:
    # Resolve sys.stdout a cada escrita, e não na criação do handler.
    # Garante que o log siga o stdout atual mesmo se ele for trocado depois do
    # setup (captura do pytest, redirecionamentos do runtime).

    def write(self, message: str) -> int:
        return sys.stdout.write(message)

    def flush(self) -> None:
        sys.stdout.flush()

    def isatty(self) -> bool:
        return sys.stdout.isatty()


def _uppercase_level(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    level = event_dict.get("level")
    if isinstance(level, str):
        event_dict["level"] = level.upper()
    return event_dict


def _add_static_fields(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict.setdefault("service", settings.SERVICE_NAME)
    event_dict.setdefault("environment", settings.ENVIRONMENT)
    return event_dict


def _drop_color_message(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    # O uvicorn manda a mesma mensagem com códigos ANSI no extra "color_message".
    # Só polui o log: o texto limpo já está em "event".
    event_dict.pop("color_message", None)
    return event_dict


def _build_processors(log_format: str) -> tuple[list[Processor], list[Processor]]:
    """Retorna (processors compartilhados, processors de renderização) do formato."""
    base: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
    ]

    if log_format == "console":
        # Leitura humana: hora local curta, nível em minúsculo (o ConsoleRenderer colore
        # pelo nome em minúsculo) e sem service/environment, que não mudam em dev.
        shared: list[Processor] = [*base, structlog.processors.TimeStamper(fmt="%H:%M:%S", utc=False)]
        render: list[Processor] = [
            # O ConsoleRenderer formata o traceback a partir de exc_info.
            structlog.dev.ConsoleRenderer(colors=_DynamicStdout().isatty()),
        ]
        return shared, render

    shared = [
        *base,
        _uppercase_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _add_static_fields,
    ]
    render = [
        structlog.processors.format_exc_info,  # -> "exception"
        structlog.processors.JSONRenderer(),
    ]
    return shared, render


def setup_logging(level: int | str | None = None, log_format: str | None = None) -> None:
    log_level = level if level is not None else settings.effective_log_level
    fmt = log_format if log_format is not None else settings.effective_log_format

    shared_processors, render_processors = _build_processors(fmt)

    # Caminho 1: logs nativos do structlog mas NÃO renderiza.
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Ponto ÚNICO de renderização (caminho 2 entra pela foreign_pre_chain).
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=[*shared_processors, structlog.stdlib.ExtraAdder(), _drop_color_message],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            *render_processors,
        ],
    )

    handler = logging.StreamHandler(_DynamicStdout())
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    # Idempotência: remove só o NOSSO handler de chamadas anteriores
    for h in list(root.handlers):
        if h.get_name() == HANDLER_NAME:
            root.removeHandler(h)
    root.addHandler(handler)
    root.setLevel(log_level)

    # uvicorn.access fica silenciado: o http.request.completed (middleware)
    # é a única linha de acesso, com request_id, status_code e duration_ms.
    for name in ("uvicorn", "uvicorn.error"):
        uv = logging.getLogger(name)
        uv.handlers.clear()
        uv.propagate = True

    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.addHandler(logging.NullHandler())
    access.propagate = False

    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.INFO)

    # O SQLAlchemy deixa o logger "sqlalchemy" em WARNING por padrão. Em INFO, o
    # "sqlalchemy.engine" loga cada query com os parâmetros, por isso só em development.
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if settings.log_sql_enabled else logging.WARNING
    )
    if settings.LOG_SQL and not settings.log_sql_enabled:
        structlog.get_logger(__name__).warning(
            "logging.log_sql_ignorado",
            motivo="LOG_SQL só tem efeito com ENVIRONMENT=development",
            environment=settings.ENVIRONMENT,
        )
