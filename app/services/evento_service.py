import unicodedata
import uuid
from datetime import date

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.integrations.supabase_storage import remove_by_public_url, upload_file
from app.models.evento import Evento
from app.rbac.roles import Role
from app.repositories.evento_repository import EventoRepository
from app.repositories.tag_repository import TagRepository
from app.schemas.evento import (
    CidadeCount,
    DiaSemanaCount,
    EventoCreate,
    EventoDateFilter,
    EventoMetrics,
    EventoPublicStats,
    EventoStats,
    EventoStatus,
    EventoUpdate,
    EventoWithTags,
    ModalidadeCount,
    MonthlyCount,
    PeriodoCount,
    StatusCount,
    TagCount,
)
from app.utils.event_date import get_iso_week, get_iso_year, parse_event_date, parse_event_time
from app.utils.slug import generate_slug, resolve_unique_slug

logger = structlog.get_logger(__name__)

REVIEW_ROLES = {Role.SUPER_ADMIN, Role.ADMIN}
REVIEW_STATUSES = {"em_analise", "recusado"}

DIAS_SEMANA_ORDEM = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"]


def _normalize_dia_semana(valor: str | None) -> str | None:
    if not valor:
        return None
    texto = valor.strip().lower()
    texto = texto.removesuffix("-feira").strip()
    texto_sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    for dia in DIAS_SEMANA_ORDEM:
        dia_sem_acento = "".join(
            c for c in unicodedata.normalize("NFD", dia.lower()) if unicodedata.category(c) != "Mn"
        )
        if texto_sem_acento == dia_sem_acento:
            return dia
    return None


