# Especificação de Projeto: Diário e Catálogo de Concertos de Música Clássica

## 1. Visão Geral
Este projeto é uma aplicação pessoal (sem foco em rede social) para catalogar concertos de música clássica frequentados por mim e pelo meu pai, inspirada no modelo de registro e estatísticas pessoais do **Letterboxd** e do **Last.fm**.

O núcleo (*core*) do sistema é um banco de dados relacional em **SQLite**, projetado para ser 100% portável, fácil de fazer backup e capaz de responder perguntas analíticas sobre o nosso histórico de concertos.

---

## 2. Estratégia de Desenvolvimento e Infraestrutura (Restrição Crítica)
O projeto terá duas fases de ambiente e **todo o código deve ser pensado desde o início para facilitar essa migração**:

1. **Fase 1 — Desenvolvimento e Testes (Atual):** Rodando localmente na minha máquina pessoal.
2. **Fase 2 — Produção:** Será migrado para um **Raspberry Pi 3** (1 GB de RAM, armazenamento em cartão microSD), acessado remotamente pelo celular fora de casa (via Tailscale ou Cloudflare Tunnel).

### Diretrizes Técnicas Decorrentes do Raspberry Pi 3:
* **Stack Leve:** Priorizar baixo consumo de RAM e CPU. Backend enxuto (ex: Python com FastAPI/Flask ou PocketBase) servindo arquivos estáticos de frontend. Evitar arquiteturas pesadas ou múltiplos containers Docker desnecessários.
* **Portabilidade:** Usar variáveis de ambiente (`.env`) e caminhos relativos para o arquivo do banco SQLite e para a pasta de imagens dos programas físicos, permitindo mover o projeto para o Pi apenas copiando os arquivos ou clonando o repositório.
* **Zero IA Local:** O processamento de visão computacional (scanner de programas) será feito exclusivamente via API externa de LLM multimodal (ex: Gemini / OpenAI), sem rodar modelos locais.
* **Proteção do SD:** Banco SQLite configurado em modo `WAL` e estrutura simples de arquivos (`.db` + pasta `uploads/`) para facilitar backups automatizados via `cron` / `rclone`.

---

## 3. Funcionalidades Planejadas

### 3.1. Catálogo Musical Local (Open Opus + Cadastros Manuais)
* Utilizar o dump oficial em domínio público do **Open Opus** (`https://api.openopus.org/work/dump.json`, ~220 compositores e ~25.000 obras) como carga inicial (*seed*) no SQLite.
* **Busca Instantânea (FTS5):** Usar SQLite FTS5 com remoção de diacríticos para autocomplete instantâneo no formulário e *fuzzy matching* após o escaneamento de programas.
* **Extensibilidade Manual:** O Open Opus não cobre bem compositores brasileiros, latino-americanos ou contemporâneos. O sistema deve permitir cadastrar compositores e obras manualmente (deixando `open_opus_id = NULL`).

### 3.2. Interface Mobile (PWA)
* Em vez de um app nativo, a interface será um **PWA (Progressive Web App)** responsivo, instalável na tela inicial do celular, com acesso à câmera e também utilizável no desktop.
* Fluxo rápido de cadastro de concertos, seleção de obras via autocomplete, registro de solistas por obra, bis (*encores*), movimentos parciais e notas pessoais (incluindo um campo dedicado às impressões do meu pai).

### 3.3. Scanner de Programas Físicos (LLM Multimodal)
* O usuário fotografa a página do programa do concerto pelo PWA.
* O backend envia a imagem para uma API de LLM com visão utilizando **Structured Outputs (JSON)** alinhado ao schema do banco.
* O sistema cruza as obras extraídas com o catálogo local (via FTS5) e devolve um formulário **pré-preenchido** para revisão manual antes de salvar.
* A foto original fica arquivada localmente e vinculada ao registro do concerto.

### 3.4. Analytics e Dados Curiosos
* Dashboard com estatísticas pessoais: compositores, regentes, solistas e salas mais frequentes; distribuição por período musical (*epoch*) e nacionalidade; estreias pessoais vs. obras repetidas; filtro entre obras ouvidas na íntegra vs. movimentos isolados/bis.

