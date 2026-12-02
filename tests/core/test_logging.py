import json
import logging

import structlog

from app.core.config import settings
from app.core.logging import HANDLER_NAME, setup_logging


def _lines(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def test_stdlib_e_structlog_saem_em_json(json_logging, capsys):
    structlog.contextvars.bind_contextvars(request_id="abc-123")

    logging.getLogger("x.stdlib").info("via stdlib", extra={"foo": "bar"})
    structlog.get_logger("x.structlog").info("via structlog", foo="bar")

    stdlib_log, structlog_log = _lines(capsys)
    for entry in (stdlib_log, structlog_log):
        assert entry["request_id"] == "abc-123"
        assert entry["foo"] == "bar"
        assert entry["level"] == "INFO"
        assert entry["service"] == "svc-teste"
        assert entry["environment"] == "preview"
        assert "timestamp" in entry
    assert stdlib_log["logger"] == "x.stdlib"
    assert structlog_log["logger"] == "x.structlog"


def test_excecao_sai_com_traceback(json_logging, capsys):
    try:
        raise ValueError("algo deu errado")
    except ValueError:
        logging.getLogger("x").exception("falhou")
        structlog.get_logger("y").exception("falhou")

    entries = _lines(capsys)

    assert len(entries) == 2

    for entry in entries:
        assert entry["level"] == "ERROR"
        assert "ValueError: algo deu errado" in entry["exception"]


def test_setup_logging_idempotente(json_logging):
    setup_logging("INFO")
    ours = [h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]
    assert len(ours) == 1


def test_color_message_do_uvicorn_nao_vai_para_o_json(json_logging, capsys):
    logging.getLogger("uvicorn.error").info(
        "Started server process", extra={"color_message": "\x1b[36mStarted\x1b[0m"}
    )

    (entry,) = _lines(capsys)
    assert entry["event"] == "Started server process"
    assert "color_message" not in entry


def test_console_e_legivel_e_sem_json(console_logging, capsys):
    structlog.contextvars.bind_contextvars(request_id="abc-123")
    structlog.get_logger("x").debug("evento.criado", evento_id=42)

    out = capsys.readouterr().out
    assert "evento.criado" in out
    assert "evento_id=42" in out
    assert "request_id=abc-123" in out
    # capsys não é um terminal: sem códigos de cor
    assert "\x1b[" not in out
    assert not out.lstrip().startswith("{")


def test_console_mostra_traceback(console_logging, capsys):
    try:
        raise ValueError("algo deu errado")
    except ValueError:
        logging.getLogger("x").exception("falhou")

    out = capsys.readouterr().out
    assert "Traceback" in out
    assert "ValueError: algo deu errado" in out


def test_console_tambem_remove_color_message(console_logging, capsys):
    logging.getLogger("uvicorn.error").info("Started", extra={"color_message": "colorido"})

    assert "colorido" not in capsys.readouterr().out


def test_bibliotecas_barulhentas_ficam_em_info(console_logging):
    assert logging.getLogger().level == logging.DEBUG
    for name in ("httpcore", "asyncio", "hpack", "PIL"):
        assert logging.getLogger(name).level == logging.INFO


def test_log_sql_liga_o_sqlalchemy_em_development(console_logging, monkeypatch):
    monkeypatch.setattr(settings, "LOG_SQL", True)
    setup_logging("DEBUG")

    assert logging.getLogger("sqlalchemy.engine").level == logging.INFO


def test_log_sql_desligado_por_padrao(console_logging):
    assert logging.getLogger("sqlalchemy.engine").level == logging.WARNING


def test_log_sql_ignorado_fora_de_development(json_logging, capsys, monkeypatch):
    monkeypatch.setattr(settings, "LOG_SQL", True)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    setup_logging("INFO")

    assert logging.getLogger("sqlalchemy.engine").level == logging.WARNING
    (entry,) = _lines(capsys)
    assert entry["event"] == "logging.log_sql_ignorado"
    assert entry["level"] == "WARNING"
