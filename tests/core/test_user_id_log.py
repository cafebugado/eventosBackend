import json

import structlog
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.middleware import RequestIdMiddleware
from app.core.security import CurrentUser, get_current_user, get_optional_user
from tests.conftest import make_token


def _build_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)
    logger = structlog.get_logger("rota.teste")

    @app.get("/privado")
    async def privado(user: CurrentUser = Depends(get_current_user)) -> dict[str, str]:
        logger.info("dentro.da.rota")
        return {"id": user.id}

    @app.get("/opcional")
    async def opcional(user: CurrentUser | None = Depends(get_optional_user)) -> dict[str, str | None]:
        logger.info("dentro.da.rota")
        return {"id": user.id if user else None}

    @app.get("/publico")
    async def publico() -> dict[str, str]:
        logger.info("dentro.da.rota")
        return {"ok": "sim"}

    return app


def _logs(capsys) -> dict[str, dict]:
    out = capsys.readouterr().out
    entries = [json.loads(line) for line in out.splitlines() if line.strip()]
    return {e["event"]: e for e in entries if e["event"] in ("dentro.da.rota", "http.request.completed")}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_rota_autenticada_leva_user_id_em_todos_os_logs(json_logging, capsys) -> None:
    token, user_id = make_token()

    response = TestClient(_build_app()).get("/privado", headers=_auth(token))

    assert response.status_code == 200
    logs = _logs(capsys)
    assert logs["dentro.da.rota"]["user_id"] == user_id
    assert logs["http.request.completed"]["user_id"] == user_id


def test_usuario_opcional_com_token_valido_leva_user_id(json_logging, capsys) -> None:
    token, user_id = make_token()

    TestClient(_build_app()).get("/opcional", headers=_auth(token))

    logs = _logs(capsys)
    assert logs["dentro.da.rota"]["user_id"] == user_id
    assert logs["http.request.completed"]["user_id"] == user_id


def test_usuario_opcional_sem_token_nao_tem_user_id(json_logging, capsys) -> None:
    TestClient(_build_app()).get("/opcional")

    for entry in _logs(capsys).values():
        assert "user_id" not in entry


def test_token_invalido_nao_tem_user_id(json_logging, capsys) -> None:
    response = TestClient(_build_app()).get("/privado", headers=_auth("token-invalido"))

    assert response.status_code == 401
    assert "user_id" not in _logs(capsys)["http.request.completed"]


def test_rota_publica_nao_tem_user_id(json_logging, capsys) -> None:
    TestClient(_build_app()).get("/publico")

    for entry in _logs(capsys).values():
        assert "user_id" not in entry


def test_user_id_nao_vaza_para_a_requisicao_seguinte(json_logging, capsys) -> None:
    client = TestClient(_build_app())
    token, _ = make_token()

    client.get("/privado", headers=_auth(token))
    capsys.readouterr()
    client.get("/publico")

    for entry in _logs(capsys).values():
        assert "user_id" not in entry
