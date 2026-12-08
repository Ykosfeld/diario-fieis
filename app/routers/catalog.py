"""Endpoints do catálogo musical: busca FTS5 e CRUD manual de compositores e obras."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import require_auth
from app.database import get_db
from app.schemas import (
    ComposerCreate,
    ComposerOut,
    ComposerUpdate,
    WorkCreate,
    WorkOut,
    WorkUpdate,
)
from app.services.search import fold_text, row_to_work_dict, search_works_fts

router = APIRouter(
    prefix="/api",
    tags=["catalog"],
    dependencies=[Depends(require_auth)],
)


def _row_to_composer(row: sqlite3.Row) -> ComposerOut:
    return ComposerOut(
        id=row["id"],
        name=row["name"],
        complete_name=row["complete_name"],
        birth_date=row["birth_date"],
        death_date=row["death_date"],
        epoch=row["epoch"],
        nationality=row["nationality"],
        is_manual=row["open_opus_id"] is None,
        works_count=row["works_count"],
    )


def _get_composer_or_404(conn: sqlite3.Connection, composer_id: int) -> ComposerOut:
    row = conn.execute(
        """
        SELECT
            c.*,
            COUNT(w.id) AS works_count
        FROM composers c
        LEFT JOIN works w ON w.composer_id = c.id
        WHERE c.id = ?
        GROUP BY c.id
        """,
        (composer_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compositor id={composer_id} não encontrado.",
        )
    return _row_to_composer(row)


def _get_work_or_404(conn: sqlite3.Connection, work_id: int) -> WorkOut:
    row = conn.execute(
        """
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
        FROM works w
        JOIN composers c ON c.id = w.composer_id
        WHERE w.id = ?
        """,
        (work_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Obra id={work_id} não encontrada.",
        )
    return WorkOut(**row_to_work_dict(row))


def _ensure_composer_exists(conn: sqlite3.Connection, composer_id: int) -> None:
    row = conn.execute("SELECT id FROM composers WHERE id = ?", (composer_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compositor id={composer_id} não encontrado.",
        )


# ============================================================================
# Busca Instantânea FTS5
# ============================================================================


@router.get("/works/search", response_model=list[WorkOut])
def search_works(
    q: str = Query(..., min_length=1, description="Termos de busca (compositor, obra ou catálogo)"),
    composer_id: int | None = None,
    genre: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[WorkOut]:
    """Autocomplete instantâneo usando SQLite FTS5 com remoção de diacríticos."""
    items = search_works_fts(
        conn,
        q,
        composer_id=composer_id,
        genre=genre,
        limit=limit,
    )
    return [WorkOut(**item) for item in items]


# ============================================================================
# Compositores
# ============================================================================


@router.get("/composers", response_model=list[ComposerOut])
def list_composers(
    q: str | None = None,
    epoch: str | None = None,
    manual_only: bool = False,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[ComposerOut]:
    """Lista compositores com busca insensível a acentos e filtros opcionais."""
    conditions: list[str] = []
    params: list[Any] = []

    if epoch is not None and epoch.strip():
        conditions.append("LOWER(COALESCE(c.epoch, '')) = LOWER(?)")
        params.append(epoch.strip())

    if manual_only:
        conditions.append("c.open_opus_id IS NULL")

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = conn.execute(
        f"""
        SELECT
            c.*,
            COUNT(w.id) AS works_count
        FROM composers c
        LEFT JOIN works w ON w.composer_id = c.id
        {where_sql}
        GROUP BY c.id
        ORDER BY c.name COLLATE NOCASE ASC, c.complete_name COLLATE NOCASE ASC
        """,
        params,
    ).fetchall()

    folded_q = fold_text(q)
    if folded_q:
        matched: list[tuple[int, sqlite3.Row]] = []
        for row in rows:
            folded_name = fold_text(row["name"])
            folded_complete = fold_text(row["complete_name"])
            if folded_q in folded_name or folded_q in folded_complete:
                # Prioriza match exato ou prefixo no nome curto, depois no nome completo
                if folded_name.startswith(folded_q):
                    rank = 0
                elif folded_complete.startswith(folded_q):
                    rank = 1
                else:
                    rank = 2
                matched.append((rank, row))
        matched.sort(key=lambda item: (item[0], fold_text(item[1]["name"])))
        filtered = [item[1] for item in matched]
    else:
        filtered = rows

    paginated = filtered[offset : offset + limit]
    return [_row_to_composer(row) for row in paginated]


@router.get("/composers/{composer_id}", response_model=ComposerOut)
def get_composer(
    composer_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> ComposerOut:
    return _get_composer_or_404(conn, composer_id)


@router.post("/composers", response_model=ComposerOut, status_code=status.HTTP_201_CREATED)
def create_composer(
    payload: ComposerCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> ComposerOut:
    """Cadastra um compositor manual (`open_opus_id = NULL`)."""
    complete_name = payload.complete_name or payload.name
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO composers (
                open_opus_id, name, complete_name, birth_date, death_date, epoch, nationality
            ) VALUES (NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name,
                complete_name,
                payload.birth_date,
                payload.death_date,
                payload.epoch,
                payload.nationality,
            ),
        )
        new_id = int(cursor.lastrowid)
    return _get_composer_or_404(conn, new_id)


@router.put("/composers/{composer_id}", response_model=ComposerOut)
def update_composer(
    composer_id: int,
    payload: ComposerUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> ComposerOut:
    """Atualiza dados do compositor e mantém `works_fts` sincronizado via trigger."""
    _get_composer_or_404(conn, composer_id)

    fields = payload.model_fields_set
    if "name" in fields and payload.name is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O campo 'name' não pode ser nulo.",
        )

    updates: dict[str, Any] = {}
    for col in ("name", "complete_name", "birth_date", "death_date", "epoch", "nationality"):
        if col in fields:
            val = getattr(payload, col)
            if col == "complete_name" and val is None:
                val = payload.name or conn.execute(
                    "SELECT name FROM composers WHERE id = ?", (composer_id,)
                ).fetchone()["name"]
            updates[col] = val

    if updates:
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = [*updates.values(), composer_id]
        with conn:
            conn.execute(f"UPDATE composers SET {assignments} WHERE id = ?", params)

    return _get_composer_or_404(conn, composer_id)


@router.delete("/composers/{composer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_composer(
    composer_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> None:
    """Remove compositor se nenhuma de suas obras estiver vinculada a concertos."""
    _get_composer_or_404(conn, composer_id)
    try:
        with conn:
            conn.execute("DELETE FROM composers WHERE id = ?", (composer_id,))
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não é possível remover este compositor pois há obras dele vinculadas a concertos.",
        ) from None


# ============================================================================
# Obras
# ============================================================================


@router.get("/works", response_model=list[WorkOut])
def list_works(
    composer_id: int | None = None,
    q: str | None = None,
    genre: str | None = None,
    manual_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[WorkOut]:
    """Lista obras por compositor/gênero/termo FTS5."""
    if q is not None and q.strip():
        items = search_works_fts(
            conn,
            q,
            composer_id=composer_id,
            genre=genre,
            manual_only=manual_only,
            limit=limit,
            offset=offset,
        )
        return [WorkOut(**item) for item in items]

    conditions: list[str] = []
    params: list[Any] = []

    if composer_id is not None:
        conditions.append("w.composer_id = ?")
        params.append(composer_id)

    if genre is not None and genre.strip():
        conditions.append("LOWER(COALESCE(w.genre, '')) = LOWER(?)")
        params.append(genre.strip())

    if manual_only:
        conditions.append("w.open_opus_id IS NULL")

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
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
        FROM works w
        JOIN composers c ON c.id = w.composer_id
        {where_sql}
        ORDER BY c.name COLLATE NOCASE ASC, w.title COLLATE NOCASE ASC
        LIMIT ? OFFSET ?
        """,
        params,
    ).fetchall()

    return [WorkOut(**row_to_work_dict(row)) for row in rows]


