"""Endpoints analíticos (estilo Letterboxd / Last.fm) para o histórico de concertos."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Query

from app.auth import require_auth
from app.database import get_db
from app.schemas import (
    AnalyticsFiltersResponse,
    AnalyticsOverviewResponse,
    AnalyticsScope,
    AnalyticsSummary,
    BetHistoryItem,
    BetStats,
    EpochStatItem,
    GenreStatItem,
    HeardWorkItem,
    HeardWorksResponse,
    NationalityStatItem,
    PremiereItem,
    PremieresVsRepeats,
    TopComposerItem,
    TopConductorItem,
    TopEnsembleItem,
    TopSoloistItem,
    TopVenueItem,
    TopWorkItem,
    YearStatItem,
)
from app.services.bet import compute_bet_winner, compute_next_priority

router = APIRouter(
    prefix="/api/analytics",
    tags=["analytics"],
    dependencies=[Depends(require_auth)],
)


def _scope_sql(scope: AnalyticsScope, alias: str = "pi") -> str:
    """Retorna condição SQL correspondente ao escopo (íntegra, trechos ou bis)."""
    if scope == "full_works":
        return (
            f"({alias}.is_encore = 0 "
            f"AND ({alias}.movements_played IS NULL OR TRIM({alias}.movements_played) = ''))"
        )
    if scope == "program_only":
        return f"({alias}.is_encore = 0)"
    if scope == "excerpts_only":
        return (
            f"({alias}.is_encore = 1 "
            f"OR ({alias}.movements_played IS NOT NULL AND TRIM({alias}.movements_played) != ''))"
        )
    if scope == "encores_only":
        return f"({alias}.is_encore = 1)"
    return "1=1"


def _period_filters(
    year: str | None,
    season: str | None,
    alias: str = "c",
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if year is not None and year.strip():
        clauses.append(f"substr({alias}.concert_date, 1, 4) = ?")
        params.append(year.strip())
    if season is not None and season.strip():
        clauses.append(f"LOWER(COALESCE({alias}.season, '')) = LOWER(?)")
        params.append(season.strip())
    return clauses, params


def _concerts_where(
    scope: AnalyticsScope,
    year: str | None,
    season: str | None,
    alias: str = "c",
) -> tuple[str, list[Any]]:
    clauses, params = _period_filters(year, season, alias=alias)
    if scope != "all":
        scope_cond = _scope_sql(scope, alias="pi_scope")
        clauses.append(
            f"EXISTS (SELECT 1 FROM program_items pi_scope "
            f"WHERE pi_scope.concert_id = {alias}.id AND {scope_cond})"
        )
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _items_where(
    scope: AnalyticsScope,
    year: str | None,
    season: str | None,
    *,
    concert_alias: str = "c",
    item_alias: str = "pi",
) -> tuple[str, list[Any]]:
    clauses = [_scope_sql(scope, alias=item_alias)]
    period_clauses, params = _period_filters(year, season, alias=concert_alias)
    clauses.extend(period_clauses)
    return f"WHERE {' AND '.join(clauses)}", params


def _append_where_condition(base_where: str, condition: str) -> str:
    return f"{base_where} AND {condition}" if base_where else f"WHERE {condition}"


def _compute_bet_stats(
    conn: sqlite3.Connection,
    concerts_where: str,
    concerts_params: list[Any],
    limit: int,
) -> BetStats:
    """Calcula placar, taxa de acerto, número mais frequente e rodadas recentes da aposta."""
    completed_cond = (
        "(c.bet_result IS NOT NULL AND (c.bet_my_guess IS NOT NULL OR c.bet_dad_guess IS NOT NULL))"
    )
    any_bet_cond = (
        "(c.bet_my_guess IS NOT NULL OR c.bet_dad_guess IS NOT NULL OR c.bet_result IS NOT NULL)"
    )

    counts = conn.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN {completed_cond} THEN 1 ELSE 0 END), 0) AS total_games,
            COALESCE(SUM(CASE WHEN {any_bet_cond} AND NOT {completed_cond} THEN 1 ELSE 0 END), 0) AS pending_games,
            COALESCE(SUM(CASE
                WHEN {completed_cond} AND c.bet_my_guess IS NOT NULL AND c.bet_my_guess = c.bet_result
                THEN 1 ELSE 0
            END), 0) AS my_wins,
            COALESCE(SUM(CASE
                WHEN {completed_cond} AND c.bet_dad_guess IS NOT NULL AND c.bet_dad_guess = c.bet_result
                THEN 1 ELSE 0
            END), 0) AS dad_wins,
            COALESCE(SUM(CASE
                WHEN {completed_cond}
                 AND COALESCE(c.bet_my_guess, -1) != c.bet_result
                 AND COALESCE(c.bet_dad_guess, -1) != c.bet_result
                THEN 1 ELSE 0
            END), 0) AS no_winner_count
        FROM concerts c
        {concerts_where}
        """,
        concerts_params,
    ).fetchone()

    total_games = counts["total_games"]
    my_wins = counts["my_wins"]
    dad_wins = counts["dad_wins"]
    my_win_rate = round((my_wins / total_games) * 100, 1) if total_games > 0 else None
    dad_win_rate = round((dad_wins / total_games) * 100, 1) if total_games > 0 else None

    completed_where = _append_where_condition(concerts_where, completed_cond)
    common_row = conn.execute(
        f"""
        SELECT c.bet_result AS result_num, COUNT(*) AS cnt
        FROM concerts c
        {completed_where}
        GROUP BY c.bet_result
        ORDER BY cnt DESC, c.bet_result ASC
        LIMIT 1
        """,
        concerts_params,
    ).fetchone()

    last_completed = conn.execute(
        f"""
        SELECT c.concert_date, c.bet_my_guess, c.bet_dad_guess, c.bet_result
        FROM concerts c
        {completed_where}
        ORDER BY c.concert_date DESC, c.id DESC
        LIMIT 1
        """,
        concerts_params,
    ).fetchone()

    last_game_date = last_completed["concert_date"] if last_completed else None
    last_game_winner = (
        compute_bet_winner(
            last_completed["bet_my_guess"],
            last_completed["bet_dad_guess"],
            last_completed["bet_result"],
        )
        if last_completed
        else None
    )

    any_bet_where = _append_where_condition(concerts_where, any_bet_cond)
    recent_rows = conn.execute(
        f"""
        SELECT
            c.id AS concert_id,
            c.concert_date,
            v.name AS venue_name,
            c.bet_my_guess,
            c.bet_dad_guess,
            c.bet_result
        FROM concerts c
        LEFT JOIN venues v ON v.id = c.venue_id
        {any_bet_where}
        ORDER BY c.concert_date DESC, c.id DESC
        LIMIT ?
        """,
        [*concerts_params, limit],
    ).fetchall()

    recent_games = [
        BetHistoryItem(
            concert_id=row["concert_id"],
            concert_date=row["concert_date"],
            venue_name=row["venue_name"],
            bet_my_guess=row["bet_my_guess"],
            bet_dad_guess=row["bet_dad_guess"],
            bet_result=row["bet_result"],
            bet_winner=compute_bet_winner(
                row["bet_my_guess"], row["bet_dad_guess"], row["bet_result"]
            ),
        )
        for row in recent_rows
    ]

    return BetStats(
        total_games=total_games,
        pending_games=counts["pending_games"],
        my_wins=my_wins,
        dad_wins=dad_wins,
        no_winner_count=counts["no_winner_count"],
        my_win_rate=my_win_rate,
        dad_win_rate=dad_win_rate,
        most_common_result=common_row["result_num"] if common_row else None,
        most_common_result_count=common_row["cnt"] if common_row else 0,
        next_priority=compute_next_priority(last_game_winner),
        last_game_date=last_game_date,
        last_game_winner=last_game_winner,
        recent_games=recent_games,
    )


