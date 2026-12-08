"""Testes da Etapa 1: schema SQLite, triggers FTS5 e importação idempotente do Open Opus."""

from pathlib import Path
import sqlite3

import pytest

from app.config import get_settings
from app.database import get_connection, init_db
from db.seed_open_opus import seed_from_dict


def test_init_db_creates_schema_wal_and_is_idempotent(tmp_path: Path, monkeypatch) -> None:
    """Garante criação de todas as tabelas, modo WAL, foreign keys e idempotência."""
    monkeypatch.setenv("DATABASE_PATH", "data/custom.db")
    monkeypatch.setenv("UPLOADS_DIR", "data/custom_uploads")
    settings = get_settings()
    assert settings.database_path.is_absolute()
    assert str(settings.database_path).endswith("data/custom.db")
    assert str(settings.uploads_dir).endswith("data/custom_uploads")

    db_file = tmp_path / "diario_test.db"
    init_db(db_file)
    # Reexecutar init_db não deve falhar nem perder dados.
    init_db(db_file)

    conn = get_connection(db_file)
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }
        expected_tables = {
            "composers",
            "works",
            "works_fts",
            "venues",
            "ensembles",
            "performers",
            "concerts",
            "program_items",
            "program_item_performers",
        }
        assert expected_tables.issubset(tables)

        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(journal_mode).lower() == "wal"

        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_enabled == 1
    finally:
        conn.close()


