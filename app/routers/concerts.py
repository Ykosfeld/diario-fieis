"""Endpoints CRUD de concertos, programa, solistas e upload de fotos dos programas."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError

from app.auth import require_auth
from app.config import get_settings
from app.database import get_db
from app.schemas import (
    BetStatusResponse,
    ConcertCreate,
    ConcertListResponse,
    ConcertOut,
    ConcertUpdate,
    EnsembleOut,
    PerformerOut,
    ProgramItemInput,
    ProgramItemOut,
    ProgramItemPerformerOut,
    VenueOut,
)
from app.services.bet import (
    compute_bet_winner,
    compute_next_priority,
    fetch_latest_completed_bet,
)
from app.services.search import fold_text

router = APIRouter(
    prefix="/api",
    tags=["concerts"],
    dependencies=[Depends(require_auth)],
)

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_DIMENSION = 2000


def _validate_concert_references(
    conn: sqlite3.Connection,
    *,
    venue_id: int | None,
    ensemble_id: int | None,
    conductor_id: int | None,
    program_items: list[ProgramItemInput] | None,
) -> None:
    """Valida existência de chaves estrangeiras antes de gravar o concerto."""
    if venue_id is not None:
        if not conn.execute("SELECT 1 FROM venues WHERE id = ?", (venue_id,)).fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Local id={venue_id} não encontrado.",
            )

    if ensemble_id is not None:
        if not conn.execute("SELECT 1 FROM ensembles WHERE id = ?", (ensemble_id,)).fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Grupo/orquestra id={ensemble_id} não encontrado(a).",
            )

    if conductor_id is not None:
        if not conn.execute("SELECT 1 FROM performers WHERE id = ?", (conductor_id,)).fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Regente id={conductor_id} não encontrado(a).",
            )

    if not program_items:
        return

    work_ids = sorted({item.work_id for item in program_items})
    placeholders = ", ".join("?" for _ in work_ids)
    found_works = {
        row["id"]
        for row in conn.execute(
            f"SELECT id FROM works WHERE id IN ({placeholders})", work_ids
        ).fetchall()
    }
    missing_works = [wid for wid in work_ids if wid not in found_works]
    if missing_works:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Obra(s) não encontrada(s): {missing_works}.",
        )

    performer_ids = sorted(
        {p.performer_id for item in program_items for p in item.performers}
    )
    if performer_ids:
        p_placeholders = ", ".join("?" for _ in performer_ids)
        found_performers = {
            row["id"]
            for row in conn.execute(
                f"SELECT id FROM performers WHERE id IN ({p_placeholders})",
                performer_ids,
            ).fetchall()
        }
        missing_performers = [pid for pid in performer_ids if pid not in found_performers]
        if missing_performers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Intérprete(s) não encontrado(s): {missing_performers}.",
            )


def _insert_program_items(
    conn: sqlite3.Connection,
    concert_id: int,
    program_items: list[ProgramItemInput],
) -> None:
    """Insere os itens do programa e seus respectivos solistas/intérpretes."""
    for idx, item in enumerate(program_items, start=1):
        order_idx = item.order_index if item.order_index is not None else idx
        cursor = conn.execute(
            """
            INSERT INTO program_items (
                concert_id, work_id, order_index, is_encore, movements_played, notes
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                concert_id,
                item.work_id,
                order_idx,
                1 if item.is_encore else 0,
                item.movements_played,
                item.notes,
            ),
        )
        program_item_id = int(cursor.lastrowid)

        seen_performer_roles: set[tuple[int, str]] = set()
        for perf in item.performers:
            key = (perf.performer_id, perf.role)
            if key in seen_performer_roles:
                continue
            seen_performer_roles.add(key)
            conn.execute(
                """
                INSERT INTO program_item_performers (program_item_id, performer_id, role)
                VALUES (?, ?, ?)
                """,
                (program_item_id, perf.performer_id, perf.role),
            )


def _fetch_lookup_map(
    conn: sqlite3.Connection,
    table: str,
    ids: set[int],
) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    id_list = sorted(ids)
    placeholders = ", ".join("?" for _ in id_list)
    rows = conn.execute(
        f"SELECT * FROM {table} WHERE id IN ({placeholders})", id_list
    ).fetchall()
    return {row["id"]: dict(row) for row in rows}