@router.get("/filters", response_model=AnalyticsFiltersResponse)
def get_analytics_filters(
    conn: sqlite3.Connection = Depends(get_db),
) -> AnalyticsFiltersResponse:
    """Retorna anos, temporadas, tipos e séries disponíveis para filtros."""
    years = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT substr(concert_date, 1, 4) AS y FROM concerts ORDER BY y DESC"
        ).fetchall()
        if row[0]
    ]
    seasons = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT season FROM concerts WHERE season IS NOT NULL AND TRIM(season) != '' "
            "ORDER BY season DESC"
        ).fetchall()
    ]
    concert_types = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT concert_type FROM concerts "
            "WHERE concert_type IS NOT NULL AND TRIM(concert_type) != '' "
            "ORDER BY concert_type COLLATE NOCASE ASC"
        ).fetchall()
    ]
    series = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT series FROM concerts WHERE series IS NOT NULL AND TRIM(series) != '' "
            "ORDER BY series COLLATE NOCASE ASC"
        ).fetchall()
    ]
    return AnalyticsFiltersResponse(
        years=years,
        seasons=seasons,
        concert_types=concert_types,
        series=series,
    )


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_analytics_overview(
    year: str | None = None,
    season: str | None = None,
    scope: AnalyticsScope = "all",
    limit: int = Query(10, ge=1, le=50),
    conn: sqlite3.Connection = Depends(get_db),
) -> AnalyticsOverviewResponse:
    """Consolida métricas gerais, rankings e estreias vs. repetições."""
    scope_cond = _scope_sql(scope, alias="pi")
    concerts_where, concerts_params = _concerts_where(scope, year, season, alias="c")
    items_where, items_params = _items_where(scope, year, season)
    period_clauses, period_params = _period_filters(year, season, alias="r")
    period_where_r = f"WHERE {' AND '.join(period_clauses)}" if period_clauses else ""

    # 1. Resumo de concertos e notas
    concert_stats = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_concerts,
            COUNT(DISTINCT venue_id) AS unique_venues_count,
            AVG(rating) AS average_rating
        FROM concerts c
        {concerts_where}
        """,
        concerts_params,
    ).fetchone()

    item_stats = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_program_items,
            COUNT(DISTINCT pi.work_id) AS unique_works_count,
            COUNT(DISTINCT w.composer_id) AS unique_composers_count,
            COALESCE(SUM(CASE
                WHEN pi.is_encore = 0 AND (pi.movements_played IS NULL OR TRIM(pi.movements_played) = '')
                THEN 1 ELSE 0
            END), 0) AS full_works_count,
            COALESCE(SUM(CASE
                WHEN pi.is_encore = 0 AND pi.movements_played IS NOT NULL AND TRIM(pi.movements_played) != ''
                THEN 1 ELSE 0
            END), 0) AS partial_movements_count,
            COALESCE(SUM(CASE WHEN pi.is_encore = 1 THEN 1 ELSE 0 END), 0) AS encores_count
        FROM program_items pi
        JOIN concerts c ON c.id = pi.concert_id
        JOIN works w ON w.id = pi.work_id
        {items_where}
        """,
        items_params,
    ).fetchone()

    # 2. Estreias pessoais vs. repetições (ranking calculado sobre todo o histórico do escopo)
    premiere_cte = f"""
        WITH ranked_hearings AS (
            SELECT
                pi.id AS program_item_id,
                pi.concert_id,
                pi.work_id,
                pi.is_encore,
                pi.movements_played,
                c.concert_date,
                c.season,
                c.venue_id,
                ROW_NUMBER() OVER (
                    PARTITION BY pi.work_id
                    ORDER BY c.concert_date ASC, c.id ASC, pi.order_index ASC, pi.id ASC
                ) AS hearing_number
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            WHERE {scope_cond}
        )
    """

    premiere_counts = conn.execute(
        f"""
        {premiere_cte}
        SELECT
            COALESCE(SUM(CASE WHEN r.hearing_number = 1 THEN 1 ELSE 0 END), 0) AS personal_premieres_count,
            COALESCE(SUM(CASE WHEN r.hearing_number > 1 THEN 1 ELSE 0 END), 0) AS repeated_performances_count,
            COUNT(DISTINCT CASE WHEN r.hearing_number > 1 THEN r.work_id END) AS unique_repeated_works_count
        FROM ranked_hearings r
        {period_where_r}
        """,
        period_params,
    ).fetchone()

    recent_premiere_where = (
        f"WHERE r.hearing_number = 1 AND {' AND '.join(period_clauses)}"
        if period_clauses
        else "WHERE r.hearing_number = 1"
    )
    recent_premieres = [
        PremiereItem(
            work_id=row["work_id"],
            title=row["title"],
            composer_name=row["composer_name"],
            concert_id=row["concert_id"],
            concert_date=row["concert_date"],
            venue_name=row["venue_name"],
            is_encore=bool(row["is_encore"]),
            movements_played=row["movements_played"],
        )
        for row in conn.execute(
            f"""
            {premiere_cte}
            SELECT
                r.work_id,
                w.title,
                comp.name AS composer_name,
                r.concert_id,
                r.concert_date,
                v.name AS venue_name,
                r.is_encore,
                r.movements_played
            FROM ranked_hearings r
            JOIN works w ON w.id = r.work_id
            JOIN composers comp ON comp.id = w.composer_id
            LEFT JOIN venues v ON v.id = r.venue_id
            {recent_premiere_where}
            ORDER BY r.concert_date DESC, r.concert_id DESC, r.program_item_id DESC
            LIMIT ?
            """,
            [*period_params, limit],
        ).fetchall()
    ]

    most_repeated_works = [
        TopWorkItem(**dict(row))
        for row in conn.execute(
            f"""
            {premiere_cte}
            SELECT
                w.id AS work_id,
                w.title,
                w.subtitle,
                w.catalogue_number,
                w.genre,
                comp.id AS composer_id,
                comp.name AS composer_name,
                COUNT(*) AS performances_count,
                MAX(r.concert_date) AS last_heard_date
            FROM ranked_hearings r
            JOIN works w ON w.id = r.work_id
            JOIN composers comp ON comp.id = w.composer_id
            {period_where_r}
            GROUP BY w.id
            HAVING MAX(r.hearing_number) > 1
            ORDER BY MAX(r.hearing_number) DESC, performances_count DESC, last_heard_date DESC, w.title ASC
            LIMIT ?
            """,
            [*period_params, limit],
        ).fetchall()
    ]

    avg_rating = concert_stats["average_rating"]
    summary = AnalyticsSummary(
        total_concerts=concert_stats["total_concerts"],
        total_program_items=item_stats["total_program_items"],
        unique_works_count=item_stats["unique_works_count"],
        unique_composers_count=item_stats["unique_composers_count"],
        unique_venues_count=concert_stats["unique_venues_count"],
        full_works_count=item_stats["full_works_count"],
        partial_movements_count=item_stats["partial_movements_count"],
        encores_count=item_stats["encores_count"],
        average_rating=round(float(avg_rating), 2) if avg_rating is not None else None,
        personal_premieres_count=premiere_counts["personal_premieres_count"],
        repeated_works_count=premiere_counts["unique_repeated_works_count"],
    )

    # 3. Rankings
    top_composers = [
        TopComposerItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                comp.id AS composer_id,
                comp.name,
                comp.complete_name,
                comp.epoch,
                comp.nationality,
                COUNT(*) AS performances_count,
                COUNT(DISTINCT pi.work_id) AS unique_works_count,
                COUNT(DISTINCT pi.concert_id) AS concerts_count
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            JOIN works w ON w.id = pi.work_id
            JOIN composers comp ON comp.id = w.composer_id
            {items_where}
            GROUP BY comp.id
            ORDER BY performances_count DESC, unique_works_count DESC, comp.name ASC
            LIMIT ?
            """,
            [*items_params, limit],
        ).fetchall()
    ]

    top_works = [
        TopWorkItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                w.id AS work_id,
                w.title,
                w.subtitle,
                w.catalogue_number,
                w.genre,
                comp.id AS composer_id,
                comp.name AS composer_name,
                COUNT(*) AS performances_count,
                MAX(c.concert_date) AS last_heard_date
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            JOIN works w ON w.id = pi.work_id
            JOIN composers comp ON comp.id = w.composer_id
            {items_where}
            GROUP BY w.id
            ORDER BY performances_count DESC, last_heard_date DESC, w.title ASC
            LIMIT ?
            """,
            [*items_params, limit],
        ).fetchall()
    ]

    # Regentes: combina `concerts.conductor_id` + `program_item_performers` com papel de regente
    cond_main_where = (
        f"{concerts_where} AND c.conductor_id IS NOT NULL"
        if concerts_where
        else "WHERE c.conductor_id IS NOT NULL"
    )
    cond_item_where = (
        f"{items_where} AND (LOWER(pip.role) LIKE '%conductor%' OR LOWER(pip.role) LIKE '%regente%')"
    )
    top_conductors = [
        TopConductorItem(**dict(row))
        for row in conn.execute(
            f"""
            WITH conductor_appearances AS (
                SELECT c.conductor_id AS performer_id, c.id AS concert_id
                FROM concerts c
                {cond_main_where}
                UNION
                SELECT pip.performer_id AS performer_id, c.id AS concert_id
                FROM program_item_performers pip
                JOIN program_items pi ON pi.id = pip.program_item_id
                JOIN concerts c ON c.id = pi.concert_id
                {cond_item_where}
            )
            SELECT
                p.id AS performer_id,
                p.name,
                p.nationality,
                COUNT(DISTINCT ca.concert_id) AS concerts_count
            FROM conductor_appearances ca
            JOIN performers p ON p.id = ca.performer_id
            GROUP BY p.id
            ORDER BY concerts_count DESC, p.name ASC
            LIMIT ?
            """,
            [*concerts_params, *items_params, limit],
        ).fetchall()
    ]

    soloist_where = (
        f"{items_where} AND NOT ("
        "LOWER(pip.role) LIKE '%conductor%' OR LOWER(pip.role) LIKE '%regente%'"
        ")"
    )
    top_soloists = [
        TopSoloistItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                p.id AS performer_id,
                p.name,
                p.primary_role,
                p.nationality,
                COUNT(*) AS appearances_count,
                COUNT(DISTINCT c.id) AS concerts_count
            FROM program_item_performers pip
            JOIN program_items pi ON pi.id = pip.program_item_id
            JOIN concerts c ON c.id = pi.concert_id
            JOIN performers p ON p.id = pip.performer_id
            {soloist_where}
            GROUP BY p.id
            ORDER BY appearances_count DESC, concerts_count DESC, p.name ASC
            LIMIT ?
            """,
            [*items_params, limit],
        ).fetchall()
    ]

    venue_where = (
        f"{concerts_where} AND c.venue_id IS NOT NULL"
        if concerts_where
        else "WHERE c.venue_id IS NOT NULL"
    )
    top_venues = [
        TopVenueItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                v.id AS venue_id,
                v.name,
                v.city,
                v.country,
                COUNT(*) AS concerts_count
            FROM concerts c
            JOIN venues v ON v.id = c.venue_id
            {venue_where}
            GROUP BY v.id
            ORDER BY concerts_count DESC, v.name ASC
            LIMIT ?
            """,
            [*concerts_params, limit],
        ).fetchall()
    ]

    ensemble_where = (
        f"{concerts_where} AND c.ensemble_id IS NOT NULL"
        if concerts_where
        else "WHERE c.ensemble_id IS NOT NULL"
    )
    top_ensembles = [
        TopEnsembleItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                e.id AS ensemble_id,
                e.name,
                e.ensemble_type,
                COUNT(*) AS concerts_count
            FROM concerts c
            JOIN ensembles e ON e.id = c.ensemble_id
            {ensemble_where}
            GROUP BY e.id
            ORDER BY concerts_count DESC, e.name ASC
            LIMIT ?
            """,
            [*concerts_params, limit],
        ).fetchall()
    ]

    # 4. Distribuições por período, nacionalidade, gênero e ano
    by_epoch = [
        EpochStatItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(comp.epoch), ''), 'Não informado') AS epoch,
                COUNT(*) AS performances_count,
                COUNT(DISTINCT pi.work_id) AS unique_works_count,
                COUNT(DISTINCT comp.id) AS unique_composers_count
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            JOIN works w ON w.id = pi.work_id
            JOIN composers comp ON comp.id = w.composer_id
            {items_where}
            GROUP BY COALESCE(NULLIF(TRIM(comp.epoch), ''), 'Não informado')
            ORDER BY performances_count DESC, epoch ASC
            """,
            items_params,
        ).fetchall()
    ]

    by_nationality = [
        NationalityStatItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(comp.nationality), ''), 'Não informada') AS nationality,
                COUNT(*) AS performances_count,
                COUNT(DISTINCT comp.id) AS unique_composers_count
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            JOIN works w ON w.id = pi.work_id
            JOIN composers comp ON comp.id = w.composer_id
            {items_where}
            GROUP BY COALESCE(NULLIF(TRIM(comp.nationality), ''), 'Não informada')
            ORDER BY performances_count DESC, nationality ASC
            """,
            items_params,
        ).fetchall()
    ]

    by_genre = [
        GenreStatItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(w.genre), ''), 'Não informado') AS genre,
                COUNT(*) AS performances_count,
                COUNT(DISTINCT pi.work_id) AS unique_works_count
            FROM program_items pi
            JOIN concerts c ON c.id = pi.concert_id
            JOIN works w ON w.id = pi.work_id
            {items_where}
            GROUP BY COALESCE(NULLIF(TRIM(w.genre), ''), 'Não informado')
            ORDER BY performances_count DESC, genre ASC
            """,
            items_params,
        ).fetchall()
    ]

    by_year = [
        YearStatItem(**dict(row))
        for row in conn.execute(
            f"""
            SELECT
                substr(c.concert_date, 1, 4) AS year,
                COUNT(DISTINCT c.id) AS concerts_count,
                COUNT(pi.id) AS program_items_count
            FROM concerts c
            LEFT JOIN program_items pi ON pi.concert_id = c.id AND {scope_cond}
            {concerts_where}
            GROUP BY substr(c.concert_date, 1, 4)
            ORDER BY year DESC
            """,
            concerts_params,
        ).fetchall()
    ]

    bet_stats = _compute_bet_stats(conn, concerts_where, concerts_params, limit)

    return AnalyticsOverviewResponse(
        scope=scope,
        year=year.strip() if year and year.strip() else None,
        season=season.strip() if season and season.strip() else None,
        summary=summary,
        bet_stats=bet_stats,
        top_composers=top_composers,
        top_works=top_works,
        top_conductors=top_conductors,
        top_soloists=top_soloists,
        top_venues=top_venues,
        top_ensembles=top_ensembles,
        by_epoch=by_epoch,
        by_nationality=by_nationality,
        by_genre=by_genre,
        by_year=by_year,
        premieres_vs_repeats=PremieresVsRepeats(
            personal_premieres_count=premiere_counts["personal_premieres_count"],
            repeated_performances_count=premiere_counts["repeated_performances_count"],
            unique_repeated_works_count=premiere_counts["unique_repeated_works_count"],
            recent_premieres=recent_premieres,
            most_repeated_works=most_repeated_works,
        ),
    )


