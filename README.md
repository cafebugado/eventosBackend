# Backend Eventos

API REST em Python (FastAPI) que concentra toda a logica de negocio da agenda de eventos,
usando o Supabase apenas como Postgres (conexao direta), Auth (JWT) e Storage.

## Stack

- FastAPI + Pydantic v2
- SQLAlchemy 2.0 (async) + asyncpg
- Alembic (migrations)
- PyJWT (validacao de JWT do Supabase Auth)
- httpx (integracao GitHub)
- supabase-py (Storage, com Service Role Key)
- Pytest + pytest-asyncio + httpx.AsyncClient
- ruff (lint + formatacao) + mypy
- Pillow (otimizacao de imagens para WebP)
- structlog, Sentry e OpenTelemetry (observabilidade)
- Docker / docker-compose

## Arquitetura

```
Router (FastAPI) -> Service (regra de negocio) -> Repository (queries) -> Model (SQLAlchemy)
                              |
                          Schema (Pydantic)
```

- `app/routers`: endpoints HTTP, dependencias de auth/RBAC.
- `app/api/deps.py`: providers de services para injecao via `Depends` (hoje usados nas
  rotas de tags; os demais routers ainda instanciam o service no endpoint).
- `app/services`: regras de negocio (slug, recomendacoes, RBAC de papeis, etc.).
- `app/repositories`: acesso a dados via SQLAlchemy, sem regra de negocio.
- `app/models`: entidades SQLAlchemy mapeando as 10 tabelas existentes no Supabase.
- `app/schemas`: DTOs Pydantic de entrada/saida.
- `app/rbac`: enum de papeis, matriz de permissoes e dependencies (`require_role`,
  `require_permission`).
- `app/integrations`: cliente Supabase (`supabase_client.py`), Storage (upload/remocao de
  imagens, convertidas para WebP com cache de 1 ano), Auth (login por senha/OAuth) e
  cliente GitHub (com cache em memoria de 5 min).
- `app/core`: configuracao, seguranca (JWT), logging, telemetria, middleware de request id
  e rate limit.
- `app/utils`: geracao de slug (`slug.py`) e parsing de `data_evento` DD/MM/YYYY
  (`event_date.py`) — compativeis com `src/utils/slug.js` e `src/utils/eventDate.js`
  do frontend —, alem de otimizacao de imagem (`image.py`) e validadores.

## Configuracao

Copie `.env.example` para `.env` e preencha:

- `SUPABASE_URL`: URL do projeto. Usada pelo Storage/Auth e para montar a URL do JWKS
  que valida os tokens.
- `SUPABASE_SERVICE_ROLE_KEY`: chave privilegiada usada pelo Storage e pelo Auth.
- `SUPABASE_STORAGE_BUCKET`: bucket das imagens (padrao `imagens`).
- `SUPABASE_JWT_SECRET`: existe na config, mas hoje nao e usada (a validacao de JWT e
  feita via JWKS; veja "Autenticacao e RBAC").
- `DATABASE_URL`: conexao direta ao Postgres do Supabase via `asyncpg`.
- `GITHUB_TOKEN`, `GITHUB_REPO`, `GITHUB_REPO_BACKEND`: integracao com a API do GitHub.
- `OAUTH_REDIRECT_URL`: para onde o Supabase redireciona apos o login social.
- `CORS_ORIGINS`: lista separada por virgula das origens do frontend.
- `SENTRY_DSN`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS`,
  `SERVICE_NAME`, `ENVIRONMENT` (na Vercel vem de `VERCEL_ENV`) e `LOG_LEVEL`:
  observabilidade (veja a secao "Observabilidade").

### Obtendo o `.env` rapidamente (devs do time)

As credenciais reais de desenvolvimento ficam centralizadas no repositorio privado
`cafebugado/backendeventos-env` (apenas arquivos `.env`, sem codigo). Pre-requisitos:
acesso de leitura a esse repositorio (peca a quem administra o projeto) e estar logado
no GitHub CLI (`gh auth login`).

Com isso, basta rodar:

```bash
./scripts/fetch-env.ps1   # Windows
./scripts/fetch-env.sh    # Linux/Mac
```

O script clona/atualiza o repo de env e copia `dev.env` para `.env` na raiz do projeto
(perguntando antes de sobrescrever um `.env` local diferente). Use `-Up` (PowerShell) ou
`--up` (Bash) para já subir `docker compose up --build` em seguida. Para atualizar depois
de uma rotacao de credenciais, edite o arquivo `dev.env` no repo `backendeventos-env` e
peca para o time rodar o script novamente.

> Nota de seguranca: versionar segredos em texto puro, mesmo em repositorio privado, nao
> e ideal a longo prazo. Mantenha o acesso restrito a devs ativos e rotacione as
> credenciais (`SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `GITHUB_TOKEN`) sempre
> que alguem sair do time.