---

## 4. Schema do Banco de Dados (SQLite)

### Convenções Importantes
* **`open_opus_id`:** Preenchido apenas para itens vindos do dump do Open Opus; `NULL` para cadastros manuais (permite reimportação idempotente).
* **Obras Completas vs. Movimentos Isolados vs. Bis:** Controlado de forma independente pelas colunas `is_encore` e `movements_played` na tabela `program_items`:
  * Obra completa no programa: `is_encore = 0`, `movements_played = NULL`
  * Movimento isolado (ex: concerto didático/expositivo): `is_encore = 0`, `movements_played = "I. Allegro con brio"`
  * Bis de um movimento: `is_encore = 1`, `movements_played = "II. Adagio"`

### Código SQL (`schema.sql`)

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ============================================================================
-- 1. CATÁLOGO MUSICAL (Seed do Open Opus + Cadastros Manuais)
-- ============================================================================

CREATE TABLE composers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    open_opus_id INTEGER UNIQUE,        -- NULL para compositores adicionados manualmente
    name TEXT NOT NULL,                 -- Nome curto (ex: "Beethoven", "Villa-Lobos")
    complete_name TEXT NOT NULL,        -- Nome completo (ex: "Ludwig van Beethoven")
    birth_date TEXT,                    -- ISO YYYY-MM-DD ou apenas YYYY
    death_date TEXT,
    epoch TEXT,                         -- Baroque, Classical, Romantic, 20th Century, etc.
    nationality TEXT                    -- Enriquecimento posterior (ex: "Germany", "Brazil")
);

CREATE TABLE works (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    composer_id INTEGER NOT NULL REFERENCES composers(id) ON DELETE CASCADE,
    open_opus_id INTEGER UNIQUE,        -- NULL para obras adicionadas manualmente
    title TEXT NOT NULL,                -- Título principal
    subtitle TEXT,                      -- Apelido/subtítulo (ex: "Eroica", "Moonlight")
    search_terms TEXT,                  -- Termos extras de busca vindos do Open Opus
    genre TEXT,                         -- Orchestral, Chamber, Keyboard, Vocal, Stage
    catalogue_number TEXT,              -- Opcional: Op. 67, BWV 1007, K. 551
    composition_year INTEGER
);

CREATE INDEX idx_works_composer ON works(composer_id);
CREATE INDEX idx_composers_epoch ON composers(epoch);

-- ============================================================================
-- 2. BUSCA INSTANTÂNEA (FTS5 para Autocomplete e Matching do Scanner)
-- ============================================================================

CREATE VIRTUAL TABLE works_fts USING fts5(
    work_id UNINDEXED,
    composer_name,
    composer_complete_name,
    title,
    subtitle,
    search_terms,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER works_ai AFTER INSERT ON works BEGIN
    INSERT INTO works_fts (work_id, composer_name, composer_complete_name, title, subtitle, search_terms)
    SELECT NEW.id, c.name, c.complete_name, NEW.title, COALESCE(NEW.subtitle, ''), COALESCE(NEW.search_terms, '')
    FROM composers c WHERE c.id = NEW.composer_id;
END;

CREATE TRIGGER works_ad AFTER DELETE ON works BEGIN
    DELETE FROM works_fts WHERE work_id = OLD.id;
END;

CREATE TRIGGER works_au AFTER UPDATE ON works BEGIN
    DELETE FROM works_fts WHERE work_id = OLD.id;
    INSERT INTO works_fts (work_id, composer_name, composer_complete_name, title, subtitle, search_terms)
    SELECT NEW.id, c.name, c.complete_name, NEW.title, COALESCE(NEW.subtitle, ''), COALESCE(NEW.search_terms, '')
    FROM composers c WHERE c.id = NEW.composer_id;
END;

-- ============================================================================
-- 3. ENTIDADES DO CONCERTO (Locais, Grupos e Intérpretes)
-- ============================================================================

CREATE TABLE venues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Ex: "Sala Minas Gerais", "Palácio das Artes"
    city TEXT,
    country TEXT
);