def test_constraints_and_cascades(tmp_path: Path) -> None:
    """Valida CHECK constraints, chaves estrangeiras e cascatas de exclusão."""
    db_file = tmp_path / "constraints.db"
    init_db(db_file)

    conn = get_connection(db_file)
    try:
        with conn:
            conn.execute(
                "INSERT INTO composers (name, complete_name) VALUES (?, ?)",
                ("Beethoven", "Ludwig van Beethoven"),
            )
            conn.execute(
                "INSERT INTO works (composer_id, title) VALUES (1, ?)",
                ("Symphony No. 5",),
            )
            conn.execute(
                "INSERT INTO performers (name, primary_role) VALUES (?, ?)",
                ("Marin Alsop", "Conductor"),
            )
            conn.execute(
                "INSERT INTO performers (name, primary_role) VALUES (?, ?)",
                ("Martha Argerich", "Piano"),
            )

        # FK inválida deve falhar
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO works (composer_id, title) VALUES (999, 'Obra Inválida')"
            )

        # CHECK de rating (1..5)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO concerts (concert_date, rating) VALUES ('2026-08-15', 6)"
            )

        # CHECK de is_encore (0 ou 1)
        with conn:
            conn.execute(
                "INSERT INTO concerts (concert_date, conductor_id, rating, dad_notes) VALUES (?, ?, ?, ?)",
                ("2026-08-15", 1, 5, "Noite memorável!"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO program_items (concert_id, work_id, order_index, is_encore) VALUES (1, 1, 1, 2)"
            )

        with conn:
            conn.execute(
                "INSERT INTO program_items (concert_id, work_id, order_index, is_encore) VALUES (1, 1, 1, 0)"
            )
            conn.execute(
                "INSERT INTO program_item_performers (program_item_id, performer_id, role) VALUES (1, 2, 'Soloist - Piano')"
            )

        # Excluir concerto deve remover program_items e program_item_performers em cascata
        with conn:
            conn.execute("DELETE FROM concerts WHERE id = 1")
        assert conn.execute("SELECT COUNT(*) FROM program_items").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM program_item_performers").fetchone()[0] == 0

        # Excluir compositor deve remover obras e índice FTS5 em cascata
        with conn:
            conn.execute("DELETE FROM composers WHERE id = 1")
        assert conn.execute("SELECT COUNT(*) FROM works").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM works_fts").fetchone()[0] == 0
    finally:
        conn.close()


def test_fts5_diacritics_and_triggers(tmp_path: Path) -> None:
    """Valida busca FTS5 sem diacríticos e sincronização dos triggers em insert/update/delete."""
    db_file = tmp_path / "fts.db"
    init_db(db_file)

    conn = get_connection(db_file)
    try:
        with conn:
            conn.execute(
                "INSERT INTO composers (name, complete_name) VALUES (?, ?)",
                ("Villa-Lobos", "Heitor Villa-Lobos"),
            )
            conn.execute(
                """
                INSERT INTO works (composer_id, title, subtitle, search_terms, catalogue_number)
                VALUES (1, ?, ?, ?, ?)
                """,
                (
                    "Bachianas Brasileiras No. 5",
                    "Ária (Cantilena)",
                    "soprano violoncelos",
                    "W389",
                ),
            )

        # Busca sem acento deve encontrar "Ária"
        rows = conn.execute(
            "SELECT work_id, title FROM works_fts WHERE works_fts MATCH 'aria'"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["work_id"] == 1

        # Busca por catalogue_number
        rows = conn.execute(
            "SELECT work_id FROM works_fts WHERE works_fts MATCH 'W389'"
        ).fetchall()
        assert [r["work_id"] for r in rows] == [1]

        # Atualizar obra deve atualizar FTS5
        with conn:
            conn.execute(
                "UPDATE works SET title = ? WHERE id = 1",
                ("Floresta do Amazonas",),
            )
        assert (
            conn.execute("SELECT COUNT(*) FROM works_fts WHERE works_fts MATCH 'bachianas'").fetchone()[0]
            == 0
        )
        assert (
            conn.execute("SELECT COUNT(*) FROM works_fts WHERE works_fts MATCH 'floresta'").fetchone()[0]
            == 1
        )

        # Atualizar nome do compositor deve sincronizar FTS5 via composers_au
        with conn:
            conn.execute(
                "UPDATE composers SET name = ?, complete_name = ? WHERE id = 1",
                ("Guarnieri", "Mozart Camargo Guarnieri"),
            )
        assert (
            conn.execute("SELECT COUNT(*) FROM works_fts WHERE works_fts MATCH 'villa'").fetchone()[0]
            == 0
        )
        assert (
            conn.execute("SELECT COUNT(*) FROM works_fts WHERE works_fts MATCH 'guarnieri'").fetchone()[0]
            == 1
        )

        # Excluir obra deve remover entrada no FTS5
        with conn:
            conn.execute("DELETE FROM works WHERE id = 1")
        assert conn.execute("SELECT COUNT(*) FROM works_fts").fetchone()[0] == 0
    finally:
        conn.close()


def test_seed_open_opus_idempotent_and_preserves_manual_data(tmp_path: Path) -> None:
    """Valida importação idempotente, deduplicação e preservação de cadastros/enriquecimentos."""
    db_file = tmp_path / "seed.db"
    init_db(db_file)

    sample_payload = {
        "status": {"success": "true"},
        "composers": [
            {
                "name": "Beethoven",
                "complete_name": "Ludwig van Beethoven",
                "birth": "1770-12-17",
                "death": "1827-03-26",
                "epoch": "Classical",
                "works": [
                    {
                        "title": "Symphony no. 3 in E-flat major, op. 55",
                        "subtitle": "Eroica",
                        "searchterms": "eroica sinfonia 3",
                        "genre": "Orchestral",
                    },
                    # Duplicata exata no mesmo dump deve ser ignorada
                    {
                        "title": "Symphony no. 3 in E-flat major, op. 55",
                        "subtitle": "Eroica",
                        "searchterms": "eroica sinfonia 3",
                        "genre": "Orchestral",
                    },
                ],
            },
            {
                "name": "Debussy",
                "complete_name": "Claude Debussy",
                "birth": "1862-08-22",
                "death": "null",
                "epoch": "Late Romantic",
                "works": [
                    {
                        "title": "Suite bergamasque",
                        "subtitle": "",
                        "searchterms": "clair de lune",
                        "genre": "Keyboard",
                    }
                ],
            },
        ],
    }

    conn = get_connection(db_file)
    try:
        # Pré-cadastra um compositor e uma obra manuais (open_opus_id = NULL)
        with conn:
            conn.execute(
                "INSERT INTO composers (name, complete_name, epoch, nationality) VALUES (?, ?, ?, ?)",
                ("Mignone", "Francisco Mignone", "20th Century", "Brazil"),
            )
            conn.execute(
                "INSERT INTO works (composer_id, title, genre) VALUES (1, ?, ?)",
                ("Fantasia Brasileira No. 1", "Orchestral"),
            )

        # 1ª execução do seed
        stats1 = seed_from_dict(conn, sample_payload)
        assert stats1["composers_inserted"] == 2
        assert stats1["works_inserted"] == 2
        assert stats1["works_duplicates_skipped"] == 1
        assert stats1["total_composers"] == 3
        assert stats1["total_works"] == 3
        assert stats1["total_works_fts"] == 3

        # Enriquecimento manual em registro vindo do Open Opus deve sobreviver a reimportações
        with conn:
            conn.execute(
                "UPDATE composers SET nationality = 'Germany' WHERE name = 'Beethoven'"
            )
            conn.execute(
                "UPDATE works SET catalogue_number = 'Op. 55' WHERE subtitle = 'Eroica'"
            )

        # 2ª execução com o mesmo payload: nada deve ser inserido nem atualizado
        stats2 = seed_from_dict(conn, sample_payload)
        assert stats2["composers_inserted"] == 0
        assert stats2["composers_updated"] == 0
        assert stats2["composers_unchanged"] == 2
        assert stats2["works_inserted"] == 0
        assert stats2["works_updated"] == 0
        assert stats2["works_unchanged"] == 2
        assert stats2["total_composers"] == 3
        assert stats2["total_works"] == 3

        # 3ª execução alterando apenas os searchterms no payload (campo não-chave)
        sample_payload["composers"][1]["works"][0]["searchterms"] = "clair de lune moonlight"
        stats3 = seed_from_dict(conn, sample_payload)
        assert stats3["composers_updated"] == 0
        assert stats3["works_updated"] == 1

        # Enriquecimentos manuais e registros próprios permanecem intactos
        beethoven = conn.execute(
            "SELECT nationality FROM composers WHERE name = 'Beethoven'"
        ).fetchone()
        assert beethoven["nationality"] == "Germany"

        eroica = conn.execute(
            "SELECT catalogue_number FROM works WHERE subtitle = 'Eroica'"
        ).fetchone()
        assert eroica["catalogue_number"] == "Op. 55"

        manual = conn.execute(
            "SELECT id, open_opus_id FROM composers WHERE name = 'Mignone'"
        ).fetchone()
        assert manual is not None
        assert manual["open_opus_id"] is None

        # FTS5 reflete a atualização dos searchterms
        assert (
            conn.execute("SELECT COUNT(*) FROM works_fts WHERE works_fts MATCH 'moonlight'").fetchone()[0]
            == 1
        )
    finally:
        conn.close()


def test_bet_constraints_and_legacy_migration(tmp_path: Path) -> None:
    """Valida CHECK constraints da aposta (0..10 e palpites distintos) e migração idempotente."""
    # 1. Banco novo: valida limites 0..10 e unicidade dos palpites
    fresh_db = tmp_path / "fresh_bet.db"
    init_db(fresh_db)
    conn = get_connection(fresh_db)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO concerts (concert_date, bet_my_guess, bet_dad_guess, bet_result)
                VALUES ('2026-08-15', 0, 10, 0)
                """
            )

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO concerts (concert_date, bet_my_guess) VALUES ('2026-08-16', -1)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO concerts (concert_date, bet_dad_guess) VALUES ('2026-08-16', 11)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO concerts (concert_date, bet_result) VALUES ('2026-08-16', 11)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO concerts (concert_date, bet_my_guess, bet_dad_guess)
                VALUES ('2026-08-16', 4, 4)
                """
            )
    finally:
        conn.close()

    # 2. Banco legado (sem colunas de aposta): init_db deve migrar preservando registros existentes
    legacy_db = tmp_path / "legacy_bet.db"
    legacy_conn = get_connection(legacy_db)
    try:
        with legacy_conn:
            legacy_conn.executescript(
                """
                CREATE TABLE venues (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, city TEXT, country TEXT);
                CREATE TABLE ensembles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, ensemble_type TEXT, city TEXT, country TEXT);
                CREATE TABLE performers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, primary_role TEXT, nationality TEXT);
                CREATE TABLE concerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    concert_date TEXT NOT NULL,
                    venue_id INTEGER REFERENCES venues(id),
                    ensemble_id INTEGER REFERENCES ensembles(id),
                    conductor_id INTEGER REFERENCES performers(id),
                    concert_type TEXT,
                    series TEXT,
                    season TEXT,
                    seat TEXT,
                    program_image_path TEXT,
                    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
                    notes TEXT,
                    dad_notes TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO concerts (concert_date, notes, dad_notes)
                VALUES ('2025-10-01', 'Concerto antigo', 'Nota do pai');
                """
            )
    finally:
        legacy_conn.close()

    # Executa init_db duas vezes para garantir idempotência da migração
    init_db(legacy_db)
    init_db(legacy_db)

    migrated_conn = get_connection(legacy_db)
    try:
        cols = {
            row["name"]
            for row in migrated_conn.execute("PRAGMA table_info(concerts)").fetchall()
        }
        assert {"bet_my_guess", "bet_dad_guess", "bet_result"}.issubset(cols)

        preserved = migrated_conn.execute(
            "SELECT concert_date, notes, dad_notes, bet_my_guess, bet_dad_guess, bet_result FROM concerts"
        ).fetchall()
        assert len(preserved) == 1
        assert preserved[0]["concert_date"] == "2025-10-01"
        assert preserved[0]["notes"] == "Concerto antigo"
        assert preserved[0]["bet_my_guess"] is None

        with migrated_conn:
            migrated_conn.execute(
                """
                INSERT INTO concerts (concert_date, bet_my_guess, bet_dad_guess, bet_result)
                VALUES ('2026-09-01', 0, 10, 10)
                """
            )
        with pytest.raises(sqlite3.IntegrityError):
            migrated_conn.execute(
                "INSERT INTO concerts (concert_date, bet_result) VALUES ('2026-09-02', 11)"
            )
    finally:
        migrated_conn.close()
