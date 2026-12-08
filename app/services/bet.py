"""Regras e consultas auxiliares para o jogo de aposta do concerto (0 a 10)."""

from __future__ import annotations

import sqlite3
from typing import Literal

BetWinner = Literal["me", "dad", "none"]
BetPriorityPlayer = Literal["me", "dad"]


def compute_bet_winner(
    my_guess: int | None,
    dad_guess: int | None,
    result: int | None,
) -> BetWinner | None:
    """Calcula o vencedor da aposta (acerto exato) ou None se a rodada estiver em aberto."""
    if result is None or (my_guess is None and dad_guess is None):
        return None
    if my_guess is not None and my_guess == result:
        return "me"
    if dad_guess is not None and dad_guess == result:
        return "dad"
    return "none"


def compute_next_priority(last_winner: BetWinner | None) -> BetPriorityPlayer | None:
    """Determina quem escolhe primeiro na próxima rodada a partir do último vencedor."""
    if last_winner == "me":
        return "dad"
    if last_winner == "dad":
        return "me"
    return None


def fetch_latest_completed_bet(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Busca o concerto mais recente com aposta concluída (resultado e ao menos um palpite)."""
    return conn.execute(
        """
        SELECT
            c.id,
            c.concert_date,
            c.bet_my_guess,
            c.bet_dad_guess,
            c.bet_result,
            v.name AS venue_name
        FROM concerts c
        LEFT JOIN venues v ON v.id = c.venue_id
        WHERE c.bet_result IS NOT NULL
          AND (c.bet_my_guess IS NOT NULL OR c.bet_dad_guess IS NOT NULL)
        ORDER BY c.concert_date DESC, c.id DESC
        LIMIT 1
        """
    ).fetchone()