@router.get("/works/{work_id}", response_model=WorkOut)
def get_work(
    work_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> WorkOut:
    return _get_work_or_404(conn, work_id)


@router.post("/works", response_model=WorkOut, status_code=status.HTTP_201_CREATED)
def create_work(
    payload: WorkCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> WorkOut:
    """Cadastra uma obra manual (`open_opus_id = NULL`), indexada automaticamente no FTS5."""
    _ensure_composer_exists(conn, payload.composer_id)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO works (
                composer_id, open_opus_id, title, subtitle, search_terms,
                genre, catalogue_number, composition_year
            ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.composer_id,
                payload.title,
                payload.subtitle,
                payload.search_terms,
                payload.genre,
                payload.catalogue_number,
                payload.composition_year,
            ),
        )
        new_id = int(cursor.lastrowid)
    return _get_work_or_404(conn, new_id)


@router.put("/works/{work_id}", response_model=WorkOut)
def update_work(
    work_id: int,
    payload: WorkUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> WorkOut:
    """Atualiza dados da obra e mantém `works_fts` sincronizado via trigger."""
    _get_work_or_404(conn, work_id)

    fields = payload.model_fields_set
    if "composer_id" in fields:
        if payload.composer_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="O campo 'composer_id' não pode ser nulo.",
            )
        _ensure_composer_exists(conn, payload.composer_id)

    if "title" in fields and payload.title is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O campo 'title' não pode ser nulo.",
        )

    updates: dict[str, Any] = {}
    for col in (
        "composer_id",
        "title",
        "subtitle",
        "search_terms",
        "genre",
        "catalogue_number",
        "composition_year",
    ):
        if col in fields:
            updates[col] = getattr(payload, col)

    if updates:
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = [*updates.values(), work_id]
        with conn:
            conn.execute(f"UPDATE works SET {assignments} WHERE id = ?", params)

    return _get_work_or_404(conn, work_id)


@router.delete("/works/{work_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_work(
    work_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> None:
    """Remove uma obra se ela não estiver vinculada a nenhum concerto."""
    _get_work_or_404(conn, work_id)
    try:
        with conn:
            conn.execute("DELETE FROM works WHERE id = ?", (work_id,))
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não é possível remover esta obra pois ela consta no programa de um concerto.",
        ) from None
