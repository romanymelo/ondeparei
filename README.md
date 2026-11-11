# OndeParei

[![testes](https://github.com/romanymelo/ondeparei/actions/workflows/testes.yml/badge.svg)](https://github.com/romanymelo/ondeparei/actions/workflows/testes.yml)

Catálogo das séries disponíveis **agora** nos serviços de streaming do Brasil, com contas para marcar o que você quer ver, o que está vendo e em qual episódio parou.

**No ar:** https://ondeparei-xi.vercel.app

![Catálogo: destaque da série em alta e filtros por serviço, gênero e ordenação](docs/imagens/catalogo.png)

![Página da série: sinopse, botões de marcação e onde assistir no Brasil](docs/imagens/serie.png)

## O que faz

- **Catálogo** das séries no streaming do Brasil, com filtros por serviço e gênero, ordenação e busca por nome.
- **Página da série** com sinopse, trailer, temporadas e onde assistir.
- **Contas** (nome, e-mail e senha) com recuperação de senha por e-mail. Navegar pelo catálogo não exige conta.
- **Marcações**: Quero assistir, Assistindo, Assistido e favoritos; episódio por episódio, "até aqui" ou a temporada inteira.
- **Minhas séries**: o próximo episódio de cada série, aviso de temporada e episódios novos e o tempo de séries (meses, dias e horas assistidos).

## Como é feito

- **Python 3.12 + FastAPI**, com HTML renderizado no servidor (Jinja2) e [HTMX](https://htmx.org) para as interações. Sem JavaScript próprio e sem etapa de build.
- **[API da TMDB](https://developer.themoviedb.org/docs/getting-started)** para os dados das séries (a disponibilidade vem do JustWatch), com cache em memória.
- **Supabase** para as contas (Auth) e as marcações (Postgres). A segurança por linha (RLS) garante que cada conta só enxerga as próprias marcações. O acesso é feito só com `httpx`, sem SDK.
- **Vercel** para a hospedagem, na região de São Paulo.
- **Testes** com pytest e respx: a suíte do dia a dia roda sem internet.

As specs e os planos de cada fase estão em [`docs/superpowers/`](docs/superpowers/).

## Pré-requisitos

- Python 3.12+
- [uv](https://docs.astral.sh/uv/). No Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Conta na TMDB e o **API Read Access Token**: themoviedb.org → Configurações → API (é o token longo que começa com `eyJ`)

## Configuração

```
uv sync
copy .env.example .env      # no Linux ou macOS: cp .env.example .env
```

Abra o `.env` e preencha `TMDB_TOKEN` e as variáveis do Supabase (veja **Contas (Supabase)** abaixo). O arquivo está no `.gitignore`, então as chaves nunca vão para o git.

| Variável | Padrão | Uso |
|---|---|---|
| `TMDB_TOKEN` | — | obrigatório |
| `TMDB_REGION` | `BR` | país da disponibilidade |
| `TMDB_LANGUAGE` | `pt-BR` | idioma dos textos |
| `LOG_LEVEL` | `INFO` | nível de log |
| `SUPABASE_URL` | — | obrigatório: URL do projeto no Supabase |
| `SUPABASE_PUBLISHABLE_KEY` | — | obrigatório: chave pública (publishable ou anon) |
| `SUPABASE_SECRET_KEY` | — | só para a importação e os testes de contrato; **nunca compartilhe** |
| `DATABASE_PATH` | `data/catalogo.db` | banco local antigo, lido só pela importação |

## Rodar

```
uv run uvicorn app.main:app --port 8000
```

Depois, abra http://localhost:8000.

> No Windows, evite o `--reload`: ele às vezes detecta a mudança ("Reloading...") mas não sobe o processo novo, e o app continua com o código antigo. Para ver uma mudança no Python, pare com Ctrl+C e rode de novo. Templates e CSS são relidos do disco sem reiniciar.

## Contas (Supabase)

Qualquer pessoa navega pelo catálogo sem conta. Para marcar séries, favoritar, marcar episódios ou abrir **Minhas séries**, o app pede para **Entrar** ou **Criar conta** (nome, sobrenome, e-mail e senha) e depois volta para a mesma página. Cada conta só vê as próprias marcações.

### Preparar o projeto no Supabase (uma vez)

1. Crie um projeto em https://supabase.com (de preferência na região **São Paulo**, `sa-east-1`).
2. **SQL Editor** → cole o conteúdo de `supabase/migracoes/001_marcacoes.sql` → **Run**.
3. **Authentication → Sign In / Providers → Email**: deixe ligado e **desligue "Confirm email"**.
4. **Authentication → URL Configuration**: em **Site URL**, coloque `http://localhost:8000` (no deploy, o endereço do site) e, em **Redirect URLs**, adicione `http://localhost:8000/nova-senha`.
5. **Recuperação de senha**: não precisa mexer no modelo do e-mail. O link padrão volta para `/nova-senha?code=...`, e o app troca esse código pela sessão de recuperação (PKCE, com um cookie guardado no navegador que pediu). Sem servidor de e-mail próprio (SMTP), o Supabase só envia e-mails para os membros da sua organização; para outras pessoas recuperarem a senha, configure um SMTP (ex.: Resend) em **Authentication → Emails**.
6. **Project Settings → API Keys**: copie para o `.env` a URL do projeto (`SUPABASE_URL`), a chave pública (`SUPABASE_PUBLISHABLE_KEY`) e a chave secreta (`SUPABASE_SECRET_KEY`). Cole direto no arquivo: nunca em chat, e-mail ou print.

### Trazer as marcações antigas

Só interessa a quem usou a primeira versão, sem login, em que as marcações ficavam num banco local (`data/catalogo.db`). Depois de criar a sua conta no app:

```
uv run python -m app.importar seu@email.com
```

O comando mostra quantas séries e episódios foram importados e o tempo de séries antes e depois. Pode rodar de novo sem duplicar nada, e o `data/catalogo.db` não é apagado.

## Marcações

Na página de cada série dá para marcar **Quero assistir**, **Assistindo** ou **Assistido** e favoritar. Clicando numa temporada, você marca episódio por episódio (ou "até aqui", ou a temporada inteira); a página **Minhas séries** mostra tudo e o próximo episódio de cada série.

- No topo de **Minhas séries** e no cabeçalho, o tempo de séries (como no TV Time): meses, dias e horas assistidos e o total de episódios.
- As marcações ficam no banco do Supabase, na conta de cada pessoa.

## Testes

```
uv run pytest               # suíte completa, sem internet
uv run pytest -m tmdb       # teste de contrato contra a API real (usa o token)
uv run pytest -m supabase   # contrato com o Supabase real: tabelas, RLS e funções (usa a chave secreta)
```

Para atualizar as fixtures com respostas reais da TMDB:

```
uv run python -m tests.fixtures.capturar
```

## Deploy (Vercel)

A Vercel publica sozinha a cada push no `main`, na região São Paulo (`gru1`, em `vercel.json`).

- Variáveis de ambiente na Vercel: `TMDB_TOKEN`, `SUPABASE_URL` e `SUPABASE_PUBLISHABLE_KEY`. A `SUPABASE_SECRET_KEY` **não** vai para a Vercel: o app em execução nunca a usa.
- No Supabase (**Authentication → URL Configuration**), troque a **Site URL** pelo endereço do site e adicione `https://seu-site/nova-senha` às **Redirect URLs**.
- A recuperação de senha usa PKCE: o link do e-mail precisa ser aberto no mesmo navegador que fez o pedido.

## Estrutura

```
app/
  main.py          # cria o app, middlewares (CSRF e sessão), páginas de erro
  routes.py        # rotas: /, /buscar, /serie/{id}
  auth/            # contas: cliente do Supabase Auth, sessão em cookies, CSRF e páginas
  tracking/        # marcações: regras, serviço, rotas e o repositório no Supabase
  importar.py      # importação única do data/catalogo.db para uma conta
  catalog.py       # serviço: orquestra as chamadas à TMDB
  filters.py       # URL → Filters → parâmetros do /discover/tv
  mappers.py       # JSON da TMDB → modelos
  models.py        # dataclasses do domínio
  config.py        # variáveis de ambiente
  templating.py    # Jinja2, filtros e constantes da interface
  tmdb/client.py   # HTTP com a TMDB: cache, nova tentativa no 429, erros
  tmdb/cache.py    # cache em memória com TTL e LRU
  templates/       # HTML (Jinja2 + HTMX)
  static/          # CSS, HTMX, fonte Archivo, ícone e logo da TMDB
supabase/migracoes/ # SQL das tabelas, RLS e funções (rodar no SQL Editor)
tests/             # pytest + respx (TMDB simulada) + fixtures reais
```

## Limitações conhecidas

- O catálogo inclui séries disponíveis para alugar ou comprar, e o filtro de serviço não distingue o tipo. A página de detalhes mostra o quadro exato.
- A busca por nome ignora os filtros do catálogo.
- O catálogo vai até a página 500 (10 mil séries por combinação de filtros).
- A disponibilidade pode estar algumas horas desatualizada (cache de até 6 h).
- A TMDB não fornece link direto para cada serviço.
- O que conta como episódio "já exibido" vem da TMDB e pode atrasar algumas horas.
- Uma série "Assistida" não volta sozinha para "Assistindo" quando sai temporada nova.

## Licença

O código está sob a [licença MIT](LICENSE). A fonte Archivo segue a [SIL Open Font License](app/static/fonts/OFL.txt). Imagens e dados das séries pertencem aos respectivos donos e chegam pela TMDB.

---

Este produto usa a API da TMDB, mas não é endossado nem certificado pela TMDB. Dados de disponibilidade: JustWatch.
