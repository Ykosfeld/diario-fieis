"""Serviços de normalização de texto e busca instantânea (SQLite FTS5)."""

from __future__ import annotations

import re
import sqlite3
from typing import Any
import unicodedata


def fold_text(value: str | None) -> str:
    """Remove diacríticos e normaliza em minúsculas para comparações sem acentos."""
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    without_marks = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return without_marks.casefold().strip()


def build_fts5_query(raw_query: str) -> str | None:
    """Converte entrada livre em expressão FTS5 segura com prefixos e dígitos exatos."""
    tokens = re.findall(r"[^\W_]+", raw_query, flags=re.UNICODE)
    if not tokens:
        return None
    parts = [f'"{token}"' if token.isdigit() else f'"{token}"*' for token in tokens[:12]]
    return " ".join(parts)


def row_to_work_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Converte uma linha de obra+compositor em dicionário compatível com `WorkOut`."""
    return {
        "id": row["id"],
        "composer_id": row["composer_id"],
        "composer_name": row["composer_name"],
        "composer_complete_name": row["composer_complete_name"],
        "composer_epoch": row["composer_epoch"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "search_terms": row["search_terms"],
        "genre": row["genre"],
        "catalogue_number": row["catalogue_number"],
        "composition_year": row["composition_year"],
        "is_manual": row["open_opus_id"] is None,
    }


def search_works_fts(
    conn: sqlite3.Connection,
    query: str,
    *,
    composer_id: int | None = None,
    genre: str | None = None,
    manual_only: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Executa busca FTS5 com ranking BM25 ponderado entre compositor, título e catálogo."""
    fts_expr = build_fts5_query(query)
    if fts_expr is None:
        return []

    conditions = ["works_fts MATCH ?"]
    params: list[Any] = [fts_expr]

    if composer_id is not None:
        conditions.append("w.composer_id = ?")
        params.append(composer_id)

    if genre is not None and genre.strip():
        conditions.append("LOWER(COALESCE(w.genre, '')) = LOWER(?)")
        params.append(genre.strip())

    if manual_only:
        conditions.append("w.open_opus_id IS NULL")

    where_sql = " AND ".join(conditions)
    params.extend([limit, offset])

    rows = conn.execute(
        f"""
        SELECT
            w.id,
            w.composer_id,
            w.open_opus_id,
            w.title,
            w.subtitle,
            w.search_terms,
            w.genre,
            w.catalogue_number,
            w.composition_year,
            c.name AS composer_name,
            c.complete_name AS composer_complete_name,
            c.epoch AS composer_epoch
        FROM works_fts
        JOIN works w ON w.id = works_fts.rowid
        JOIN composers c ON c.id = w.composer_id
        WHERE {where_sql}
        ORDER BY bm25(works_fts, 0.0, 4.0, 2.0, 5.0, 3.0, 1.5, 3.0) ASC, w.title ASC
        LIMIT ? OFFSET ?
        """,
        params,
    ).fetchall()

    return [row_to_work_dict(row) for row in rows]
