# Diário e Catálogo de Concertos de Música Clássica

Aplicação pessoal e portável para catalogar concertos de música clássica, inspirada no registro e nas estatísticas do Letterboxd e do Last.fm.

## Arquitetura (Pensada para Raspberry Pi 3)

- **Backend:** Python (3.11+), FastAPI, Uvicorn e `sqlite3` nativo (sem ORM pesado).
- **Banco de Dados:** SQLite em modo `WAL` com busca instantânea em `FTS5` (`unicode61 remove_diacritics 2`).
- **Frontend:** PWA leve (HTML/CSS/JS modular) com layout responsivo para PC/Desktop e celular, servido diretamente pelo FastAPI sem etapa de build.
- **Armazenamento portátil:** Tudo o que precisa de backup fica concentrado em `data/` (`diario.db` + `uploads/`), configurável via `.env`.

## Estrutura do Projeto

```text
diario-fieis/
├── app/                # Configuração, acesso ao banco e API FastAPI
├── db/                 # schema.sql e importação do catálogo Open Opus
├── static/             # Frontend Web/PWA (HTML, CSS, JS modular, ícones)
├── docs/               # Especificação do projeto
├── tests/              # Testes automatizados (pytest)
├── data/               # Banco SQLite e fotos dos programas (ignorado no git)
├── .env.example        # Variáveis de ambiente
└── pyproject.toml      # Dependências e configuração do pytest
```

## Configuração Local

1. Crie o arquivo de ambiente (opcional localmente; os defaults já apontam para `data/`):

```bash
cp .env.example .env
```

2. Instale as dependências com `uv`:

```bash
uv sync
```

*(Alternativamente, com `pip` dentro de um virtualenv: `pip install -e . pytest`.)*

## Inicializar e Popular o Banco (Open Opus)

Para criar `data/diario.db` a partir de `db/schema.sql` e importar o dump público do Open Opus (idempotente — pode ser executado novamente sem duplicar obras ou apagar dados manuais):

```bash
uv run python -m db.seed_open_opus
```

Opções úteis:
- `--file caminho/dump.json`: importa de um arquivo JSON local sem acessar a internet.
- `--save-dump caminho/dump.json`: salva uma cópia local do JSON baixado.
- `--db caminho/outro.db`: informa outro caminho de banco SQLite.

## Executar a API (Desenvolvimento)

Para subir o servidor FastAPI localmente:

```bash
uv run uvicorn app.main:app --reload
```

- Aplicação Web (PC e Mobile PWA): `http://localhost:8000`
- Documentação interativa (Swagger UI): `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/api/health`

> No celular (Android Chrome ou iOS Safari via HTTPS/Tailscale/Cloudflare Tunnel), use **"Adicionar à tela inicial" / "Instalar app"** para instalar como PWA. No PC, use a barra lateral e os atalhos `N` (novo concerto) e `/` (buscar).

## Executar Testes

```bash
uv run pytest -v
```
