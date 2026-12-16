# Guia de contribuicao

Este documento descreve o fluxo de branches, o padrao de commits e o checklist de
qualidade usados neste repositorio. Vale para qualquer pessoa do time.

## Fluxo de branches

- **`main`** — producao. So recebe merge vindo de `develop` (ou de um `hotfix/*` em caso
  de correcao urgente). Protegida: exige Pull Request + CI verde, sem push direto.
- **`develop`** — integracao. Branch-base para novas features/correcoes. Tambem
  protegida: exige Pull Request + CI verde.
Branches de trabalho sao criadas a partir de `develop` e usam um prefixo alinhado aos
tipos do Conventional Commits:

- **`feat/<nome-curto>`** — nova funcionalidade.
- **`fix/<nome-curto>`** — correcao de bug.
- **`refactor/<nome-curto>`** — refatoracao sem mudanca de comportamento.
- **`perf/<nome-curto>`** — melhoria de performance.
- **`test/<nome-curto>`** — criacao ou ajuste de testes.
- **`ci/<nome-curto>`** — pipeline de CI (GitHub Actions).
- **`docs/<nome-curto>`** — documentacao.
- **`chore/<nome-curto>`** — tarefas de manutencao (dependencias, configuracao).
- **`hotfix/<nome-curto>`** — correcao urgente em producao, criada a partir de `main` e
  mergeada de volta em `main` **e** em `develop` (para nao perder a correcao na proxima
  release).

O prefixo oficial para funcionalidades e `feat/`. Branches antigas com `feature/` continuam
validas, mas branches novas devem usar `feat/`.

Fluxo tipico:

```bash
git checkout develop
git pull origin develop
git checkout -b feat/nome-da-feature
# ... commits ...
git push -u origin feat/nome-da-feature
# abrir PR para develop
```

### PRs de fork nao sao aceitas

Contribuicoes sao feitas apenas por membros do time, a partir de branches do proprio
repositorio `cafebugado/eventosBackend`. **PRs abertas a partir de fork nao sao aceitas.**

Motivos:
- todos do time tem acesso de escrita, entao o fork nao e necessario;
- a Vercel nao gera o preview deployment de PRs de fork sem autorizacao manual de um
  membro do time;
- branches no repositorio principal seguem as mesmas regras de CI e de revisao do resto
  do fluxo.

Tres camadas garantem a regra:

1. **Pull requests: Collaborators only** (*Settings > General > Features > Pull
   requests*): so colaboradores do repositorio conseguem abrir PR. Configuracao
   permanente.
2. **Interaction limits: Limit to repository collaborators** (*Settings > Moderation
   options > Interaction limits*): quem nao e colaborador nao consegue comentar, revisar,
   reagir nem abrir issue. Configuracao **temporaria**: a atual expira em **2027-06-10** e
   precisa ser renovada antes disso por um admin:

   ```bash
   gh api -X PUT repos/cafebugado/eventosBackend/interaction-limits \
     -f limit=collaborators_only -f expiry=six_months
   ```

   Depois de renovar, atualize a data acima.
3. **Job `same-repo` no CI** (check obrigatorio em `main` e `develop`): falha quando a PR
   vem de outro repositorio, e o merge fica bloqueado. O job nao faz checkout nem executa
   codigo da PR. E a barreira versionada no repositorio: cobre um colaborador abrindo PR a
   partir do proprio fork e o caso de as configuracoes acima serem desligadas por engano.

Para alguem novo contribuir (inclusive para revisar PRs), um admin precisa primeiro
convida-lo como colaborador do repositorio.

Se o seu clone aponta para um fork, troque o `origin` para o repositorio principal:

```bash
git remote set-url origin https://github.com/cafebugado/eventosBackend.git
git fetch origin
```

Deploy: a Vercel esta conectada diretamente ao repositorio GitHub. Push em `main` gera
deploy de producao; PRs e outras branches geram preview deployments automaticos. Nao ha
step de deploy no GitHub Actions — o CI cuida apenas do quality gate (lint, type-check,
testes, build da imagem Docker).

## Padrao de commits (Conventional Commits)

Commits devem seguir o formato:

```
tipo(escopo opcional): descricao curta no imperativo
```

