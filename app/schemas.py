"""Modelos Pydantic da API (entrada, saída e analytics)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.services.bet import BetPriorityPlayer, BetWinner


def _normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _normalize_required_text(value: Any) -> str:
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campo obrigatório não pode ser vazio.")
        return cleaned
    raise ValueError("Texto inválido.")


OptionalText = Annotated[str | None, BeforeValidator(_normalize_optional_text)]
RequiredText = Annotated[str, BeforeValidator(_normalize_required_text)]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# Health e Autenticação
# ============================================================================


class HealthResponse(APIModel):
    status: Literal["ok"]
    database_path: str
    composers_count: int
    works_count: int
    concerts_count: int
    auth_enabled: bool


class AuthStatusResponse(APIModel):
    auth_enabled: bool
    authenticated: bool


class LoginRequest(APIModel):
    password: str


# ============================================================================
# Catálogo Musical (Compositores e Obras)
# ============================================================================


class ComposerCreate(APIModel):
    name: RequiredText
    complete_name: OptionalText = None
    birth_date: OptionalText = None
    death_date: OptionalText = None
    epoch: OptionalText = None
    nationality: OptionalText = None


class ComposerUpdate(APIModel):
    name: RequiredText | None = None
    complete_name: OptionalText = None
    birth_date: OptionalText = None
    death_date: OptionalText = None
    epoch: OptionalText = None
    nationality: OptionalText = None


class ComposerOut(APIModel):
    id: int
    name: str
    complete_name: str
    birth_date: str | None = None
    death_date: str | None = None
    epoch: str | None = None
    nationality: str | None = None
    is_manual: bool
    works_count: int = 0


class WorkCreate(APIModel):
    composer_id: int
    title: RequiredText
    subtitle: OptionalText = None
    search_terms: OptionalText = None
    genre: OptionalText = None
    catalogue_number: OptionalText = None
    composition_year: int | None = Field(default=None, ge=1000, le=2100)


class WorkUpdate(APIModel):
    composer_id: int | None = None
    title: RequiredText | None = None
    subtitle: OptionalText = None
    search_terms: OptionalText = None
    genre: OptionalText = None
    catalogue_number: OptionalText = None
    composition_year: int | None = Field(default=None, ge=1000, le=2100)


class WorkOut(APIModel):
    id: int
    composer_id: int
    composer_name: str
    composer_complete_name: str
    composer_epoch: str | None = None
    title: str
    subtitle: str | None = None
    search_terms: str | None = None
    genre: str | None = None
    catalogue_number: str | None = None
    composition_year: int | None = None
    is_manual: bool


# ============================================================================
# Entidades do Concerto (Locais, Grupos e Intérpretes)
# ============================================================================


class VenueCreate(APIModel):
    name: RequiredText
    city: OptionalText = None
    country: OptionalText = None


class VenueUpdate(APIModel):
    name: RequiredText | None = None
    city: OptionalText = None
    country: OptionalText = None


class VenueOut(APIModel):
    id: int
    name: str
    city: str | None = None
    country: str | None = None


class EnsembleCreate(APIModel):
    name: RequiredText
    ensemble_type: OptionalText = None
    city: OptionalText = None
    country: OptionalText = None


class EnsembleUpdate(APIModel):
    name: RequiredText | None = None
    ensemble_type: OptionalText = None
    city: OptionalText = None
    country: OptionalText = None


class EnsembleOut(APIModel):
    id: int
    name: str
    ensemble_type: str | None = None
    city: str | None = None
    country: str | None = None


class PerformerCreate(APIModel):
    name: RequiredText
    primary_role: OptionalText = None
    nationality: OptionalText = None


class PerformerUpdate(APIModel):
    name: RequiredText | None = None
    primary_role: OptionalText = None
    nationality: OptionalText = None


class PerformerOut(APIModel):
    id: int
    name: str
    primary_role: str | None = None
    nationality: str | None = None


# ============================================================================
# Concertos e Programa
# ============================================================================


class ProgramItemPerformerInput(APIModel):
    performer_id: int
    role: RequiredText


class ProgramItemPerformerOut(APIModel):
    performer_id: int
    performer_name: str
    primary_role: str | None = None
    role: str


class ProgramItemInput(APIModel):
    work_id: int
    order_index: int | None = Field(default=None, ge=1)
    is_encore: bool = False
    movements_played: OptionalText = None
    notes: OptionalText = None
    performers: list[ProgramItemPerformerInput] = Field(default_factory=list)


class ProgramItemOut(APIModel):
    id: int
    concert_id: int
    work_id: int
    work_title: str
    work_subtitle: str | None = None
    work_genre: str | None = None
    work_catalogue_number: str | None = None
    composer_id: int
    composer_name: str
    composer_complete_name: str
    composer_epoch: str | None = None
    order_index: int
    is_encore: bool
    movements_played: str | None = None
    is_full_work: bool
    notes: str | None = None
    performers: list[ProgramItemPerformerOut] = Field(default_factory=list)


class _ConcertBetFields(APIModel):
    bet_my_guess: int | None = Field(default=None, ge=0, le=10)
    bet_dad_guess: int | None = Field(default=None, ge=0, le=10)
    bet_result: int | None = Field(default=None, ge=0, le=10)

    @model_validator(mode="after")
    def _validate_distinct_guesses(self) -> _ConcertBetFields:
        if (
            self.bet_my_guess is not None
            and self.bet_dad_guess is not None
            and self.bet_my_guess == self.bet_dad_guess
        ):
            raise ValueError("Os palpites devem ser números diferentes entre si.")
        return self


class ConcertCreate(_ConcertBetFields):
    concert_date: date
    venue_id: int | None = None
    ensemble_id: int | None = None
    conductor_id: int | None = None
    concert_type: OptionalText = None
    series: OptionalText = None
    season: OptionalText = None
    seat: OptionalText = None
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: OptionalText = None
    dad_notes: OptionalText = None
    program_items: list[ProgramItemInput] = Field(default_factory=list)


class ConcertUpdate(_ConcertBetFields):
    concert_date: date | None = None
    venue_id: int | None = None
    ensemble_id: int | None = None
    conductor_id: int | None = None
    concert_type: OptionalText = None
    series: OptionalText = None
    season: OptionalText = None
    seat: OptionalText = None
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: OptionalText = None
    dad_notes: OptionalText = None
    program_items: list[ProgramItemInput] | None = None


class ConcertOut(APIModel):
    id: int
    concert_date: str
    venue: VenueOut | None = None
    ensemble: EnsembleOut | None = None
    conductor: PerformerOut | None = None
    concert_type: str | None = None
    series: str | None = None
    season: str | None = None
    seat: str | None = None
    program_image_path: str | None = None
    program_image_url: str | None = None
    rating: int | None = None
    notes: str | None = None
    dad_notes: str | None = None
    bet_my_guess: int | None = None
    bet_dad_guess: int | None = None
    bet_result: int | None = None
    bet_winner: BetWinner | None = None
    created_at: str | None = None
    program_items: list[ProgramItemOut] = Field(default_factory=list)


class BetStatusResponse(APIModel):
    has_history: bool
    priority_player: BetPriorityPlayer | None = None
    last_concert_id: int | None = None
    last_concert_date: str | None = None
    last_venue_name: str | None = None
    last_bet_my_guess: int | None = None
    last_bet_dad_guess: int | None = None
    last_bet_result: int | None = None
    last_bet_winner: BetWinner | None = None


class ConcertListResponse(APIModel):
    items: list[ConcertOut]
    total: int
    limit: int
    offset: int


# ============================================================================
# Analytics e Estatísticas Pessoais
# ============================================================================


AnalyticsScope = Literal[
    "all",
    "full_works",
    "program_only",
    "excerpts_only",
    "encores_only",
]


class AnalyticsSummary(APIModel):
    total_concerts: int
    total_program_items: int
    unique_works_count: int
    unique_composers_count: int
    unique_venues_count: int
    full_works_count: int
    partial_movements_count: int
    encores_count: int
    average_rating: float | None = None
    personal_premieres_count: int
    repeated_works_count: int


class TopComposerItem(APIModel):
    composer_id: int
    name: str
    complete_name: str
    epoch: str | None = None
    nationality: str | None = None
    performances_count: int
    unique_works_count: int
    concerts_count: int


class TopWorkItem(APIModel):
    work_id: int
    title: str
    subtitle: str | None = None
    catalogue_number: str | None = None
    genre: str | None = None
    composer_id: int
    composer_name: str
    performances_count: int
    last_heard_date: str


class TopConductorItem(APIModel):
    performer_id: int
    name: str
    nationality: str | None = None
    concerts_count: int


class TopSoloistItem(APIModel):
    performer_id: int
    name: str
    primary_role: str | None = None
    nationality: str | None = None
    appearances_count: int
    concerts_count: int


class TopVenueItem(APIModel):
    venue_id: int
    name: str
    city: str | None = None
    country: str | None = None
    concerts_count: int


class TopEnsembleItem(APIModel):
    ensemble_id: int
    name: str
    ensemble_type: str | None = None
    concerts_count: int


class EpochStatItem(APIModel):
    epoch: str
    performances_count: int
    unique_works_count: int
    unique_composers_count: int


class NationalityStatItem(APIModel):
    nationality: str
    performances_count: int
    unique_composers_count: int


class GenreStatItem(APIModel):
    genre: str
    performances_count: int
    unique_works_count: int


class YearStatItem(APIModel):
    year: str
    concerts_count: int
    program_items_count: int


class PremiereItem(APIModel):
    work_id: int
    title: str
    composer_name: str
    concert_id: int
    concert_date: str
    venue_name: str | None = None
    is_encore: bool
    movements_played: str | None = None


class PremieresVsRepeats(APIModel):
    personal_premieres_count: int
    repeated_performances_count: int
    unique_repeated_works_count: int
    recent_premieres: list[PremiereItem] = Field(default_factory=list)
    most_repeated_works: list[TopWorkItem] = Field(default_factory=list)


class BetHistoryItem(APIModel):
    concert_id: int
    concert_date: str
    venue_name: str | None = None
    bet_my_guess: int | None = None
    bet_dad_guess: int | None = None
    bet_result: int | None = None
    bet_winner: BetWinner | None = None


class BetStats(APIModel):
    total_games: int
    pending_games: int
    my_wins: int
    dad_wins: int
    no_winner_count: int
    my_win_rate: float | None = None
    dad_win_rate: float | None = None
    most_common_result: int | None = None
    most_common_result_count: int = 0
    next_priority: BetPriorityPlayer | None = None
    last_game_date: str | None = None
    last_game_winner: BetWinner | None = None
    recent_games: list[BetHistoryItem] = Field(default_factory=list)


class AnalyticsOverviewResponse(APIModel):
    scope: AnalyticsScope
    year: str | None = None
    season: str | None = None
    summary: AnalyticsSummary
    bet_stats: BetStats
    top_composers: list[TopComposerItem]
    top_works: list[TopWorkItem]
    top_conductors: list[TopConductorItem]
    top_soloists: list[TopSoloistItem]
    top_venues: list[TopVenueItem]
    top_ensembles: list[TopEnsembleItem]
    by_epoch: list[EpochStatItem]
    by_nationality: list[NationalityStatItem]
    by_genre: list[GenreStatItem]
    by_year: list[YearStatItem]
    premieres_vs_repeats: PremieresVsRepeats


class AnalyticsFiltersResponse(APIModel):
    years: list[str]
    seasons: list[str]
    concert_types: list[str]
    series: list[str]


class HeardWorkItem(APIModel):
    work_id: int
    title: str
    subtitle: str | None = None
    catalogue_number: str | None = None
    genre: str | None = None
    composer_id: int
    composer_name: str
    composer_epoch: str | None = None
    performances_count: int
    first_heard_date: str
    last_heard_date: str
    is_repeated: bool


class HeardWorksResponse(APIModel):
    items: list[HeardWorkItem]
    total: int
    limit: int
    offset: int
