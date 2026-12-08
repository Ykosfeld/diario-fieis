PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ============================================================================
-- 1. CATÁLOGO MUSICAL (Seed do Open Opus + Cadastros Manuais)
-- ============================================================================

CREATE TABLE IF NOT EXISTS composers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    open_opus_id TEXT UNIQUE,           -- NULL para compositores adicionados manualmente
    name TEXT NOT NULL,                 -- Nome curto (ex: "Beethoven", "Villa-Lobos")
    complete_name TEXT NOT NULL,        -- Nome completo (ex: "Ludwig van Beethoven")
    birth_date TEXT,                    -- ISO YYYY-MM-DD ou apenas YYYY
    death_date TEXT,
    epoch TEXT,                         -- Baroque, Classical, Romantic, 20th Century, etc.
    nationality TEXT                    -- Enriquecimento posterior (ex: "Germany", "Brazil")
);

CREATE TABLE IF NOT EXISTS works (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    composer_id INTEGER NOT NULL REFERENCES composers(id) ON DELETE CASCADE,
    open_opus_id TEXT UNIQUE,           -- NULL para obras adicionadas manualmente
    title TEXT NOT NULL,                -- Título principal
    subtitle TEXT,                      -- Apelido/subtítulo (ex: "Eroica", "Moonlight")
    search_terms TEXT,                  -- Termos extras de busca vindos do Open Opus
    genre TEXT,                         -- Orchestral, Chamber, Keyboard, Vocal, Stage
    catalogue_number TEXT,              -- Opcional: Op. 67, BWV 1007, K. 551
    composition_year INTEGER
);

CREATE INDEX IF NOT EXISTS idx_works_composer ON works(composer_id);
CREATE INDEX IF NOT EXISTS idx_composers_epoch ON composers(epoch);

-- ============================================================================
-- 2. BUSCA INSTANTÂNEA (FTS5 para Autocomplete e Matching do Scanner)
-- ============================================================================

CREATE VIRTUAL TABLE IF NOT EXISTS works_fts USING fts5(
    work_id UNINDEXED,
    composer_name,
    composer_complete_name,
    title,
    subtitle,
    search_terms,
    catalogue_number,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS works_ai AFTER INSERT ON works BEGIN
    INSERT INTO works_fts (
        rowid, work_id, composer_name, composer_complete_name,
        title, subtitle, search_terms, catalogue_number
    )
    SELECT
        NEW.id, NEW.id, c.name, c.complete_name,
        NEW.title, COALESCE(NEW.subtitle, ''),
        COALESCE(NEW.search_terms, ''), COALESCE(NEW.catalogue_number, '')
    FROM composers c WHERE c.id = NEW.composer_id;
END;

CREATE TRIGGER IF NOT EXISTS works_ad AFTER DELETE ON works BEGIN
    DELETE FROM works_fts WHERE rowid = OLD.id;
END;

CREATE TRIGGER IF NOT EXISTS works_au AFTER UPDATE ON works BEGIN
    DELETE FROM works_fts WHERE rowid = OLD.id;
    INSERT INTO works_fts (
        rowid, work_id, composer_name, composer_complete_name,
        title, subtitle, search_terms, catalogue_number
    )
    SELECT
        NEW.id, NEW.id, c.name, c.complete_name,
        NEW.title, COALESCE(NEW.subtitle, ''),
        COALESCE(NEW.search_terms, ''), COALESCE(NEW.catalogue_number, '')
    FROM composers c WHERE c.id = NEW.composer_id;
END;

CREATE TRIGGER IF NOT EXISTS composers_au AFTER UPDATE OF name, complete_name ON composers BEGIN
    DELETE FROM works_fts
    WHERE rowid IN (SELECT id FROM works WHERE composer_id = NEW.id);

    INSERT INTO works_fts (
        rowid, work_id, composer_name, composer_complete_name,
        title, subtitle, search_terms, catalogue_number
    )
    SELECT
        w.id, w.id, NEW.name, NEW.complete_name,
        w.title, COALESCE(w.subtitle, ''),
        COALESCE(w.search_terms, ''), COALESCE(w.catalogue_number, '')
    FROM works w WHERE w.composer_id = NEW.id;
END;

-- ============================================================================
-- 3. ENTIDADES DO CONCERTO (Locais, Grupos e Intérpretes)
-- ============================================================================

CREATE TABLE IF NOT EXISTS venues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Ex: "Sala Minas Gerais", "Palácio das Artes"
    city TEXT,
    country TEXT
);

CREATE TABLE IF NOT EXISTS ensembles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Ex: "Orquestra Filarmônica de Minas Gerais"
    ensemble_type TEXT,                 -- Orchestra, Quartet, Choir, Chamber, etc.
    city TEXT,
    country TEXT
);

CREATE TABLE IF NOT EXISTS performers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,          -- Regentes e solistas
    primary_role TEXT,                  -- Ex: "Conductor", "Piano", "Violin", "Cello", "Soprano"
    nationality TEXT
);

-- ============================================================================
-- 4. DIÁRIO DE CONCERTOS (O Core das Experiências)
-- ============================================================================

CREATE TABLE IF NOT EXISTS concerts (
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
    bet_my_guess INTEGER CHECK (bet_my_guess BETWEEN 0 AND 10),
    bet_dad_guess INTEGER CHECK (bet_dad_guess BETWEEN 0 AND 10),
    bet_result INTEGER CHECK (bet_result BETWEEN 0 AND 10),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    CHECK (bet_my_guess IS NULL OR bet_dad_guess IS NULL OR bet_my_guess != bet_dad_guess)
);

CREATE TABLE IF NOT EXISTS program_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concert_id INTEGER NOT NULL REFERENCES concerts(id) ON DELETE CASCADE,
    work_id INTEGER NOT NULL REFERENCES works(id),
    order_index INTEGER NOT NULL,       -- Ordem de execução (1, 2, 3...)
    is_encore INTEGER NOT NULL DEFAULT 0 CHECK (is_encore IN (0, 1)),
    movements_played TEXT,              -- NULL = obra completa; ou ex: "II. Adagio"
    notes TEXT                          -- Nota específica sobre a interpretação desta peça
);

CREATE TABLE IF NOT EXISTS program_item_performers (
    program_item_id INTEGER NOT NULL REFERENCES program_items(id) ON DELETE CASCADE,
    performer_id INTEGER NOT NULL REFERENCES performers(id),
    role TEXT NOT NULL,                 -- Ex: "Soloist - Piano", "Soprano", "Guest Conductor"
    PRIMARY KEY (program_item_id, performer_id, role)
);

CREATE INDEX IF NOT EXISTS idx_concerts_date ON concerts(concert_date);
CREATE INDEX IF NOT EXISTS idx_program_items_concert ON program_items(concert_id);
CREATE INDEX IF NOT EXISTS idx_program_items_work ON program_items(work_id);
