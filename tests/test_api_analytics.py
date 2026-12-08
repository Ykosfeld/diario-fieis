"""Testes da Etapa 2: analytics, filtros de escopo e estreias vs. repetições."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_analytics_empty_database(client: TestClient) -> None:
    """Garante resposta válida com diário vazio (sem divisão por zero ou campos nulos indevidos)."""
    resp = client.get("/api/analytics/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"]["total_concerts"] == 0
    assert data["summary"]["total_program_items"] == 0
    assert data["summary"]["average_rating"] is None
    assert data["top_composers"] == []
    assert data["premieres_vs_repeats"]["recent_premieres"] == []
    assert data["bet_stats"] == {
        "total_games": 0,
        "pending_games": 0,
        "my_wins": 0,
        "dad_wins": 0,
        "no_winner_count": 0,
        "my_win_rate": None,
        "dad_win_rate": None,
        "most_common_result": None,
        "most_common_result_count": 0,
        "next_priority": None,
        "last_game_date": None,
        "last_game_winner": None,
        "recent_games": [],
    }

    filters = client.get("/api/analytics/filters")
    assert filters.status_code == 200
    assert filters.json() == {
        "years": [],
        "seasons": [],
        "concert_types": [],
        "series": [],
    }


def test_analytics_scopes_premieres_and_rankings(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    sala = client.post("/api/venues", json={"name": "Sala Minas Gerais", "city": "BH"}).json()
    palacio = client.post("/api/venues", json={"name": "Palácio das Artes", "city": "BH"}).json()
    orq = client.post("/api/ensembles", json={"name": "Filarmônica MG", "ensemble_type": "Orchestra"}).json()

    mechetti = client.post(
        "/api/performers", json={"name": "Fabio Mechetti", "primary_role": "Conductor"}
    ).json()
    guest = client.post(
        "/api/performers", json={"name": "José Soares", "primary_role": "Conductor"}
    ).json()
    pianista = client.post(
        "/api/performers", json={"name": "Arnaldo Cohen", "primary_role": "Piano"}
    ).json()

    # Concerto 1 (2025): Beethoven 5 (íntegra) + Bachianas 5 (movimento isolado)
    r1 = client.post(
        "/api/concerts",
        json={
            "concert_date": "2025-04-10",
            "venue_id": sala["id"],
            "ensemble_id": orq["id"],
            "conductor_id": mechetti["id"],
            "concert_type": "Season",
            "series": "Série Allegro",
            "rating": 5,
            "program_items": [
                {"work_id": seeded_catalog["beeth_5_id"], "is_encore": False},
                {
                    "work_id": seeded_catalog["bachianas_5_id"],
                    "is_encore": False,
                    "movements_played": "I. Ária",
                },
            ],
        },
    )
    assert r1.status_code == 201

    # Concerto 2 (2026): Beethoven 5 (repetida íntegra) + Dvořák 9 (estreia íntegra) + Notturno (bis)
    r2 = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-05-20",
            "venue_id": sala["id"],
            "ensemble_id": orq["id"],
            "conductor_id": mechetti["id"],
            "concert_type": "Season",
            "series": "Série Vivace",
            "rating": 4,
            "program_items": [
                {
                    "work_id": seeded_catalog["beeth_5_id"],
                    "is_encore": False,
                    "performers": [{"performer_id": pianista["id"], "role": "Soloist - Piano"}],
                },
                {
                    "work_id": seeded_catalog["dvorak_9_id"],
                    "is_encore": False,
                    "performers": [{"performer_id": guest["id"], "role": "Guest Conductor"}],
                },
                {
                    "work_id": seeded_catalog["notturno_id"],
                    "is_encore": True,
                    "performers": [{"performer_id": pianista["id"], "role": "Soloist - Piano"}],
                },
            ],
        },
    )
    assert r2.status_code == 201

    # Concerto 3 (2026, outro local): Eroica (íntegra)
    r3 = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-09-12",
            "venue_id": palacio["id"],
            "rating": 5,
            "program_items": [{"work_id": seeded_catalog["beeth_3_id"], "is_encore": False}],
        },
    )
    assert r3.status_code == 201

    # Escopo ALL
    ov_all = client.get("/api/analytics/overview", params={"scope": "all"}).json()
    summary = ov_all["summary"]
    assert summary["total_concerts"] == 3
    assert summary["total_program_items"] == 6
    assert summary["unique_works_count"] == 5
    assert summary["unique_composers_count"] == 3
    assert summary["full_works_count"] == 4
    assert summary["partial_movements_count"] == 1
    assert summary["encores_count"] == 1
    assert summary["average_rating"] == 4.67
    assert summary["personal_premieres_count"] == 5
    assert summary["repeated_works_count"] == 1

    # Top compositores: Beethoven teve 3 execuções (Beeth 5 x2 + Beeth 3 x1)
    assert ov_all["top_composers"][0]["composer_id"] == seeded_catalog["beethoven_id"]
    assert ov_all["top_composers"][0]["performances_count"] == 3

    # Regentes: Mechetti (2) e José Soares (1, via Guest Conductor)
    conductors = {c["performer_id"]: c["concerts_count"] for c in ov_all["top_conductors"]}
    assert conductors[mechetti["id"]] == 2
    assert conductors[guest["id"]] == 1

    # Solistas: Arnaldo Cohen aparece 2 vezes (em 1 concerto), sem regentes misturados
    assert len(ov_all["top_soloists"]) == 1
    assert ov_all["top_soloists"][0]["performer_id"] == pianista["id"]
    assert ov_all["top_soloists"][0]["appearances_count"] == 2
    assert ov_all["top_soloists"][0]["concerts_count"] == 1

    # Escopo FULL_WORKS: exclui Bachianas (movimento isolado) e Notturno (bis)
    ov_full = client.get("/api/analytics/overview", params={"scope": "full_works"}).json()
    assert ov_full["summary"]["total_program_items"] == 4
    assert ov_full["summary"]["partial_movements_count"] == 0
    assert ov_full["summary"]["encores_count"] == 0

    # Escopo ENCORES_ONLY: apenas Notturno no concerto 2
    ov_enc = client.get("/api/analytics/overview", params={"scope": "encores_only"}).json()
    assert ov_enc["summary"]["total_concerts"] == 1
    assert ov_enc["summary"]["total_program_items"] == 1
    assert ov_enc["top_works"][0]["work_id"] == seeded_catalog["notturno_id"]

    # Estreias vs repetições ao filtrar por ano=2026 (Beethoven 5 já foi ouvida em 2025 -> é repetição em 2026)
    ov_2026 = client.get(
        "/api/analytics/overview", params={"year": "2026", "scope": "full_works"}
    ).json()
    assert ov_2026["summary"]["personal_premieres_count"] == 2  # Dvorak 9 e Eroica
    assert ov_2026["summary"]["repeated_works_count"] == 1  # Beethoven 5
    repeated_ids = [w["work_id"] for w in ov_2026["premieres_vs_repeats"]["most_repeated_works"]]
    assert repeated_ids == [seeded_catalog["beeth_5_id"]]

    # /api/analytics/works com only_repeated=true
    repeated_list = client.get(
        "/api/analytics/works", params={"only_repeated": True}
    ).json()
    assert repeated_list["total"] == 1
    assert repeated_list["items"][0]["work_id"] == seeded_catalog["beeth_5_id"]
    assert repeated_list["items"][0]["first_heard_date"] == "2025-04-10"
    assert repeated_list["items"][0]["last_heard_date"] == "2026-05-20"

    # /api/analytics/filters
    filters = client.get("/api/analytics/filters").json()
    assert filters["years"] == ["2026", "2025"]
    assert filters["concert_types"] == ["Season"]
    assert filters["series"] == ["Série Allegro", "Série Vivace"]


def test_analytics_bet_stats_and_year_filter(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    """Valida placar, taxa de acerto, número mais frequente, próxima prioridade e filtro por ano."""
    sala = client.post("/api/venues", json={"name": "Sala Minas Gerais"}).json()

    # 2025: vitória minha com 0
    assert (
        client.post(
            "/api/concerts",
            json={
                "concert_date": "2025-10-05",
                "venue_id": sala["id"],
                "bet_my_guess": 0,
                "bet_dad_guess": 5,
                "bet_result": 0,
                "program_items": [{"work_id": seeded_catalog["beeth_5_id"]}],
            },
        ).status_code
        == 201
    )

    # 2026-03: ninguém acertou (resultado 4)
    assert (
        client.post(
            "/api/concerts",
            json={
                "concert_date": "2026-03-10",
                "venue_id": sala["id"],
                "bet_my_guess": 3,
                "bet_dad_guess": 5,
                "bet_result": 4,
                "program_items": [{"work_id": seeded_catalog["beeth_3_id"]}],
            },
        ).status_code
        == 201
    )

    # 2026-05: vitória do pai (resultado 4)
    assert (
        client.post(
            "/api/concerts",
            json={
                "concert_date": "2026-05-20",
                "venue_id": sala["id"],
                "bet_my_guess": 1,
                "bet_dad_guess": 4,
                "bet_result": 4,
                "program_items": [{"work_id": seeded_catalog["dvorak_9_id"]}],
            },
        ).status_code
        == 201
    )

    # 2026-06: aposta em aberto (sem bet_result)
    assert (
        client.post(
            "/api/concerts",
            json={
                "concert_date": "2026-06-15",
                "venue_id": sala["id"],
                "bet_my_guess": 2,
                "bet_dad_guess": 9,
                "program_items": [{"work_id": seeded_catalog["notturno_id"]}],
            },
        ).status_code
        == 201
    )

    ov_all = client.get("/api/analytics/overview").json()
    bs_all = ov_all["bet_stats"]
    assert bs_all["total_games"] == 3
    assert bs_all["pending_games"] == 1
    assert bs_all["my_wins"] == 1
    assert bs_all["dad_wins"] == 1
    assert bs_all["no_winner_count"] == 1
    assert bs_all["my_win_rate"] == 33.3
    assert bs_all["dad_win_rate"] == 33.3
    assert bs_all["most_common_result"] == 4
    assert bs_all["most_common_result_count"] == 2
    assert bs_all["last_game_date"] == "2026-05-20"
    assert bs_all["last_game_winner"] == "dad"
    assert bs_all["next_priority"] == "me"
    assert len(bs_all["recent_games"]) == 4
    assert bs_all["recent_games"][0]["concert_date"] == "2026-06-15"
    assert bs_all["recent_games"][0]["bet_winner"] is None
    assert bs_all["recent_games"][-1]["bet_my_guess"] == 0
    assert bs_all["recent_games"][-1]["bet_winner"] == "me"

    # Filtro por ano 2025
    ov_2025 = client.get("/api/analytics/overview", params={"year": "2025"}).json()
    bs_2025 = ov_2025["bet_stats"]
    assert bs_2025["total_games"] == 1
    assert bs_2025["pending_games"] == 0
    assert bs_2025["my_wins"] == 1
    assert bs_2025["dad_wins"] == 0
    assert bs_2025["no_winner_count"] == 0
    assert bs_2025["my_win_rate"] == 100.0
    assert bs_2025["dad_win_rate"] == 0.0
    assert bs_2025["most_common_result"] == 0
    assert bs_2025["most_common_result_count"] == 1
    assert bs_2025["next_priority"] == "dad"
