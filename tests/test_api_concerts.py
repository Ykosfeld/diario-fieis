"""Testes da Etapa 2: CRUD transacional de concertos, filtros e upload de imagem."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image


def _make_png_bytes(size: tuple[int, int] = (120, 80), color: tuple[int, int, int] = (40, 80, 120)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_concert_crud_filters_and_validation(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    venue = client.post("/api/venues", json={"name": "Sala Minas Gerais", "city": "Belo Horizonte"}).json()
    ensemble = client.post(
        "/api/ensembles", json={"name": "Orquestra Filarmônica de Minas Gerais"}
    ).json()
    conductor = client.post(
        "/api/performers", json={"name": "Fabio Mechetti", "primary_role": "Conductor"}
    ).json()
    soprano = client.post(
        "/api/performers", json={"name": "Carla Cottini", "primary_role": "Soprano"}
    ).json()

    # FK inválida retorna 400
    bad_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-05-14",
            "venue_id": venue["id"],
            "program_items": [{"work_id": 999999}],
        },
    )
    assert bad_resp.status_code == 400

    # Criação completa com obra completa, movimento isolado e bis
    create_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-05-14",
            "venue_id": venue["id"],
            "ensemble_id": ensemble["id"],
            "conductor_id": conductor["id"],
            "concert_type": "Season",
            "series": "Série Allegro",
            "seat": "Plateia Central - F12",
            "rating": 5,
            "notes": "Som cristalino na sala.",
            "dad_notes": "Meu pai adorou as Bachianas!",
            "program_items": [
                {
                    "work_id": seeded_catalog["bachianas_5_id"],
                    "is_encore": False,
                    "movements_played": "I. Ária (Cantilena)",
                    "performers": [
                        {"performer_id": soprano["id"], "role": "Soprano"},
                        {"performer_id": soprano["id"], "role": "Soprano"},
                    ],
                },
                {
                    "work_id": seeded_catalog["beeth_3_id"],
                    "is_encore": False,
                },
                {
                    "work_id": seeded_catalog["notturno_id"],
                    "is_encore": True,
                    "notes": "Bis surpresa muito aplaudido",
                },
            ],
        },
    )
    assert create_resp.status_code == 201
    concert = create_resp.json()
    assert concert["season"] == "2026"
    assert concert["venue"]["name"] == "Sala Minas Gerais"
    assert concert["conductor"]["name"] == "Fabio Mechetti"
    assert len(concert["program_items"]) == 3

    item1, item2, item3 = concert["program_items"]
    assert item1["order_index"] == 1
    assert item1["is_full_work"] is False
    assert len(item1["performers"]) == 1  # duplicata no mesmo item deduplicada

    assert item2["order_index"] == 2
    assert item2["is_full_work"] is True

    assert item3["order_index"] == 3
    assert item3["is_encore"] is True
    assert item3["is_full_work"] is False

    # Segundo concerto em 2025 para testar ordenação e filtros
    c2_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2025-11-02",
            "venue_id": venue["id"],
            "rating": 4,
            "notes": "Recital íntimo",
            "program_items": [{"work_id": seeded_catalog["beeth_5_id"]}],
        },
    )
    assert c2_resp.status_code == 201
    c2_id = c2_resp.json()["id"]

    # Listagem ordenada DESC
    list_all = client.get("/api/concerts").json()
    assert list_all["total"] == 2
    assert [c["id"] for c in list_all["items"]] == [concert["id"], c2_id]

    # Filtros diversos (year, composer_id, q sem acento)
    by_year = client.get("/api/concerts", params={"year": "2026"}).json()
    assert [c["id"] for c in by_year["items"]] == [concert["id"]]

    by_composer = client.get(
        "/api/concerts", params={"composer_id": seeded_catalog["villa_id"]}
    ).json()
    assert [c["id"] for c in by_composer["items"]] == [concert["id"]]

    by_q = client.get("/api/concerts", params={"q": "allegro eroica"}).json()
    assert [c["id"] for c in by_q["items"]] == [concert["id"]]

    # PUT com limpeza explícita (dad_notes = null) e substituição do programa
    upd_resp = client.put(
        f"/api/concerts/{concert['id']}",
        json={
            "rating": 4,
            "dad_notes": None,
            "program_items": [{"work_id": seeded_catalog["dvorak_9_id"]}],
        },
    )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["rating"] == 4
    assert updated["dad_notes"] is None
    assert updated["notes"] == "Som cristalino na sala."  # campo omitido foi preservado
    assert len(updated["program_items"]) == 1
    assert updated["program_items"][0]["work_id"] == seeded_catalog["dvorak_9_id"]


def test_program_image_upload_replacement_security_and_cleanup(
    client: TestClient, temp_env: dict[str, Path], seeded_catalog: dict[str, int]
) -> None:
    concert = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-08-20",
            "program_items": [{"work_id": seeded_catalog["beeth_5_id"]}],
        },
    ).json()
    concert_id = concert["id"]

    # Arquivo inválido é rejeitado com 400
    bad_upload = client.post(
        f"/api/concerts/{concert_id}/program-image",
        files={"file": ("nota.txt", b"nao sou uma imagem", "text/plain")},
    )
    assert bad_upload.status_code == 400

    # Upload válido (imagem grande é redimensionada para <= 2000px e convertida em JPEG)
    large_png = _make_png_bytes(size=(2400, 1200))
    up1 = client.post(
        f"/api/concerts/{concert_id}/program-image",
        files={"file": ("programa.png", large_png, "image/png")},
    )
    assert up1.status_code == 200
    data1 = up1.json()
    first_filename = data1["program_image_path"]
    assert first_filename and first_filename.endswith(".jpg")
    assert data1["program_image_url"] == f"/api/uploads/{first_filename}"

    saved_file = temp_env["uploads_dir"] / first_filename
    assert saved_file.is_file()
    with Image.open(saved_file) as stored_img:
        assert stored_img.format == "JPEG"
        assert max(stored_img.size) <= 2000

    # Download via API funciona
    get_img = client.get(data1["program_image_url"])
    assert get_img.status_code == 200
    assert get_img.headers["content-type"].startswith("image/jpeg")

    # Substituir imagem remove a anterior do disco
    up2 = client.post(
        f"/api/concerts/{concert_id}/program-image",
        files={"file": ("programa2.png", _make_png_bytes(), "image/png")},
    )
    assert up2.status_code == 200
    second_filename = up2.json()["program_image_path"]
    assert second_filename != first_filename
    assert not (temp_env["uploads_dir"] / first_filename).exists()
    assert (temp_env["uploads_dir"] / second_filename).is_file()

    # Path traversal no endpoint de uploads retorna 404
    assert client.get("/api/uploads/..%2Ftest_diario.db").status_code == 404

    # Deletar o concerto apaga também o arquivo de imagem órfão
    assert client.delete(f"/api/concerts/{concert_id}").status_code == 204
    assert not (temp_env["uploads_dir"] / second_filename).exists()


def test_concert_bet_game_validation_and_priority(
    client: TestClient, seeded_catalog: dict[str, int]
) -> None:
    """Valida regras do jogo de aposta (0..10, palpites distintos, acerto exato e prioridade)."""
    # Histórico inicial vazio
    empty_status = client.get("/api/concerts/bet-status")
    assert empty_status.status_code == 200
    assert empty_status.json() == {
        "has_history": False,
        "priority_player": None,
        "last_concert_id": None,
        "last_concert_date": None,
        "last_venue_name": None,
        "last_bet_my_guess": None,
        "last_bet_dad_guess": None,
        "last_bet_result": None,
        "last_bet_winner": None,
    }

    # Validação de limites (0..10) e palpites iguais no POST
    for bad_payload in (
        {"concert_date": "2026-05-01", "bet_my_guess": -1},
        {"concert_date": "2026-05-01", "bet_dad_guess": 11},
        {"concert_date": "2026-05-01", "bet_result": 11},
        {"concert_date": "2026-05-01", "bet_my_guess": 5, "bet_dad_guess": 5},
    ):
        assert client.post("/api/concerts", json=bad_payload).status_code == 422

    venue = client.post("/api/venues", json={"name": "Sala Minas Gerais"}).json()

    # Rodada 1: eu acerto exatamente com 0 (extremo inferior) -> prioridade passa para o pai
    c1_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-05-10",
            "venue_id": venue["id"],
            "bet_my_guess": 0,
            "bet_dad_guess": 10,
            "bet_result": 0,
            "program_items": [{"work_id": seeded_catalog["beeth_5_id"]}],
        },
    )
    assert c1_resp.status_code == 201
    c1 = c1_resp.json()
    assert c1["bet_my_guess"] == 0
    assert c1["bet_dad_guess"] == 10
    assert c1["bet_result"] == 0
    assert c1["bet_winner"] == "me"

    st1 = client.get("/api/concerts/bet-status").json()
    assert st1["has_history"] is True
    assert st1["priority_player"] == "dad"
    assert st1["last_concert_id"] == c1["id"]
    assert st1["last_venue_name"] == "Sala Minas Gerais"
    assert st1["last_bet_winner"] == "me"

    # Rodada 2: pai acerta exatamente -> prioridade passa para mim
    c2_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-06-12",
            "bet_my_guess": 3,
            "bet_dad_guess": 7,
            "bet_result": 7,
        },
    )
    assert c2_resp.status_code == 201
    c2 = c2_resp.json()
    assert c2["bet_winner"] == "dad"

    st2 = client.get("/api/concerts/bet-status").json()
    assert st2["priority_player"] == "me"
    assert st2["last_bet_winner"] == "dad"

    # Rodada 3: ninguém acerta (mesmo chegando perto: 5 vs 4 com resultado 6) -> prioridade None
    c3_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-07-01",
            "bet_my_guess": 5,
            "bet_dad_guess": 4,
            "bet_result": 6,
        },
    )
    assert c3_resp.status_code == 201
    c3 = c3_resp.json()
    assert c3["bet_winner"] == "none"

    st3 = client.get("/api/concerts/bet-status").json()
    assert st3["has_history"] is True
    assert st3["priority_player"] is None
    assert st3["last_concert_id"] == c3["id"]
    assert st3["last_bet_winner"] == "none"

    # Rodada 4: aposta em aberto (sem bet_result) -> bet_winner is None e não sobrescreve bet-status
    c4_resp = client.post(
        "/api/concerts",
        json={
            "concert_date": "2026-08-01",
            "bet_my_guess": 2,
            "bet_dad_guess": 8,
        },
    )
    assert c4_resp.status_code == 201
    c4 = c4_resp.json()
    assert c4["bet_winner"] is None

    st4 = client.get("/api/concerts/bet-status").json()
    assert st4["last_concert_id"] == c3["id"]

    # PUT parcial que iguala ao palpite existente do outro jogador retorna 422
    conflict_put = client.put(f"/api/concerts/{c4['id']}", json={"bet_my_guess": 8})
    assert conflict_put.status_code == 422

    # Troca simultânea dos dois palpites no mesmo PUT + definição de resultado funciona
    swap_put = client.put(
        f"/api/concerts/{c4['id']}",
        json={"bet_my_guess": 8, "bet_dad_guess": 2, "bet_result": 2},
    )
    assert swap_put.status_code == 200
    assert swap_put.json()["bet_winner"] == "dad"

    # Limpeza explícita com null
    clear_put = client.put(
        f"/api/concerts/{c4['id']}",
        json={"bet_my_guess": None, "bet_dad_guess": None, "bet_result": None},
    )
    assert clear_put.status_code == 200
    cleared = clear_put.json()
    assert cleared["bet_my_guess"] is None
    assert cleared["bet_dad_guess"] is None
    assert cleared["bet_result"] is None
    assert cleared["bet_winner"] is None