CREATE TABLE ensembles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Ex: "Orquestra Filarmônica de Minas Gerais"
    ensemble_type TEXT,                 -- Orchestra, Quartet, Choir, Chamber, etc.
    city TEXT,
    country TEXT
);

CREATE TABLE performers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Regentes e solistas
    primary_role TEXT,                  -- Ex: "Conductor", "Piano", "Violin", "Cello", "Soprano"
    nationality TEXT
);

-- ============================================================================
-- 4. DIÁRIO DE CONCERTOS (O Core das Experiências)
-- ============================================================================

CREATE TABLE concerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concert_date TEXT NOT NULL,         -- ISO YYYY-MM-DD
    venue_id INTEGER REFERENCES venues(id),
    ensemble_id INTEGER REFERENCES ensembles(id),       -- NULL para recitais solo
    conductor_id INTEGER REFERENCES performers(id),     -- Regente principal (NULL se sem regente)
    concert_type TEXT,                  -- Opcional: 'Season', 'Didactic', 'Recital', 'Chamber'
    series TEXT,                        -- Ex: "Série Allegro", "Fora de Série"
    season TEXT,                        -- Ex: "2026"
    seat TEXT,                          -- Ex: "Plateia Central - F12"
    program_image_path TEXT,            -- Caminho relativo do arquivo da foto do programa
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    notes TEXT,                         -- Impressões gerais da noite
    dad_notes TEXT,                     -- Comentários ou destaque do meu pai
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE program_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concert_id INTEGER NOT NULL REFERENCES concerts(id) ON DELETE CASCADE,
    work_id INTEGER NOT NULL REFERENCES works(id),
    order_index INTEGER NOT NULL,       -- Ordem de execução (1, 2, 3...)
    is_encore INTEGER NOT NULL DEFAULT 0 CHECK (is_encore IN (0, 1)),
    movements_played TEXT,              -- NULL = obra completa; ou ex: "II. Adagio"
    notes TEXT                          -- Nota específica sobre a interpretação desta peça
);

CREATE TABLE program_item_performers (
    program_item_id INTEGER NOT NULL REFERENCES program_items(id) ON DELETE CASCADE,
    performer_id INTEGER NOT NULL REFERENCES performers(id),
    role TEXT NOT NULL,                 -- Ex: "Soloist - Piano", "Soprano", "Guest Conductor"
    PRIMARY KEY (program_item_id, performer_id, role)
);

CREATE INDEX idx_concerts_date ON concerts(concert_date);
CREATE INDEX idx_program_items_concert ON program_items(concert_id);
CREATE INDEX idx_program_items_work ON program_items(work_id);
```

---

## 5. Roadmap Sugerido para Implementação

1. **Fundação e Dados:** Estruturar o repositório, criar o banco SQLite a partir do `schema.sql` e escrever o script de importação do `work/dump.json` do Open Opus.
2. **Backend (API):** Criar endpoints para CRUD de concertos, autocomplete de obras (FTS5), cadastro manual de compositores/obras/entidades e consultas de analytics.
3. **Frontend (PWA):** Criar interface limpa e mobile-first para visualizar o histórico, cadastrar concertos e visualizar estatísticas.
4. **Scanner de Programas:** Integrar upload de foto + chamada à API de LLM multimodal com JSON Schema + matching automático com o FTS5.
5. **Deploy no Raspberry Pi 3:** Preparar instruções de serviço (`systemd`), backup automático do SQLite/uploads e acesso remoto seguro.

---

## 6. Instruções para o Assistente de Implementação
* Mantenha o código simples, bem documentado e com o mínimo de dependências externas possíveis.
* Antes de começar a codificar, proponha a estrutura de pastas e confirme a escolha da stack (ex: FastAPI + Jinja/HTMX ou FastAPI + Frontend estático leve).
* Construa de forma incremental, garantindo que cada etapa funcione e possa ser testada localmente antes de avançar para a próxima.