Tipos aceitos: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`, `ci`,
`build`.

Exemplos (o historico do projeto ja segue esse padrao):

```
fix(rotas): corrige ordem de include_router que bloqueava /events/tags-map
feat(events): adiciona endpoints publicos de stats e galeria
chore(ci): adiciona job de validacao de commits
```

O CI valida automaticamente (job `commitlint`) que os commits de um Pull Request seguem
esse padrao, usando o [Commitizen](https://commitizen-tools.github.io/commitizen/).

### Configurando localmente (recomendado)

O extra `dev` do projeto ja inclui `commitizen` e `pre-commit`:

```bash
pip install -e ".[dev]"
pre-commit install --hook-type commit-msg --hook-type pre-commit
```

Isso ativa dois hooks locais:
- `commit-msg`: valida a mensagem do commit antes de aceitar (mesmo padrao do CI).
- `pre-commit`: roda `ruff --fix` e `ruff format` nos arquivos alterados. Se algum arquivo
  for reformatado, o commit para: revise, faca `git add` de novo e commite.

Para escrever a mensagem de forma guiada (opcional), use `cz commit` no lugar de
`git commit`.

## Versionamento e releases

O projeto usa versionamento semantico (`MAJOR.MINOR.PATCH`), calculado pelo Commitizen a
partir dos commits desde a ultima versao:

- `fix`, `refactor` e `perf` sobem o **patch** (1.0.0 -> 1.0.1);
- `feat` sobe o **minor** (1.0.0 -> 1.1.0);
- breaking change (`feat!:` ou rodape `BREAKING CHANGE:`) sobe o **major** (1.0.0 -> 2.0.0).

A versao fica em `pyproject.toml` (e e repetida em `app/main.py`, exibida no `/docs`). As
tags (`vX.Y.Z`) e as GitHub Releases sao criadas pelo workflow `release.yml`, nunca a mao.

### Como fazer uma release

1. Atualize a `develop` e as tags, e crie a branch de release:

   ```bash
   git checkout develop
   git pull origin develop
   git fetch --tags
   cz bump --dry-run          # mostra a proxima versao, sem alterar nada
   git checkout -b chore/release-vX.Y.Z
   ```

2. Gere a versao e o changelog, sem commit nem tag:

   ```bash
   cz bump --files-only --yes
   ```

   Isso atualiza `pyproject.toml`, `app/main.py` e `CHANGELOG.md`. Revise o trecho novo do
   `CHANGELOG.md` (pode ajustar o texto a mao) e commite:

   ```bash
   git add pyproject.toml app/main.py CHANGELOG.md
   git commit -m "chore(release): vX.Y.Z"
   ```

3. Abra o PR da branch para a `develop`.
4. Depois do merge, abra o PR `develop` -> `main`.
5. Quando o PR for mergeado na `main`, o workflow `release.yml` le a versao do
   `pyproject.toml`, cria a tag `vX.Y.Z` e a GitHub Release com as notas daquela versao do
   `CHANGELOG.md`. Se a tag ja existir (merge na `main` sem versao nova), ele nao faz nada.

Nao use `cz bump` sem `--files-only`: ele cria a tag localmente, num commit diferente do
que vai para a `main`.

Hotfix: a correcao vai para a `main` pelo `hotfix/*` e volta para a `develop`. Para gerar
uma versao de patch, faca o `cz bump --files-only` dentro da propria branch `hotfix/*`,
antes de abrir o PR para a `main`.

## Dependabot

O Dependabot (`.github/dependabot.yml`) abre PRs de atualizacao toda segunda-feira, as
09h, sempre contra a `develop`:

- `pip`: `pyproject.toml` e `requirements.txt`;
- `github-actions`: actions usadas em `.github/workflows`;
- `docker`: imagem base do `Dockerfile`;
- `pre-commit`: `rev` dos hooks do `.pre-commit-config.yaml`.

Atualizacoes minor/patch de cada ecossistema vem agrupadas num PR so; atualizacoes major
vem em PRs separados. Os commits ja seguem o padrao (`chore(deps): ...`), entao passam no
`commitlint`.

Como tratar os PRs:

- Seguem a mesma revisao de qualquer PR: CI verde e 1 aprovacao. Em atualizacao major,
  leia as notas de versao que o Dependabot anexa ao PR antes de aprovar.
- **ruff**: a versao fica fixada em dois lugares (`pyproject.toml` e
  `.pre-commit-config.yaml`), entao o Dependabot abre dois PRs para ela. Mergeie os dois
  juntos, para o hook e o CI continuarem formatando igual.
- **Excecoes configuradas** (`ignore` no `dependabot.yml`): o Dependabot nao propoe o
  SQLAlchemy 2.1 (muda a tipagem de `Select` e quebra o mypy; o `pyproject.toml` trava em
  `<2.1` ate a migracao) nem o `httpx` 0.29 (o `supabase` exige `httpx<0.29`). Ao resolver
  o motivo, remova a excecao correspondente.
- **Imagem `python` do `Dockerfile`**: trocar `python:3.12-slim` por outra versao muda o
  Python em que a API roda. So aceite junto com o `python-version` do CI. Se nao for a
  hora, feche o PR comentando `@dependabot ignore this minor version`.

Alertas de seguranca aparecem em *Security > Dependabot*. Os PRs automaticos de seguranca
ficam desligados de proposito: o GitHub os abre contra a branch padrao (`main`), o que
fura o fluxo `develop` -> `main`. Quando houver alerta, a correcao vem pela `develop` (ou
por um `hotfix/*`, se for urgente).

## Segredos e credenciais

O repositorio e publico: um segredo commitado fica no historico mesmo que seja apagado
depois. Por isso:

- Credenciais ficam so no `.env` local e nas variaveis da Vercel. O `.gitignore` ignora
  `.env` e `.env.*` (exceto `.env.example`, que so tem valores de exemplo).
- O **gitleaks** procura credenciais em duas etapas, com a mesma configuracao
  (`.gitleaks.toml`): as regras padrao dele (chaves de API, tokens etc.) mais uma regra
  para connection string do Postgres com senha (`DATABASE_URL`), que as regras padrao nao
  pegam.
  - **No commit** (hook do pre-commit): bloqueia o commit que contem um segredo. A
    primeira execucao demora alguns minutos, porque o pre-commit compila o gitleaks.
  - **No CI** (job `gitleaks`): repete a checagem nos commits do PR, porque o hook local
    pode ser pulado com `--no-verify`.
- No GitHub, o **secret scanning** e o **push protection** tambem estao ativos: o push
  com um segredo de provedor conhecido e recusado.

Se o gitleaks acusar um segredo **real**, considere-o comprometido: troque a credencial no
servico de origem e atualize a Vercel. So remover do commit nao basta se ele ja foi
enviado. Se for um falso positivo (um valor de exemplo), ajuste a lista de valores
permitidos no `.gitleaks.toml` no proprio PR.

## Checklist antes de abrir um Pull Request

- [ ] `ruff check app tests` sem erros.
- [ ] `ruff format --check app tests` sem erros (corrija com `ruff format app tests`).
- [ ] `mypy app` sem erros.
- [ ] `pytest --cov=app --cov-report=term-missing` passando (cobertura minima: 55%).
- [ ] Se houve mudanca de schema, incluir a revisao Alembic correspondente.
- [ ] Commits seguem Conventional Commits.
- [ ] Branch criada no `cafebugado/eventosBackend` com um dos prefixos acima (nao em fork).
- [ ] Titulo da PR no padrao Conventional Commits (ex.:
      `refactor(tags): injeta services via Depends (T08)`).
- [ ] PR aponta para `develop` (ou `main`, apenas em `hotfix/*`).
- [ ] Descricao do PR explica o que mudou e por que (o template do PR guia isso).
- [ ] Issue referenciada com `Refs #N` quando a PR resolve so parte dela, ou `Closes #N`
      quando resolve a issue inteira.

## Configuracao de branch protection (referencia)

As regras abaixo sao aplicadas via GitHub (Settings > Branches), tanto em `main` quanto
em `develop`:

- Exigir Pull Request antes de merge (minimo 1 aprovacao).
- Exigir que os status checks `same-repo`, `test`, `docker-build` e `commitlint` estejam
  verdes.
- Bloquear push direto e force-push/delete da branch.

Diferenca entre as duas branches:

- **`develop`**: exige que a branch do PR esteja atualizada com a base antes do merge
  (`strict`). E aqui que os PRs de feature se cruzam, entao o CI precisa rodar sobre a
  versao mais recente da `develop`.
- **`main`**: **nao** exige branch atualizada. Cada release (`develop` -> `main`) cria na
  `main` um commit de merge que nao existe na `develop`. Com o `strict` ligado, o release
  seguinte travaria em "This branch is out-of-date", e o botao **Update branch** falharia,
  porque a `develop` so aceita mudancas via PR. O commit de merge nao altera nenhum arquivo,
  entao nao ha risco em dispensar a regra. O CI do PR continua rodando sobre o resultado do
  merge com a `main`.

Por causa disso, **todo hotfix precisa ser levado tambem para a `develop`** (veja "Fluxo de
branches"). A regra de branch atualizada nao obriga mais ninguem a lembrar disso.

Se precisar aplicar/reconfigurar manualmente (requer permissao de admin no repositorio),
os comandos equivalentes via GitHub CLI sao:

```bash
# develop (strict=true)
gh api repos/cafebugado/eventosBackend/branches/develop/protection \
  --method PUT \
  -H "Accept: application/vnd.github+json" \
  -F required_status_checks[strict]=true \
  -f "required_status_checks[contexts][]=same-repo" \
  -f "required_status_checks[contexts][]=test" \
  -f "required_status_checks[contexts][]=docker-build" \
  -f "required_status_checks[contexts][]=commitlint" \
  -F enforce_admins=true \
  -F "required_pull_request_reviews[required_approving_review_count]=1" \
  -F restrictions=null \
  -F allow_force_pushes=false \
  -F allow_deletions=false

# main: mesmo comando trocando `develop` por `main` no path e usando strict=false
```
