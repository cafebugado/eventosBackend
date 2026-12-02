import io
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core.logging import setup_logging
from app.integrations import github, supabase_storage
from app.models.evento import Evento
from app.models.galeria import GaleriaAlbum
from app.rbac.roles import Role
from tests.conftest import make_token, set_user_role

EVENTO_PAYLOAD = {
    "nome": "Meetup Python",
    "data_evento": "25/12/2026",
    "horario": "19:00",
    "dia_semana": "Sexta",
    "link": "https://example.com",
}


def _events(capsys, name: str) -> list[dict]:
    out = capsys.readouterr().out
    entries = [json.loads(line) for line in out.splitlines() if line.strip()]
    return [e for e in entries if e["event"] == name]


async def _as(db_session: AsyncSession, role: Role) -> tuple[dict[str, str], str]:
    token, user_id = make_token()
    await set_user_role(db_session, user_id, role)
    return {"Authorization": f"Bearer {token}"}, user_id


async def _evento(db_session: AsyncSession, status: str = "em_analise") -> Evento:
    evento = Evento(**EVENTO_PAYLOAD, slug="meetup-python", status=status)
    db_session.add(evento)
    await db_session.commit()
    return evento


async def test_evento_criado(json_logging, capsys, client: AsyncClient, db_session: AsyncSession):
    headers, user_id = await _as(db_session, Role.PARTICIPANTE)

    response = await client.post("/events", json=EVENTO_PAYLOAD, headers=headers)

    assert response.status_code == 201
    (entry,) = _events(capsys, "evento.criado")
    assert entry["evento_id"] == response.json()["id"]
    assert entry["status"] == "em_analise"
    assert entry["user_id"] == user_id
    assert entry["level"] == "INFO"


async def test_evento_atualizado_loga_so_os_nomes_dos_campos(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession
):
    headers, _ = await _as(db_session, Role.SUPER_ADMIN)
    evento = await _evento(db_session, status="publicado")

    response = await client.put(
        f"/events/{evento.id}", json={"descricao": "texto livre do evento"}, headers=headers
    )

    assert response.status_code == 200
    (entry,) = _events(capsys, "evento.atualizado")
    assert entry["evento_id"] == str(evento.id)
    assert entry["campos"] == ["descricao"]
    assert "texto livre do evento" not in json.dumps(entry)


@pytest.mark.parametrize(
    ("acao", "body", "evento_log"),
    [
        ("approve", None, "evento.aprovado"),
        ("reject", {"motivo": "Faltam dados do local do evento"}, "evento.recusado"),
    ],
)
async def test_revisao_de_evento(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession, acao, body, evento_log
):
    headers, _ = await _as(db_session, Role.ADMIN)
    evento = await _evento(db_session)

    response = await client.post(f"/events/{evento.id}/{acao}", json=body, headers=headers)

    assert response.status_code == 200
    (entry,) = _events(capsys, evento_log)
    assert entry["evento_id"] == str(evento.id)


async def test_evento_recusado_nao_loga_o_motivo(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession
):
    headers, _ = await _as(db_session, Role.ADMIN)
    evento = await _evento(db_session)
    motivo = "Faltam dados do local do evento"

    await client.post(f"/events/{evento.id}/reject", json={"motivo": motivo}, headers=headers)

    (entry,) = _events(capsys, "evento.recusado")
    assert entry["motivo_tamanho"] == len(motivo)
    assert motivo not in json.dumps(entry)


async def test_evento_publicado_e_removido(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession
):
    headers, _ = await _as(db_session, Role.SUPER_ADMIN)
    evento = await _evento(db_session, status="rascunho")
    evento_id = str(evento.id)

    assert (await client.post(f"/events/{evento_id}/publish", headers=headers)).status_code == 200
    assert (await client.delete(f"/events/{evento_id}", headers=headers)).status_code == 204

    out = capsys.readouterr().out
    entries = [json.loads(line) for line in out.splitlines() if line.strip()]
    nomes = [e["event"] for e in entries if e.get("evento_id") == evento_id]
    assert nomes == ["evento.publicado", "evento.removido"]


