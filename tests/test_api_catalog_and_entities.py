"""Testes da Etapa 2: health, busca FTS5 e CRUD de catálogo e entidades."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient, seeded_catalog: dict[str, int]) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["composers_count"] == 3
    assert data["works_count"] == 5
    assert data["concerts_count"] == 0
    assert data["auth_enabled"] is False


def test_fts5_work_search_diacritics_numbers_and_reserved_words(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    # Busca sem acento deve encontrar Dvořák e Ária
    resp = client.get("/api/works/search", params={"q": "dvorak 9"})
    assert resp.status_code == 200
    works = resp.json()
    assert len(works) >= 1
    assert works[0]["id"] == seeded_catalog["dvorak_9_id"]

    resp_aria = client.get("/api/works/search", params={"q": "Villa-Lobos aria"})
    assert resp_aria.status_code == 200
    assert [w["id"] for w in resp_aria.json()] == [seeded_catalog["bachianas_5_id"]]

    # Número exato "5" não deve casar com "op. 55"
    resp_num = client.get("/api/works/search", params={"q": "Beethoven 5"})
    assert resp_num.status_code == 200
    ids = [w["id"] for w in resp_num.json()]
    assert ids == [seeded_catalog["beeth_5_id"]]

    # Palavra reservada FTS5 ("NOT") não deve causar erro de sintaxe
    resp_not = client.get("/api/works/search", params={"q": "NOT"})
    assert resp_not.status_code == 200
    assert [w["id"] for w in resp_not.json()] == [seeded_catalog["notturno_id"]]

    # Somente pontuação retorna lista vazia sem erro
    resp_punct = client.get("/api/works/search", params={"q": "---"})
    assert resp_punct.status_code == 200
    assert resp_punct.json() == []

    # Filtros por composer_id e genre
    resp_filtered = client.get(
        "/api/works/search",
        params={
            "q": "Symphony",
            "composer_id": seeded_catalog["beethoven_id"],
            "genre": "Orchestral",
        },
    )
    assert resp_filtered.status_code == 200
    assert len(resp_filtered.json()) == 2


def test_manual_composer_and_work_crud_syncs_fts(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    # Criar compositor manual (complete_name omitido assume name)
    c_resp = client.post(
        "/api/composers",
        json={"name": "Guarnieri", "epoch": "20th Century", "nationality": "Brazil"},
    )
    assert c_resp.status_code == 201
    composer = c_resp.json()
    assert composer["is_manual"] is True
    assert composer["complete_name"] == "Guarnieri"

    # Criar obra manual
    w_resp = client.post(
        "/api/works",
        json={
            "composer_id": composer["id"],
            "title": "Abertura Concertante",
            "genre": "Orchestral",
            "composition_year": 1942,
        },
    )
    assert w_resp.status_code == 201
    work = w_resp.json()
    assert work["is_manual"] is True
    assert work["composition_year"] == 1942

    # Busca FTS5 já encontra a obra recém-criada
    assert len(client.get("/api/works/search", params={"q": "concertante"}).json()) == 1

    # Atualizar compositor dispara composers_au e atualiza FTS5
    upd_c = client.put(
        f"/api/composers/{composer['id']}",
        json={"complete_name": "Mozart Camargo Guarnieri"},
    )
    assert upd_c.status_code == 200
    assert upd_c.json()["complete_name"] == "Mozart Camargo Guarnieri"
    assert len(client.get("/api/works/search", params={"q": "camargo concertante"}).json()) == 1

    # Busca em /api/composers é insensível a acentos
    comp_search = client.get("/api/composers", params={"q": "dvorak"})
    assert comp_search.status_code == 200
    assert any(c["id"] == seeded_catalog["dvorak_id"] for c in comp_search.json())

    # Vincular a obra a um concerto impede deletar obra ou compositor (409 Conflict)
    venue = client.post("/api/venues", json={"name": "Sala Minas Gerais"}).json()
    concert = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-06-10",
            "venue_id": venue["id"],
            "program_items": [{"work_id": work["id"]}],
        },
    )
    assert concert.status_code == 201

    assert client.delete(f"/api/works/{work['id']}").status_code == 409
    assert client.delete(f"/api/composers/{composer['id']}").status_code == 409

    # Após remover o concerto, a obra pode ser removida
    concert_id = concert.json()["id"]
    assert client.delete(f"/api/concerts/{concert_id}").status_code == 204
    assert client.delete(f"/api/works/{work['id']}").status_code == 204
    assert client.delete(f"/api/composers/{composer['id']}").status_code == 204


def test_entities_crud_accent_search_and_conflicts(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    # Venues
    v_resp = client.post(
        "/api/venues",
        json={"name": "Teatro São Pedro", "city": "São Paulo", "country": "Brazil"},
    )
    assert v_resp.status_code == 201
    venue = v_resp.json()

    # Nome duplicado retorna 409
    assert client.post("/api/venues", json={"name": "Teatro São Pedro"}).status_code == 409

    # Busca sem acento funciona
    v_search = client.get("/api/venues", params={"q": "sao pedro"})
    assert [v["id"] for v in v_search.json()] == [venue["id"]]

    # Ensembles
    e_resp = client.post(
        "/api/ensembles",
        json={
            "name": "Orquestra Filarmônica de Minas Gerais",
            "ensemble_type": "Orchestra",
            "city": "Belo Horizonte",
            "country": "Brazil",
        },
    )
    assert e_resp.status_code == 201
    ensemble = e_resp.json()
    assert len(client.get("/api/ensembles", params={"q": "filarmonica"}).json()) == 1

    # Performers
    p1 = client.post(
        "/api/performers",
        json={"name": "Fabio Mechetti", "primary_role": "Conductor", "nationality": "Brazil"},
    ).json()
    p2 = client.post(
        "/api/performers",
        json={"name": "Sônia Goulart", "primary_role": "Piano", "nationality": "Brazil"},
    ).json()

    # Filtro por papel e busca sem acento
    assert [p["id"] for p in client.get("/api/performers", params={"role": "conductor"}).json()] == [
        p1["id"]
    ]
    assert [p["id"] for p in client.get("/api/performers", params={"q": "sonia"}).json()] == [
        p2["id"]
    ]

    # Vincular em um concerto impede deleção das entidades (409)
    concert = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-07-01",
            "venue_id": venue["id"],
            "ensemble_id": ensemble["id"],
            "conductor_id": p1["id"],
            "program_items": [
                {
                    "work_id": seeded_catalog["beeth_5_id"],
                    "performers": [{"performer_id": p2["id"], "role": "Soloist - Piano"}],
                }
            ],
        },
    ).json()

    assert client.delete(f"/api/venues/{venue['id']}").status_code == 409
    assert client.delete(f"/api/ensembles/{ensemble['id']}").status_code == 409
    assert client.delete(f"/api/performers/{p1['id']}").status_code == 409
    assert client.delete(f"/api/performers/{p2['id']}").status_code == 409

    # Limpa o concerto e deleta entidades
    assert client.delete(f"/api/concerts/{concert['id']}").status_code == 204
    assert client.delete(f"/api/venues/{venue['id']}").status_code == 204
    assert client.delete(f"/api/ensembles/{ensemble['id']}").status_code == 204
    assert client.delete(f"/api/performers/{p1['id']}").status_code == 204
    assert client.delete(f"/api/performers/{p2['id']}").status_code == 204