def _hydrate_concerts(
    conn: sqlite3.Connection,
    concert_rows: list[sqlite3.Row],
) -> list[ConcertOut]:
    """Carrega locais, grupos, regentes, obras e solistas em lote (sem N+1)."""
    if not concert_rows:
        return []

    concert_ids = [row["id"] for row in concert_rows]
    venue_ids = {row["venue_id"] for row in concert_rows if row["venue_id"] is not None}
    ensemble_ids = {row["ensemble_id"] for row in concert_rows if row["ensemble_id"] is not None}
    conductor_ids = {row["conductor_id"] for row in concert_rows if row["conductor_id"] is not None}

    venues_map = _fetch_lookup_map(conn, "venues", venue_ids)
    ensembles_map = _fetch_lookup_map(conn, "ensembles", ensemble_ids)
    conductors_map = _fetch_lookup_map(conn, "performers", conductor_ids)

    c_placeholders = ", ".join("?" for _ in concert_ids)
    item_rows = conn.execute(
        f"""
        SELECT
            pi.*,
            w.title AS work_title,
            w.subtitle AS work_subtitle,
            w.genre AS work_genre,
            w.catalogue_number AS work_catalogue_number,
            c.id AS composer_id,
            c.name AS composer_name,
            c.complete_name AS composer_complete_name,
            c.epoch AS composer_epoch
        FROM program_items pi
        JOIN works w ON w.id = pi.work_id
        JOIN composers c ON c.id = w.composer_id
        WHERE pi.concert_id IN ({c_placeholders})
        ORDER BY pi.concert_id ASC, pi.order_index ASC, pi.id ASC
        """,
        concert_ids,
    ).fetchall()

    item_ids = [row["id"] for row in item_rows]
    performers_by_item: dict[int, list[ProgramItemPerformerOut]] = {}
    if item_ids:
        i_placeholders = ", ".join("?" for _ in item_ids)
        perf_rows = conn.execute(
            f"""
            SELECT
                pip.program_item_id,
                pip.performer_id,
                pip.role,
                p.name AS performer_name,
                p.primary_role
            FROM program_item_performers pip
            JOIN performers p ON p.id = pip.performer_id
            WHERE pip.program_item_id IN ({i_placeholders})
            ORDER BY pip.program_item_id ASC, pip.role COLLATE NOCASE ASC, p.name COLLATE NOCASE ASC
            """,
            item_ids,
        ).fetchall()
        for prow in perf_rows:
            performers_by_item.setdefault(prow["program_item_id"], []).append(
                ProgramItemPerformerOut(
                    performer_id=prow["performer_id"],
                    performer_name=prow["performer_name"],
                    primary_role=prow["primary_role"],
                    role=prow["role"],
                )
            )

    items_by_concert: dict[int, list[ProgramItemOut]] = {}
    for irow in item_rows:
        is_encore = bool(irow["is_encore"])
        movements = irow["movements_played"]
        is_full_work = (not is_encore) and (movements is None or not str(movements).strip())
        items_by_concert.setdefault(irow["concert_id"], []).append(
            ProgramItemOut(
                id=irow["id"],
                concert_id=irow["concert_id"],
                work_id=irow["work_id"],
                work_title=irow["work_title"],
                work_subtitle=irow["work_subtitle"],
                work_genre=irow["work_genre"],
                work_catalogue_number=irow["work_catalogue_number"],
                composer_id=irow["composer_id"],
                composer_name=irow["composer_name"],
                composer_complete_name=irow["composer_complete_name"],
                composer_epoch=irow["composer_epoch"],
                order_index=irow["order_index"],
                is_encore=is_encore,
                movements_played=movements,
                is_full_work=is_full_work,
                notes=irow["notes"],
                performers=performers_by_item.get(irow["id"], []),
            )
        )

    result: list[ConcertOut] = []
    for crow in concert_rows:
        img_path = crow["program_image_path"]
        venue_data = venues_map.get(crow["venue_id"]) if crow["venue_id"] is not None else None
        ensemble_data = (
            ensembles_map.get(crow["ensemble_id"]) if crow["ensemble_id"] is not None else None
        )
        conductor_data = (
            conductors_map.get(crow["conductor_id"]) if crow["conductor_id"] is not None else None
        )
        bet_my_guess = crow["bet_my_guess"]
        bet_dad_guess = crow["bet_dad_guess"]
        bet_result = crow["bet_result"]
        result.append(
            ConcertOut(
                id=crow["id"],
                concert_date=crow["concert_date"],
                venue=VenueOut(**venue_data) if venue_data else None,
                ensemble=EnsembleOut(**ensemble_data) if ensemble_data else None,
                conductor=PerformerOut(**conductor_data) if conductor_data else None,
                concert_type=crow["concert_type"],
                series=crow["series"],
                season=crow["season"],
                seat=crow["seat"],
                program_image_path=img_path,
                program_image_url=f"/api/uploads/{img_path}" if img_path else None,
                rating=crow["rating"],
                notes=crow["notes"],
                dad_notes=crow["dad_notes"],
                bet_my_guess=bet_my_guess,
                bet_dad_guess=bet_dad_guess,
                bet_result=bet_result,
                bet_winner=compute_bet_winner(bet_my_guess, bet_dad_guess, bet_result),
                created_at=crow["created_at"],
                program_items=items_by_concert.get(crow["id"], []),
            )
        )
    return result


