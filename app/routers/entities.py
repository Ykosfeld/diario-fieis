"""Endpoints CRUD para entidades auxiliares: locais (venues), grupos (ensembles) e intérpretes (performers)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.auth import require_auth
from app.database import get_db
from app.schemas import (
    EnsembleCreate,
    EnsembleOut,
    EnsembleUpdate,
    PerformerCreate,
    PerformerOut,
    PerformerUpdate,
    VenueCreate,
    VenueOut,
    VenueUpdate,
)
from app.services.search import fold_text

router = APIRouter(
    prefix="/api",
    dependencies=[Depends(require_auth)],
)


def _list_entity_rows(
    conn: sqlite3.Connection,
    table: str,
    *,
    q: str | None,
    limit: int,
    role: str | None = None,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"SELECT * FROM {table} ORDER BY name COLLATE NOCASE ASC"
    ).fetchall()

    folded_q = fold_text(q)
    folded_role = fold_text(role)

    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        if folded_q and folded_q not in fold_text(item.get("name")):
            continue
        if folded_role and folded_role not in fold_text(item.get("primary_role")):
            continue
        results.append(item)
        if len(results) >= limit:
            break
    return results


def _get_entity_or_404(
    conn: sqlite3.Connection,
    table: str,
    label: str,
    entity_id: int,
) -> dict[str, Any]:
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (entity_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{label} id={entity_id} não encontrado(a).",
        )
    return dict(row)


def _create_entity(
    conn: sqlite3.Connection,
    table: str,
    label: str,
    columns: tuple[str, ...],
    payload: BaseModel,
) -> dict[str, Any]:
    values = [getattr(payload, col) for col in columns]
    cols_sql = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    try:
        with conn:
            cursor = conn.execute(
                f"INSERT INTO {table} ({cols_sql}) VALUES ({placeholders})",
                values,
            )
            new_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Já existe um registro de {label.lower()} com o nome '{getattr(payload, 'name')}'.",
        ) from None
    return _get_entity_or_404(conn, table, label, new_id)


def _update_entity(
    conn: sqlite3.Connection,
    table: str,
    label: str,
    columns: tuple[str, ...],
    entity_id: int,
    payload: BaseModel,
) -> dict[str, Any]:
    _get_entity_or_404(conn, table, label, entity_id)
    fields = payload.model_fields_set
    if "name" in fields and getattr(payload, "name") is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O campo 'name' não pode ser nulo.",
        )

    updates = {col: getattr(payload, col) for col in columns if col in fields}
    if updates:
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = [*updates.values(), entity_id]
        try:
            with conn:
                conn.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", params)
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Já existe outro registro de {label.lower()} com o nome '{updates.get('name')}'.",
            ) from None

    return _get_entity_or_404(conn, table, label, entity_id)


def _delete_entity(
    conn: sqlite3.Connection,
    table: str,
    label: str,
    entity_id: int,
) -> None:
    _get_entity_or_404(conn, table, label, entity_id)
    try:
        with conn:
            conn.execute(f"DELETE FROM {table} WHERE id = ?", (entity_id,))
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Não é possível remover {label.lower()} pois está em uso em concertos registrados.",
        ) from None


# ============================================================================
# Locais (Venues)
# ============================================================================


@router.get("/venues", response_model=list[VenueOut], tags=["venues"])
def list_venues(
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[VenueOut]:
    return [VenueOut(**row) for row in _list_entity_rows(conn, "venues", q=q, limit=limit)]


@router.get("/venues/{venue_id}", response_model=VenueOut, tags=["venues"])
def get_venue(venue_id: int, conn: sqlite3.Connection = Depends(get_db)) -> VenueOut:
    return VenueOut(**_get_entity_or_404(conn, "venues", "Local", venue_id))


@router.post("/venues", response_model=VenueOut, status_code=status.HTTP_201_CREATED, tags=["venues"])
def create_venue(payload: VenueCreate, conn: sqlite3.Connection = Depends(get_db)) -> VenueOut:
    return VenueOut(**_create_entity(conn, "venues", "Local", ("name", "city", "country"), payload))


@router.put("/venues/{venue_id}", response_model=VenueOut, tags=["venues"])
def update_venue(
    venue_id: int, payload: VenueUpdate, conn: sqlite3.Connection = Depends(get_db)
) -> VenueOut:
    return VenueOut(
        **_update_entity(conn, "venues", "Local", ("name", "city", "country"), venue_id, payload)
    )


@router.delete("/venues/{venue_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["venues"])
def delete_venue(venue_id: int, conn: sqlite3.Connection = Depends(get_db)) -> None:
    _delete_entity(conn, "venues", "Local", venue_id)


# ============================================================================
# Grupos / Orquestras (Ensembles)
# ============================================================================


@router.get("/ensembles", response_model=list[EnsembleOut], tags=["ensembles"])
def list_ensembles(
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[EnsembleOut]:
    return [
        EnsembleOut(**row) for row in _list_entity_rows(conn, "ensembles", q=q, limit=limit)
    ]


@router.get("/ensembles/{ensemble_id}", response_model=EnsembleOut, tags=["ensembles"])
def get_ensemble(ensemble_id: int, conn: sqlite3.Connection = Depends(get_db)) -> EnsembleOut:
    return EnsembleOut(**_get_entity_or_404(conn, "ensembles", "Grupo", ensemble_id))


@router.post(
    "/ensembles",
    response_model=EnsembleOut,
    status_code=status.HTTP_201_CREATED,
    tags=["ensembles"],
)
def create_ensemble(
    payload: EnsembleCreate, conn: sqlite3.Connection = Depends(get_db)
) -> EnsembleOut:
    return EnsembleOut(
        **_create_entity(
            conn, "ensembles", "Grupo", ("name", "ensemble_type", "city", "country"), payload
        )
    )


@router.put("/ensembles/{ensemble_id}", response_model=EnsembleOut, tags=["ensembles"])
def update_ensemble(
    ensemble_id: int, payload: EnsembleUpdate, conn: sqlite3.Connection = Depends(get_db)
) -> EnsembleOut:
    return EnsembleOut(
        **_update_entity(
            conn,
            "ensembles",
            "Grupo",
            ("name", "ensemble_type", "city", "country"),
            ensemble_id,
            payload,
        )
    )


@router.delete(
    "/ensembles/{ensemble_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["ensembles"]
)
def delete_ensemble(ensemble_id: int, conn: sqlite3.Connection = Depends(get_db)) -> None:
    _delete_entity(conn, "ensembles", "Grupo", ensemble_id)


# ============================================================================
# Intérpretes e Regentes (Performers)
# ============================================================================


@router.get("/performers", response_model=list[PerformerOut], tags=["performers"])
def list_performers(
    q: str | None = None,
    role: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[PerformerOut]:
    return [
        PerformerOut(**row)
        for row in _list_entity_rows(conn, "performers", q=q, role=role, limit=limit)
    ]


@router.get("/performers/{performer_id}", response_model=PerformerOut, tags=["performers"])
def get_performer(performer_id: int, conn: sqlite3.Connection = Depends(get_db)) -> PerformerOut:
    return PerformerOut(**_get_entity_or_404(conn, "performers", "Intérprete", performer_id))


@router.post(
    "/performers",
    response_model=PerformerOut,
    status_code=status.HTTP_201_CREATED,
    tags=["performers"],
)
def create_performer(
    payload: PerformerCreate, conn: sqlite3.Connection = Depends(get_db)
) -> PerformerOut:
    return PerformerOut(
        **_create_entity(
            conn, "performers", "Intérprete", ("name", "primary_role", "nationality"), payload
        )
    )


@router.put("/performers/{performer_id}", response_model=PerformerOut, tags=["performers"])
def update_performer(
    performer_id: int, payload: PerformerUpdate, conn: sqlite3.Connection = Depends(get_db)
) -> PerformerOut:
    return PerformerOut(
        **_update_entity(
            conn,
            "performers",
            "Intérprete",
            ("name", "primary_role", "nationality"),
            performer_id,
            payload,
        )
    )


@router.delete(
    "/performers/{performer_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["performers"]
)
def delete_performer(performer_id: int, conn: sqlite3.Connection = Depends(get_db)) -> None:
    _delete_entity(conn, "performers", "Intérprete", performer_id)