## Autenticacao e RBAC

- Os usuarios ficam no **Supabase Auth**. O backend expoe `/auth/*` (login por senha,
  cadastro, OAuth GitHub/Google, troca e reset de senha), que conversa com o Supabase.
- Rotas protegidas recebem `Authorization: Bearer <access_token>`. O backend valida o token
  localmente com a chave publica do **JWKS** do Supabase
  (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`), algoritmo **ES256**, audience
  `authenticated`, e extrai o `user_id` (`sub`).
- Papeis (`super_admin` > `admin` > `moderador` > `participante`) ficam na tabela
  `user_roles`. Todo usuario novo (cadastro ou primeiro login OAuth) recebe
  `participante`, que tambem e o papel usado quando o usuario nao tem linha em
  `user_roles`.
- Como o backend conecta com credenciais privilegiadas (bypass RLS), toda autorizacao e
  feita em Python (`app/rbac/permissions.py`), via `require_role(...)` e
  `require_permission(...)`.
- `admin` so pode atribuir/remover o papel `moderador` e nao pode alterar papeis de
  `admin`/`super_admin`. `super_admin` gerencia qualquer papel.
- Eventos criados por `participante` entram como `em_analise` e precisam ser aprovados
  (`/approve`) ou recusados com motivo (`/reject`) por `admin`/`super_admin`.
- Rate limit (por IP): login 10/min, cadastro e reset de senha 5/min, rotas do GitHub
  30/min.

## Decisoes registradas

- **`data_evento` permanece `TEXT` (formato `DD/MM/YYYY`)** na v1, para compatibilidade
  com os dados existentes. Validado via regex no Pydantic. Migracao para `DATE` nativo
  pode ser feita depois via Alembic + backfill.
- **Auditoria via triggers SQL existentes**: `audit_log` continua sendo populada pelos
  triggers do Postgres (migrations 001-018 do Supabase). O backend expoe apenas leitura
  (`GET /audit-logs`, `GET /audit-logs/users`). Para o trigger saber quem fez a mudanca,
  cada sessao de banco grava o usuario autenticado em `app.current_user_id`
  (`app/db/session.py`).
- **Fallback de coluna `status` ausente** (presente no JS antigo) **nao foi portado** —
  a tabela `eventos` ja possui a coluna `status` (migration 016).
- **OG tags e sitemap**: implementados em `/og` e `/sitemap.xml` consultando o backend
  diretamente (substituem `api/og.ts`/`api/sitemap.ts`, que podem ser mantidos como proxy
  fino na Vercel Edge se desejado).
- **Schema do banco**: as tabelas ja existem no Supabase (criadas pelas migrations SQL
  001-018). A revisao Alembic `0001_baseline` nao executa DDL; apos configurar
  `DATABASE_URL`, rode `alembic stamp 0001` para sincronizar o historico sem recriar
  tabelas. Novas evolucoes de schema devem ser criadas como revisoes a partir da
  baseline (hoje vao ate a `0007`).

## Observabilidade

- **structlog** — logs estruturados em JSON (sempre ativo).
- **Sentry** — rastreamento de erros (stack trace, contexto da requisicao). Ativo se
  `SENTRY_DSN` estiver preenchida.
- **OpenTelemetry → Grafana Cloud** — tracing distribuido e performance por endpoint.
  Ativo se `OTEL_EXPORTER_OTLP_ENDPOINT` estiver preenchida.
- **`X-Request-ID`** — toda resposta traz um `request_id`, que tambem aparece em todo log
  da requisicao e na tag do Sentry.

O endpoint `GET /health` tambem verifica a conexao com o banco antes de responder.

Veja o passo a passo completo (como configurar, onde fica o codigo, como verificar
que cada ferramenta esta funcionando) em
[docs/OBSERVABILIDADE.md](docs/OBSERVABILIDADE.md).

## Rodando localmente

### Com Docker

```bash
docker compose up --build
```

A API sobe em `http://localhost:8000` (`/docs` para o Swagger UI) e um Postgres local em
`localhost:5432` (para desenvolvimento; em produção `DATABASE_URL` aponta para o Postgres
do Supabase).

### Sem Docker

```bash
python -m venv .venv
.venv/Scripts/activate  # ou source .venv/bin/activate no Linux/Mac
pip install -e ".[dev]"
cp .env.example .env  # preencha as variaveis
uvicorn app.main:app --reload
```

## Testes e qualidade

Os mesmos comandos que o CI roda:

```bash
ruff check app tests
ruff format --check app tests
mypy app
pytest --cov=app --cov-report=term-missing   # cobertura minima: 55%
```

Para corrigir a formatacao, rode `ruff format app tests`. Com o pre-commit instalado
(veja [CONTRIBUTING.md](CONTRIBUTING.md)), o `ruff check --fix` e o `ruff format` rodam
sozinhos a cada commit.

Os testes de integracao usam SQLite em memoria (via `aiosqlite`) e geram tokens com uma
chave EC de teste, mockando o cliente JWKS. Nao dependem do Supabase real.

## Endpoints principais

Consulte `/docs` (Swagger) apos subir a API. Resumo por dominio:

| Dominio | Prefixo | RBAC |
|---|---|---|
| Auth | `/auth/*` | publico (login, cadastro, OAuth, reset de senha); `/me` e `/update-password` autenticados |
| Eventos | `/events` | leitura publica (`/published`, `/upcoming`, `/stats/public`, `/slug/*`, `/by-period/*`, `/recommended`); demais rotas exigem papel autenticado; `/approve` e `/reject` so `admin`/`super_admin` |
| Tags | `/tags`, `/events/{id}/tags`, `/events/tags-map` | leitura publica; escrita exige `canManageTags`/`canDeleteTags`; `PUT /events/{id}/tags` exige `canCreateEvents` (participante so no proprio evento) |
| Usuarios/Papeis | `/users/*` | `/me/*` autenticado; `GET /users` so `super_admin`; moderadores e atribuicao `admin`/`super_admin` |
| Comunidades | `/communities` | leitura publica; escrita exige `canManageComunidades` |
| Galeria | `/gallery/albums`, `/gallery/photos` | leitura publica; escrita exige `canManageGaleria` |
| Dashboard | `/dashboard/summary` | autenticado; o conteudo varia conforme o papel |
| Contribuidores | `/contributors` | leitura publica; escrita exige `canManageContributors` |
| Auditoria | `/audit-logs` | `admin`/`super_admin` |
| GitHub | `/github/*` | publico, com rate limit (30/min) e cache de 5 min |
| Meta | `/health`, `/og`, `/sitemap.xml` | publico |

## Contribuindo

Fluxo de branches (`main`/`develop` e branches `feat/`, `fix/`, `hotfix/` etc.), padrao de
commits (Conventional Commits via Commitizen), regras de PR (sem PRs de fork) e checklist
estao descritos em [CONTRIBUTING.md](CONTRIBUTING.md).

## Migracao incremental do frontend

O frontend deve passar a consumir esta API no lugar de `@supabase/supabase-js` para
operacoes de negocio, mantendo o Supabase apenas para login/sessao (`authService.js`).
Recomenda-se uma feature flag (`VITE_USE_PYTHON_BACKEND`) para alternar gradualmente cada
servico, permitindo rollback rapido por dominio.