def _get_concert_row_or_404(conn: sqlite3.Connection, concert_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM concerts WHERE id = ?", (concert_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Concerto id={concert_id} não encontrado.",
        )
    return row


def _delete_upload_if_unreferenced(conn: sqlite3.Connection, filename: str | None) -> None:
    """Remove o arquivo de imagem de `uploads_dir` se nenhum outro concerto o referenciar."""
    if not filename:
        return
    in_use = conn.execute(
        "SELECT 1 FROM concerts WHERE program_image_path = ? LIMIT 1", (filename,)
    ).fetchone()
    if in_use is not None:
        return

    uploads_dir = get_settings().uploads_dir.resolve()
    candidate = (uploads_dir / filename).resolve()
    if candidate.parent == uploads_dir and candidate.is_file():
        candidate.unlink(missing_ok=True)


def _concert_search_haystack(concert: ConcertOut) -> str:
    parts: list[str] = [
        concert.concert_date,
        concert.concert_type or "",
        concert.series or "",
        concert.season or "",
        concert.seat or "",
        concert.notes or "",
        concert.dad_notes or "",
        concert.venue.name if concert.venue else "",
        concert.venue.city or "" if concert.venue else "",
        concert.ensemble.name if concert.ensemble else "",
        concert.conductor.name if concert.conductor else "",
    ]
    for item in concert.program_items:
        parts.extend(
            [
                item.work_title,
                item.work_subtitle or "",
                item.work_catalogue_number or "",
                item.composer_name,
                item.composer_complete_name,
                item.movements_played or "",
                item.notes or "",
            ]
        )
        parts.extend(perf.performer_name for perf in item.performers)
    return fold_text(" ".join(parts))


# ============================================================================
# Endpoints CRUD de Concertos
# ============================================================================