class EventoService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = EventoRepository(db)
        self.tag_repo = TagRepository(db)

    async def get_events(
        self,
        limit: int | None = None,
        offset: int = 0,
        created_by: uuid.UUID | None = None,
        pending_first: bool = False,
    ) -> list[Evento]:
        return await self.repo.list_all(
            limit=limit,
            offset=offset,
            created_by=created_by,
            pending_first=pending_first,
        )

    async def get_events_page(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        status: EventoStatus | None = None,
        date_filter: EventoDateFilter | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        search: str | None = None,
        created_by: uuid.UUID | None = None,
        pending_first: bool = False,
    ) -> tuple[list[Evento], int]:
        return await self.repo.list_filtered(
            page=page,
            page_size=page_size,
            status=status,
            date_filter=date_filter,
            date_from=date_from,
            date_to=date_to,
            search=search,
            created_by=created_by,
            pending_first=pending_first,
        )

    async def get_published_events(self, limit: int | None = None, offset: int = 0) -> list[Evento]:
        return await self.repo.list_by_status("publicado", limit=limit, offset=offset)

    async def get_event_by_id(self, event_id: uuid.UUID) -> Evento:
        evento = await self.repo.get_by_id(event_id)
        if evento is None:
            raise NotFoundError("Evento nao encontrado")
        return evento

    async def get_event_by_slug_or_id(self, slug_or_id: str) -> Evento:
        evento = await self.repo.get_by_slug(slug_or_id)
        if evento is not None:
            return evento

        try:
            event_id = uuid.UUID(slug_or_id)
        except ValueError as exc:
            raise NotFoundError("Evento nao encontrado") from exc

        evento = await self.repo.get_by_id(event_id)
        if evento is None:
            raise NotFoundError("Evento nao encontrado")
        return evento

    async def _resolve_slug(self, nome: str, exclude_id: uuid.UUID | None = None) -> str:
        base = generate_slug(nome)
        used = await self.repo.list_slugs_starting_with(base, exclude_id=exclude_id)
        return resolve_unique_slug(base, used)

    async def _ensure_unique_name(self, nome: str, exclude_id: uuid.UUID | None = None) -> None:
        existing = await self.repo.get_by_nome(nome, exclude_id=exclude_id)
        if existing is not None:
            raise ConflictError("Ja existe um evento cadastrado com este nome")

    async def create_event(
        self,
        data: EventoCreate,
        created_by: uuid.UUID | None = None,
        actor_role: Role | None = None,
    ) -> Evento:
        await self._ensure_unique_name(data.nome)
        slug = await self._resolve_slug(data.nome)
        payload = data.model_dump()
        if actor_role == Role.PARTICIPANTE:
            payload["status"] = "em_analise"
        evento = await self.repo.create(Evento(**payload, slug=slug, created_by=created_by))
        logger.info("evento.criado", evento_id=str(evento.id), status=evento.status)
        return evento

    async def update_event(
        self,
        event_id: uuid.UUID,
        data: EventoUpdate,
        actor_id: uuid.UUID | None = None,
        actor_role: Role | None = None,
    ) -> Evento:
        evento = await self.get_event_by_id(event_id)
        update_data = data.model_dump(exclude_unset=True)
        self._ensure_can_update_event(evento, update_data, actor_id, actor_role)

        if actor_role == Role.PARTICIPANTE and evento.status in ("publicado", "recusado"):
            update_data["status"] = "em_analise"
            update_data["motivo_recusa"] = None

        if "nome" in update_data:
            await self._ensure_unique_name(update_data["nome"], exclude_id=event_id)
            if update_data["nome"] != evento.nome:
                update_data["slug"] = await self._resolve_slug(update_data["nome"], exclude_id=event_id)

        for key, value in update_data.items():
            setattr(evento, key, value)

        evento = await self.repo.update(evento)
        # So os nomes dos campos: os valores podem ter texto livre.
        logger.info(
            "evento.atualizado", evento_id=str(event_id), campos=sorted(update_data), status=evento.status
        )
        return evento

    def _ensure_can_update_event(
        self,
        evento: Evento,
        update_data: dict,
        actor_id: uuid.UUID | None,
        actor_role: Role | None,
    ) -> None:
        if actor_role in (Role.MODERADOR, Role.PARTICIPANTE) and evento.created_by != actor_id:
            raise ForbiddenError("Voce so pode editar eventos criados pela propria conta")

        if actor_role in REVIEW_ROLES:
            return

        new_status = update_data.get("status")
        if evento.status == "em_analise" or (new_status is not None and new_status in REVIEW_STATUSES):
            raise ForbiddenError("Eventos em revisao devem ser analisados por admin ou super_admin")

    async def delete_event(self, event_id: uuid.UUID) -> None:
        evento = await self.get_event_by_id(event_id)
        await self.repo.delete(evento)
        logger.info("evento.removido", evento_id=str(event_id))

    async def publish_event(self, event_id: uuid.UUID) -> Evento:
        evento = await self.get_event_by_id(event_id)
        if evento.status == "em_analise":
            raise ForbiddenError("Eventos em analise devem ser aprovados pela revisao")
        evento.status = "publicado"
        evento = await self.repo.update(evento)
        logger.info("evento.publicado", evento_id=str(event_id))
        return evento

    async def approve_event(self, event_id: uuid.UUID) -> Evento:
        evento = await self.get_event_by_id(event_id)
        evento.status = "publicado"
        evento.motivo_recusa = None
        evento = await self.repo.update(evento)
        logger.info("evento.aprovado", evento_id=str(event_id))
        return evento

    async def reject_event(self, event_id: uuid.UUID, motivo: str) -> Evento:
        evento = await self.get_event_by_id(event_id)
        evento.status = "recusado"
        evento.motivo_recusa = motivo
        evento = await self.repo.update(evento)
        # O motivo e texto livre (pode citar pessoas): fica so o tamanho.
        logger.info("evento.recusado", evento_id=str(event_id), motivo_tamanho=len(motivo))
        return evento

    async def get_events_by_period(self, periodo: str) -> list[Evento]:
        published = await self.repo.list_by_status("publicado")
        return [e for e in published if e.periodo == periodo]

    async def get_upcoming_events(self, limit: int = 5) -> list[Evento]:
        published = await self.repo.list_by_status("publicado")
        today = date.today()

        upcoming = []
        for evento in published:
            event_date = parse_event_date(evento.data_evento)
            if event_date is not None and event_date >= today:
                upcoming.append((event_date, evento))

        upcoming.sort(key=lambda item: (item[0], parse_event_time(item[1].horario)))
        return [evento for _, evento in upcoming[:limit]]

    async def get_event_stats(self) -> EventoStats:
        eventos = await self.repo.list_all()
        return EventoStats(
            total=len(eventos),
            publicados=sum(1 for e in eventos if e.status == "publicado"),
            rascunhos=sum(1 for e in eventos if e.status == "rascunho"),
            noturno=sum(1 for e in eventos if e.periodo == "Noturno"),
            diurno=sum(1 for e in eventos if e.periodo == "Diurno"),
        )

    async def get_public_event_stats(self) -> EventoPublicStats:
        eventos = await self.repo.list_all()
        publicados = [e for e in eventos if e.status == "publicado"]
        return EventoPublicStats(
            total_publicados=len(publicados),
            noturno=sum(1 for e in publicados if e.periodo == "Noturno"),
            diurno=sum(1 for e in publicados if e.periodo == "Diurno"),
        )

    async def get_event_metrics(
        self, *, date_from: str | None = None, date_to: str | None = None
    ) -> EventoMetrics:
        por_dia_semana = await self.repo.count_by_dia_semana(date_from=date_from, date_to=date_to)
        por_periodo = await self.repo.count_by_periodo(date_from=date_from, date_to=date_to)
        por_modalidade = await self.repo.count_by_modalidade(date_from=date_from, date_to=date_to)
        por_cidade = await self.repo.count_by_cidade(date_from=date_from, date_to=date_to)
        por_status = await self.repo.count_by_status(date_from=date_from, date_to=date_to)
        evolucao_mensal = await self.repo.count_by_month(date_from=date_from, date_to=date_to)
        top_tags = await self.tag_repo.get_top_tags(date_from=date_from, date_to=date_to)
        min_date, max_date = await self.repo.get_date_bounds(date_from=date_from, date_to=date_to)

        total_eventos = sum(total for _, total in por_status)

        media_eventos_por_semana = 0.0
        if total_eventos > 0 and min_date and max_date:
            first = date.fromisoformat(min_date)
            last = date.fromisoformat(max_date)
            semanas = max((last - first).days / 7, 1)
            media_eventos_por_semana = round(total_eventos / semanas, 2)

        return EventoMetrics(
            total_eventos=total_eventos,
            media_eventos_por_semana=media_eventos_por_semana,
            por_dia_semana=self._build_dia_semana_counts(por_dia_semana, total_eventos),
            por_periodo=[
                PeriodoCount(periodo=periodo or "Não informado", total=total)
                for periodo, total in por_periodo
            ],
            por_modalidade=[
                ModalidadeCount(modalidade=modalidade or "Não informado", total=total)
                for modalidade, total in por_modalidade
            ],
            por_cidade=[
                CidadeCount(cidade=cidade, estado=estado, total=total)
                for cidade, estado, total in por_cidade
                if cidade is not None
            ],
            por_status=[StatusCount(status=status_, total=total) for status_, total in por_status],
            top_tags=[
                TagCount(tag_id=tag_id, nome=nome, cor=cor, total=total)
                for tag_id, nome, cor, total in top_tags
            ],
            evolucao_mensal=[
                MonthlyCount(ano_mes=ano_mes, total=total) for ano_mes, total in evolucao_mensal
            ],
        )

    def _build_dia_semana_counts(
        self, por_dia_semana: list[tuple[str | None, int]], total_eventos: int
    ) -> list[DiaSemanaCount]:
        totais_por_dia = {dia: 0 for dia in DIAS_SEMANA_ORDEM}
        for dia_bruto, total in por_dia_semana:
            dia_canonico = _normalize_dia_semana(dia_bruto)
            if dia_canonico is not None:
                totais_por_dia[dia_canonico] += total

        return [
            DiaSemanaCount(
                dia_semana=dia,
                total=totais_por_dia[dia],
                percentual=(
                    round(totais_por_dia[dia] / total_eventos * 100, 1) if total_eventos > 0 else 0.0
                ),
            )
            for dia in DIAS_SEMANA_ORDEM
        ]

    async def get_recommended_events(self, event_id: uuid.UUID, limit: int = 3) -> list[EventoWithTags]:
        current_event = await self.get_event_by_id(event_id)
        today = date.today()

        published = await self.repo.list_by_status("publicado")
        tags_map = await self.tag_repo.get_event_tags_map()

        current_tags = {tag.id for tag in tags_map.get(current_event.id, [])}
        current_event_date = parse_event_date(current_event.data_evento)

        candidates = []
        for evento in published:
            if evento.id == current_event.id:
                continue
            event_date = parse_event_date(evento.data_evento)
            if event_date is None or event_date < today:
                continue
            candidates.append((evento, event_date))

        def sort_key(item: tuple[Evento, date]) -> tuple[bool, bool, int]:
            evento, event_date = item
            evento_tags = {tag.id for tag in tags_map.get(evento.id, [])}
            has_tag_match = bool(current_tags & evento_tags)

            same_week = False
            if current_event_date is not None:
                same_week = get_iso_week(event_date) == get_iso_week(current_event_date) and get_iso_year(
                    event_date
                ) == get_iso_year(current_event_date)

            days_away = (event_date - today).days
            return (not has_tag_match, not same_week, days_away)

        candidates.sort(key=sort_key)

        results = []
        for evento, _ in candidates[:limit]:
            evento_dict = {c.name: getattr(evento, c.name) for c in evento.__table__.columns}
            evento_dict["tags"] = tags_map.get(evento.id, [])
            results.append(EventoWithTags.model_validate(evento_dict))

        return results

    async def upload_event_image(
        self, event_id: uuid.UUID, filename: str, content: bytes, content_type: str | None
    ) -> Evento:
        evento = await self.get_event_by_id(event_id)
        url = await upload_file("eventos", filename, content, content_type)
        evento.imagem = url
        return await self.repo.update(evento)

    async def delete_event_image(self, event_id: uuid.UUID) -> Evento:
        evento = await self.get_event_by_id(event_id)
        if evento.imagem:
            await remove_by_public_url(evento.imagem)
            evento.imagem = None
            evento = await self.repo.update(evento)
        return evento
