"""Fixtures compartilhadas para testes da API FastAPI em bancos temporários."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.database import get_connection, init_db
from app.main import create_app


@pytest.fixture
def temp_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Configura `DATABASE_PATH` e `UPLOADS_DIR` isolados em `tmp_path`."""
    db_path = tmp_path / "test_diario.db"
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("APP_PASSWORD", "")
    monkeypatch.setenv("SESSION_SECRET", "")
    init_db(db_path)
    return {"db_path": db_path, "uploads_dir": uploads_dir}


@pytest.fixture
def client(temp_env: dict[str, Path]) -> Iterator[TestClient]:
    """Cliente FastAPI conectado ao banco temporário."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def seeded_catalog(temp_env: dict[str, Path]) -> dict[str, int]:
    """Popula um mini-catálogo (Open Opus simulado + obras com acentos) para os testes."""
    conn = get_connection(temp_env["db_path"])
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO composers (open_opus_id, name, complete_name, epoch, nationality)
                VALUES ('oo:c:beethoven', 'Beethoven', 'Ludwig van Beethoven', 'Classical', 'Germany')
                """
            )
            beethoven_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO composers (open_opus_id, name, complete_name, epoch, nationality)
                VALUES ('oo:c:dvorak', 'Dvořák', 'Antonín Dvořák', 'Romantic', 'Czech Republic')
                """
            )
            dvorak_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO composers (open_opus_id, name, complete_name, epoch, nationality)
                VALUES (NULL, 'Villa-Lobos', 'Heitor Villa-Lobos', '20th Century', 'Brazil')
                """
            )
            villa_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO works (composer_id, open_opus_id, title, subtitle, search_terms, genre, catalogue_number)
                VALUES (?, 'oo:w:1', 'Symphony no. 5 in C minor, op. 67', NULL, 'fate destino 5', 'Orchestral', 'Op. 67')
                """,
                (beethoven_id,),
            )
            beeth_5 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO works (composer_id, open_opus_id, title, subtitle, search_terms, genre, catalogue_number)
                VALUES (?, 'oo:w:2', 'Symphony no. 3 in E-flat major, op. 55', 'Eroica', 'eroica', 'Orchestral', 'Op. 55')
                """,
                (beethoven_id,),
            )
            beeth_3 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO works (composer_id, open_opus_id, title, subtitle, search_terms, genre, catalogue_number)
                VALUES (?, 'oo:w:3', 'Symphony no. 9 in E minor, op. 95', 'From the New World', 'novo mundo', 'Orchestral', 'Op. 95')
                """,
                (dvorak_id,),
            )
            dvorak_9 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO works (composer_id, open_opus_id, title, subtitle, search_terms, genre, catalogue_number)
                VALUES (?, NULL, 'Bachianas Brasileiras No. 5', 'Ária (Cantilena)', 'soprano oito violoncelos', 'Vocal', 'W389')
                """,
                (villa_id,),
            )
            bachianas_5 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

            conn.execute(
                """
                INSERT INTO works (composer_id, open_opus_id, title, subtitle, search_terms, genre, catalogue_number)
                VALUES (?, 'oo:w:4', 'Notturno', NULL, 'nocturne', 'Chamber', 'Op. 40')
                """,
                (dvorak_id,),
            )
            notturno = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        return {
            "beethoven_id": beethoven_id,
            "dvorak_id": dvorak_id,
            "villa_id": villa_id,
            "beeth_5_id": beeth_5,
            "beeth_3_id": beeth_3,
            "dvorak_9_id": dvorak_9,
            "bachianas_5_id": bachianas_5,
            "notturno_id": notturno,
        }
    finally:
        conn.close()