@router.get("/concerts", response_model=ConcertListResponse)
def list_concerts(
    year: str | None = None,
    season: str | None = None,
    venue_id: int | None = None,
    ensemble_id: int | None = None,
    conductor_id: int | None = None,
    composer_id: int | None = None,
    work_id: int | None = None,
    concert_type: str | None = None,
    series: str | None = None,
    q: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertListResponse:
    """Lista concertos ordenados do mais recente para o mais antigo com filtros ricos."""
    conditions: list[str] = []
    params: list[Any] = []

    if year is not None and year.strip():
        conditions.append("substr(c.concert_date, 1, 4) = ?")
        params.append(year.strip())

    if season is not None and season.strip():
        conditions.append("LOWER(COALESCE(c.season, '')) = LOWER(?)")
        params.append(season.strip())

    if venue_id is not None:
        conditions.append("c.venue_id = ?")
        params.append(venue_id)

    if ensemble_id is not None:
        conditions.append("c.ensemble_id = ?")
        params.append(ensemble_id)

    if conductor_id is not None:
        conditions.append(
            """
            (
                c.conductor_id = ?
                OR EXISTS (
                    SELECT 1
                    FROM program_items pi
                    JOIN program_item_performers pip ON pip.program_item_id = pi.id
                    WHERE pi.concert_id = c.id
                      AND pip.performer_id = ?
                      AND (
                          LOWER(pip.role) LIKE '%conductor%'
                          OR LOWER(pip.role) LIKE '%regente%'
                      )
                )
            )
            """
        )
        params.extend([conductor_id, conductor_id])

    if composer_id is not None:
        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM program_items pi
                JOIN works w ON w.id = pi.work_id
                WHERE pi.concert_id = c.id AND w.composer_id = ?
            )
            """
        )
        params.append(composer_id)

    if work_id is not None:
        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM program_items pi
                WHERE pi.concert_id = c.id AND pi.work_id = ?
            )
            """
        )
        params.append(work_id)

    if concert_type is not None and concert_type.strip():
        conditions.append("LOWER(COALESCE(c.concert_type, '')) = LOWER(?)")
        params.append(concert_type.strip())

    if series is not None and series.strip():
        conditions.append("LOWER(COALESCE(c.series, '')) = LOWER(?)")
        params.append(series.strip())

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    folded_q = fold_text(q)

    if not folded_q:
        total = conn.execute(
            f"SELECT COUNT(*) FROM concerts c {where_sql}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT c.*
            FROM concerts c
            {where_sql}
            ORDER BY c.concert_date DESC, c.id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
        items = _hydrate_concerts(conn, rows)
        return ConcertListResponse(items=items, total=total, limit=limit, offset=offset)

    # Busca textual sem acentos sobre metadados e repertório completo
    candidate_rows = conn.execute(
        f"""
        SELECT c.*
        FROM concerts c
        {where_sql}
        ORDER BY c.concert_date DESC, c.id DESC
        """,
        params,
    ).fetchall()
    hydrated = _hydrate_concerts(conn, candidate_rows)
    terms = folded_q.split()
    filtered = [
        concert
        for concert in hydrated
        if all(term in _concert_search_haystack(concert) for term in terms)
    ]
    total = len(filtered)
    return ConcertListResponse(
        items=filtered[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/concerts/bet-status", response_model=BetStatusResponse)
def get_bet_status(
    conn: sqlite3.Connection = Depends(get_db),
) -> BetStatusResponse:
    """Retorna o desfecho da última aposta concluída e de quem é a prioridade."""
    row = fetch_latest_completed_bet(conn)
    if row is None:
        return BetStatusResponse(has_history=False)

    last_winner = compute_bet_winner(
        row["bet_my_guess"], row["bet_dad_guess"], row["bet_result"]
    )
    return BetStatusResponse(
        has_history=True,
        priority_player=compute_next_priority(last_winner),
        last_concert_id=row["id"],
        last_concert_date=row["concert_date"],
        last_venue_name=row["venue_name"],
        last_bet_my_guess=row["bet_my_guess"],
        last_bet_dad_guess=row["bet_dad_guess"],
        last_bet_result=row["bet_result"],
        last_bet_winner=last_winner,
    )


@router.get("/concerts/{concert_id}", response_model=ConcertOut)
def get_concert(
    concert_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertOut:
    row = _get_concert_row_or_404(conn, concert_id)
    return _hydrate_concerts(conn, [row])[0]


@router.post("/concerts", response_model=ConcertOut, status_code=status.HTTP_201_CREATED)
def create_concert(
    payload: ConcertCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertOut:
    """Cria um concerto e todo o seu programa/solistas de forma transacional."""
    _validate_concert_references(
        conn,
        venue_id=payload.venue_id,
        ensemble_id=payload.ensemble_id,
        conductor_id=payload.conductor_id,
        program_items=payload.program_items,
    )

    season = payload.season or str(payload.concert_date.year)
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO concerts (
                concert_date, venue_id, ensemble_id, conductor_id,
                concert_type, series, season, seat, rating, notes, dad_notes,
                bet_my_guess, bet_dad_guess, bet_result
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.concert_date.isoformat(),
                payload.venue_id,
                payload.ensemble_id,
                payload.conductor_id,
                payload.concert_type,
                payload.series,
                season,
                payload.seat,
                payload.rating,
                payload.notes,
                payload.dad_notes,
                payload.bet_my_guess,
                payload.bet_dad_guess,
                payload.bet_result,
            ),
        )
        concert_id = int(cursor.lastrowid)
        _insert_program_items(conn, concert_id, payload.program_items)

    row = _get_concert_row_or_404(conn, concert_id)
    return _hydrate_concerts(conn, [row])[0]


@router.put("/concerts/{concert_id}", response_model=ConcertOut)
def update_concert(
    concert_id: int,
    payload: ConcertUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertOut:
    """Atualiza metadados do concerto e substitui `program_items` se informado."""
    existing_row = _get_concert_row_or_404(conn, concert_id)

    fields = payload.model_fields_set
    if "concert_date" in fields and payload.concert_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O campo 'concert_date' não pode ser nulo.",
        )

    if "program_items" in fields and payload.program_items is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="O campo 'program_items' deve ser uma lista quando enviado.",
        )

    effective_my_guess = (
        payload.bet_my_guess if "bet_my_guess" in fields else existing_row["bet_my_guess"]
    )
    effective_dad_guess = (
        payload.bet_dad_guess if "bet_dad_guess" in fields else existing_row["bet_dad_guess"]
    )
    if (
        effective_my_guess is not None
        and effective_dad_guess is not None
        and effective_my_guess == effective_dad_guess
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Os palpites devem ser números diferentes entre si.",
        )

    _validate_concert_references(
        conn,
        venue_id=payload.venue_id if "venue_id" in fields else None,
        ensemble_id=payload.ensemble_id if "ensemble_id" in fields else None,
        conductor_id=payload.conductor_id if "conductor_id" in fields else None,
        program_items=payload.program_items if "program_items" in fields else None,
    )

    updates: dict[str, Any] = {}
    if "concert_date" in fields and payload.concert_date is not None:
        updates["concert_date"] = payload.concert_date.isoformat()

    for col in (
        "venue_id",
        "ensemble_id",
        "conductor_id",
        "concert_type",
        "series",
        "season",
        "seat",
        "rating",
        "notes",
        "dad_notes",
        "bet_my_guess",
        "bet_dad_guess",
        "bet_result",
    ):
        if col in fields:
            updates[col] = getattr(payload, col)

    with conn:
        if updates:
            assignments = ", ".join(f"{col} = ?" for col in updates)
            params = [*updates.values(), concert_id]
            conn.execute(f"UPDATE concerts SET {assignments} WHERE id = ?", params)

        if "program_items" in fields and payload.program_items is not None:
            conn.execute("DELETE FROM program_items WHERE concert_id = ?", (concert_id,))
            _insert_program_items(conn, concert_id, payload.program_items)

    row = _get_concert_row_or_404(conn, concert_id)
    return _hydrate_concerts(conn, [row])[0]


@router.delete("/concerts/{concert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_concert(
    concert_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> None:
    """Remove o concerto, seu programa em cascata e eventual imagem órfã."""
    row = _get_concert_row_or_404(conn, concert_id)
    image_path = row["program_image_path"]
    with conn:
        conn.execute("DELETE FROM concerts WHERE id = ?", (concert_id,))
    _delete_upload_if_unreferenced(conn, image_path)


# ============================================================================
# Upload e Leitura de Fotos de Programas
# ============================================================================


@router.post("/concerts/{concert_id}/program-image", response_model=ConcertOut)
async def upload_program_image(
    concert_id: int,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertOut:
    """Valida, redimensiona (máx. 2000px) e salva a foto do programa em JPEG."""
    existing_row = _get_concert_row_or_404(conn, concert_id)
    old_image = existing_row["program_image_path"]

    chunks: list[bytes] = []
    total_size = 0
    while chunk := await file.read(1024 * 1024):
        total_size += len(chunk)
        if total_size > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Arquivo excede o limite de 15 MB.",
            )
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Arquivo vazio.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            normalized = ImageOps.exif_transpose(img)
            if normalized.mode in ("RGBA", "LA") or (
                normalized.mode == "P" and "transparency" in normalized.info
            ):
                rgba = normalized.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb = background
            else:
                rgb = normalized.convert("RGB")
            rgb.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION))

            uploads_dir = get_settings().uploads_dir
            uploads_dir.mkdir(parents=True, exist_ok=True)
            filename = f"concert_{concert_id}_{uuid4().hex[:8]}.jpg"
            dest = uploads_dir / filename
            rgb.save(dest, format="JPEG", quality=85, optimize=True)
    except (UnidentifiedImageError, OSError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O arquivo enviado não é uma imagem válida.",
        ) from None

    with conn:
        conn.execute(
            "UPDATE concerts SET program_image_path = ? WHERE id = ?",
            (filename, concert_id),
        )

    if old_image and old_image != filename:
        _delete_upload_if_unreferenced(conn, old_image)

    updated_row = _get_concert_row_or_404(conn, concert_id)
    return _hydrate_concerts(conn, [updated_row])[0]


@router.delete("/concerts/{concert_id}/program-image", response_model=ConcertOut)
def delete_program_image(
    concert_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> ConcertOut:
    """Desvincula e remove a foto do programa associada ao concerto."""
    existing_row = _get_concert_row_or_404(conn, concert_id)
    old_image = existing_row["program_image_path"]

    with conn:
        conn.execute(
            "UPDATE concerts SET program_image_path = NULL WHERE id = ?",
            (concert_id,),
        )

    _delete_upload_if_unreferenced(conn, old_image)
    updated_row = _get_concert_row_or_404(conn, concert_id)
    return _hydrate_concerts(conn, [updated_row])[0]


@router.get("/uploads/{filename}")
def get_uploaded_file(filename: str) -> FileResponse:
    """Serve uma foto salva em `UPLOADS_DIR` com validação contra path traversal."""
    if (
        not filename
        or "/" in filename
        or "\\" in filename
        or ".." in filename
        or Path(filename).name != filename
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo não encontrado.",
        )

    uploads_dir = get_settings().uploads_dir.resolve()
    target = (uploads_dir / filename).resolve()
    if target.parent != uploads_dir or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo não encontrado.",
        )

    return FileResponse(target)
