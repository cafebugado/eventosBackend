import logging

import pytest
import structlog

from app.core.config import settings
from app.core.logging import HANDLER_NAME, setup_logging


def _reset_logging() -> None:
    root = logging.getLogger()
    for h in list(root.handlers):
        if h.get_name() == HANDLER_NAME:
            root.removeHandler(h)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


@pytest.fixture
def json_logging(capsys, monkeypatch):
    # capsys vem ANTES: o handler captura sys.stdout na criação
    monkeypatch.setattr(settings, "SERVICE_NAME", "svc-teste")
    monkeypatch.setattr(settings, "ENVIRONMENT", "preview")
    setup_logging("INFO")
    yield
    _reset_logging()


@pytest.fixture
def console_logging(capsys, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LOG_FORMAT", "auto")
    setup_logging("DEBUG")
    yield
    _reset_logging()