@router.get("/works", response_model=HeardWorksResponse)
def list_heard_works(
    year: str | None = None,
    season: str | None = None,
    scope: AnalyticsScope = "all",
    only_repeated: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_db),
) -> HeardWorksResponse:
    """Lista todas as obras ouvidas com frequência e datas da 1ª e última audição."""
    items_where, items_params = _items_where(scope, year, season)
    having_sql = "HAVING COUNT(*) > 1" if only_repeated else ""

    rows = conn.execute(
        f"""
        SELECT
            w.id AS work_id,
            w.title,
            w.subtitle,
            w.catalogue_number,
            w.genre,
            comp.id AS composer_id,
            comp.name AS composer_name,
            comp.epoch AS composer_epoch,
            COUNT(*) AS performances_count,
            MIN(c.concert_date) AS first_heard_date,
            MAX(c.concert_date) AS last_heard_date
        FROM program_items pi
        JOIN concerts c ON c.id = pi.concert_id
        JOIN works w ON w.id = pi.work_id
        JOIN composers comp ON comp.id = w.composer_id
        {items_where}
        GROUP BY w.id
        {having_sql}
        ORDER BY performances_count DESC, last_heard_date DESC, comp.name ASC, w.title ASC
        """,
        items_params,
    ).fetchall()

    total = len(rows)
    items = [
        HeardWorkItem(
            **dict(row),
            is_repeated=row["performances_count"] > 1,
        )
        for row in rows[offset : offset + limit]
    ]
    return HeardWorksResponse(items=items, total=total, limit=limit, offset=offset)
