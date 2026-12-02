import json
import logging

import pytest
import structlog

from app.core.log_redaction import MASK, mask_emails, mask_sensitive_data


def _mask(**event: object) -> dict:
    return dict(mask_sensitive_data(None, "info", dict(event)))


def _lines(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.strip()]


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "senha",
        "nova_senha",
        "senha_atual",
        "token",
        "access_token",
        "refresh_token",
        "Authorization",
        "apikey",
        "api_key",
        "client_secret",
        "SUPABASE_SERVICE_ROLE_KEY",
        "cookie",
    ],
)
def test_chave_sensivel_vira_mascara(key: str) -> None:
    assert _mask(**{key: "valor-secreto"})[key] == MASK


def test_chave_sensivel_mascara_qualquer_tipo_de_valor() -> None:
    entry = _mask(token={"a": 1}, senha=123, password=None)

    assert entry == {"token": MASK, "senha": MASK, "password": MASK}


def test_campos_comuns_nao_mudam() -> None:
    event = {
        "event": "http.request.completed",
        "request_id": "abc-123",
        "user_id": "8f14e45f-ceea-467f-a0e6-1b5f1a6b1c2d",
        "status_code": 200,
        "duration_ms": 1.5,
        "path": "/events",
    }

    assert _mask(**event) == event


def test_dicts_e_listas_aninhados() -> None:
    entry = _mask(
        payload={
            "nome": "Fulano",
            "credenciais": {"senha": "123", "email": "fulano@exemplo.com"},
            "tokens": [{"access_token": "abc"}],
        },
        destinatarios=["ana@exemplo.com", "bruno@exemplo.com.br"],
        par=("x", "carla@exemplo.com"),
    )

    assert entry["payload"] == {
        "nome": "Fulano",
        "credenciais": {"senha": MASK, "email": "f***@exemplo.com"},
        "tokens": MASK,
    }
    assert entry["destinatarios"] == ["a***@exemplo.com", "b***@exemplo.com.br"]
    assert entry["par"] == ("x", "c***@exemplo.com")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Falha para fulano@exemplo.com", "Falha para f***@exemplo.com"),
        ("a.b+tag@sub.dominio.com.br;", "a***@sub.dominio.com.br;"),
        ("dois: x@a.io e yy@b.io", "dois: x***@a.io e y***@b.io"),
        ("sem e-mail aqui @usuario", "sem e-mail aqui @usuario"),
    ],
)
def test_mascara_emails_em_texto(text: str, expected: str) -> None:
    assert mask_emails(text) == expected


def test_log_da_stdlib_sai_mascarado(json_logging, capsys) -> None:
    logging.getLogger("x").warning(
        "Falha ao enviar para %s", "fulano@exemplo.com", extra={"senha": "123", "tentativa": 2}
    )

    (entry,) = _lines(capsys)
    assert entry["event"] == "Falha ao enviar para f***@exemplo.com"
    assert entry["senha"] == MASK
    assert entry["tentativa"] == 2


def test_log_do_structlog_sai_mascarado(json_logging, capsys) -> None:
    structlog.get_logger("x").info("auth.login", email="fulano@exemplo.com", password="123")

    (entry,) = _lines(capsys)
    assert entry["email"] == "f***@exemplo.com"
    assert entry["password"] == MASK


def test_traceback_sai_mascarado(json_logging, capsys) -> None:
    try:
        raise ValueError("usuario fulano@exemplo.com nao encontrado")
    except ValueError:
        logging.getLogger("x").exception("falhou")

    (entry,) = _lines(capsys)
    assert "fulano@exemplo.com" not in entry["exception"]
    assert "f***@exemplo.com" in entry["exception"]
