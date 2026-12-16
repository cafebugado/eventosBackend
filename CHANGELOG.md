## v1.0.0 (2026-12-09)

### Feat

- **middleware**: registra o request id no app e expoe X-Request-ID no CORS
- **middleware**: adiciona middleware ASGI de request id
- **logging**: emitir logs stdlib e structlog em JSON via ProcessorFormatter
- **.env.example**: add SERVICE_NAME, ENVIRONMENT and LOG_LEVEL
- **storage**: comprime imagens para webp e aplica cache longo no upload
- **events**: adiciona endpoints publicos de stats e galeria
- **dashboard**: adiciona endpoint consolidado de resumo do painel
- **events**: adiciona endpoint de metricas agregadas de eventos
- **eventos**: adiciona filtro por intervalo de datas e busca por data ISO
- **rbac**: restringe escrita em comunidades e galeria para participante
- **eventos**: adiciona motivo de recusa ao revisar evento
- **eventos**: permite participante editar evento proprio
- **eventos**: adiciona fluxo de aprovação de eventos
- **eventos**: filtra eventos pelo criador
- **eventos**: adiciona filtro por data na listagem
- **eventos**: adiciona paginação no endpoint
- **eventos**: impede cadastro de eventos duplicados
- **observabilidade**: adiciona logs estruturados, tracing distribuido e health check com banco
- **auditoria**: retorna nome, sobrenome e email do usuario na listagem de logs
- **auth**: exige senha atual para confirmar troca de senha
- **perfil**: expande perfil do usuario com dados pessoais, profissionais e provider de login
- adiciona scripts para sincronizar .env via repositorio privado de credenciais
- **auth**: adiciona registro por email, OAuth GitHub/Google e role participante
- incluir nome, sobrenome e email na listagem de usuarios
- valida tokens JWT do Supabase via JWKS com ES256
- adiciona rota de login com autenticacao via Supabase

### Fix

- **deps**: atualiza pillow, pyjwt e pydantic-settings por seguranca
- corrige imports do script de imagens
- corrige importações do cliente Supabase
- **observability**: alinhe configurações e identificação do serviço
- **middleware**: gravar request_id na chave 'request_id' do scope state
- **rotas**: corrige ordem de include_router que bloqueava /events/tags-map
- **deploy**: remove rewrite catch-all que quebrava rotas na Vercel
- **tipagem**: corrige erros de mypy nas consultas de metricas de eventos
- **auditoria**: propaga usuario autenticado para triggers de audit_log
- **events**: normaliza dia da semana e adiciona percentual nas metricas
- **eventos**: ordena proximos eventos por data e retorna 5 registros
- **eventos**: reenvia evento recusado para analise ao ser editado
- **alembic**: desabilita prepared statements na conexao de migrations
- **eventos**: restringe eventos do participante ao proprio usuario
- **eventos**: corrige paginação com eventos antigos
- **eventos**: bloqueia data_evento no passado na criacao e atualizacao
- **db**: desativa cache de prepared statements do asyncpg para evitar erro com pgbouncer
- **github**: trata erros da API do GitHub e retorna 502 ao invés de 500 sem CORS
- **eventos**: ignora registros invalidos na listagem em vez de quebrar tudo
- **telemetria**: remove instrumentacao automatica do FastAPI via OpenTelemetry
- **deps**: fixa versoes exatas no requirements.txt para evitar divergencia entre ambientes
- **deps**: adiciona dependencias de observabilidade faltantes no requirements.txt
- **cors**: adiciona localhost:4200 ao default de origens permitidas
- **auth**: adiciona redirect_to no OAuth para redirecionar ao frontend correto
- **auth**: corrige ordem de definição dos schemas para resolver NameError no import

### Refactor

- **tags**: use dependency injection for services
- **observability**: consolide logs e testes do request-id
- **logging**: silencia uvicorn.access em favor do http.request.completed
- **telemetry**: move sentry_sdk.init para telemetry.py
- **integrations**: rename get_storage_client to get_supabase_client

### Perf

- **eventos**: otimiza pool de conexao, upload de imagem e paginacao
- **auth**: reduz latencia do login unificando queries e usando cliente async