async def test_usuario_papel_alterado_e_removido(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession
):
    headers, ator_id = await _as(db_session, Role.SUPER_ADMIN)
    alvo_id = str(uuid.uuid4())

    response = await client.put(f"/users/{alvo_id}/role", json={"role": "moderador"}, headers=headers)
    assert response.status_code == 200
    (alterado,) = _events(capsys, "usuario.papel_alterado")

    response = await client.delete(f"/users/{alvo_id}/role", headers=headers)
    assert response.status_code == 204
    (removido,) = _events(capsys, "usuario.papel_removido")

    for entry in (alterado, removido):
        assert entry["alvo_user_id"] == alvo_id
        assert entry["ator_papel"] == "super_admin"
        assert entry["user_id"] == ator_id
    assert alterado["papel_novo"] == "moderador"


async def test_galeria_foto_enviada_por_url(
    json_logging, capsys, client: AsyncClient, db_session: AsyncSession
):
    headers, _ = await _as(db_session, Role.ADMIN)
    album = GaleriaAlbum()
    db_session.add(album)
    await db_session.commit()

    response = await client.post(
        f"/gallery/albums/{album.id}/photos/url",
        json={"url": "https://example.com/foto.jpg"},
        headers=headers,
    )

    assert response.status_code == 201
    (entry,) = _events(capsys, "galeria.foto_enviada")
    assert entry["album_id"] == str(album.id)
    assert entry["foto_id"] == response.json()["id"]
    assert entry["origem"] == "url"


async def test_login_falhou_sem_email(json_logging, capsys, client: AsyncClient):
    with patch(
        "app.services.auth_service.sign_in_with_password",
        new=AsyncMock(side_effect=UnauthorizedError("Credenciais invalidas")),
    ):
        response = await client.post(
            "/auth/login", json={"email": "fulano@exemplo.com", "password": "errada"}
        )

    assert response.status_code == 401
    out = capsys.readouterr().out
    assert "fulano" not in out
    assert "errada" not in out
    (entry,) = (json.loads(line) for line in out.splitlines() if '"auth.login_falhou"' in line)
    assert entry["level"] == "WARNING"
    assert entry["motivo"] == "credenciais_invalidas"


async def test_github_api_falhou(json_logging, capsys):
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(HTTPException):
            await github._get(http, "https://api.github.com/repos/org/repo?per_page=5")

    (entry,) = _events(capsys, "github.api_falhou")
    assert entry["level"] == "WARNING"
    assert entry["status_code"] == 404
    assert entry["github_path"] == "/repos/org/repo"


def test_github_cache_hit_em_debug(json_logging, capsys, monkeypatch):
    setup_logging("DEBUG")
    monkeypatch.setattr(github, "_cache", {})

    assert github._cache_get("repo_stats:org/repo") is None
    github._cache_set("repo_stats:org/repo", {"stars": 1})
    assert github._cache_get("repo_stats:org/repo") == {"stars": 1}

    (entry,) = _events(capsys, "github.cache_hit")
    assert entry["level"] == "DEBUG"
    assert entry["cache_key"] == "repo_stats:org/repo"


def test_storage_upload_em_debug(json_logging, capsys, monkeypatch):
    setup_logging("DEBUG")
    client = MagicMock()
    client.storage.from_.return_value.get_public_url.return_value = "https://cdn.test/x.webp"
    monkeypatch.setattr(supabase_storage, "get_supabase_client", lambda: client)

    buffer = io.BytesIO()
    Image.new("RGB", (400, 400), "white").save(buffer, format="PNG")
    png = buffer.getvalue()

    url = supabase_storage._upload_file_sync("eventos", "foto.png", png, "image/png")

    assert url == "https://cdn.test/x.webp"
    (entry,) = _events(capsys, "storage.upload")
    assert entry["level"] == "DEBUG"
    assert entry["path"].startswith("eventos/")
    assert entry["tamanho_original"] == len(png)
    assert entry["otimizada"] is True
    assert entry["tamanho_final"] < len(png)
    assert entry["content_type"] == "image/webp"
    assert entry["duracao_ms"] >= 0
