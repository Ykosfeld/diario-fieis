"""Testes da Etapa 2: autenticação opcional por senha (`APP_PASSWORD`)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.main import create_app


def test_auth_disabled_allows_all_requests(client: TestClient) -> None:
    status_resp = client.get("/api/auth/status")
    assert status_resp.status_code == 200
    assert status_resp.json() == {"auth_enabled": False, "authenticated": True}
    assert client.get("/api/concerts").status_code == 200


def test_auth_enabled_protects_endpoints_with_cookie_and_bearer(
    temp_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_PASSWORD", "senha-super-secreta")
    monkeypatch.setenv("SESSION_SECRET", "chave-hmac-teste")

    with TestClient(create_app()) as auth_client:
        # Health e auth/status seguem públicos
        health = auth_client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["auth_enabled"] is True

        st = auth_client.get("/api/auth/status")
        assert st.status_code == 200
        assert st.json() == {"auth_enabled": True, "authenticated": False}

        # Endpoints protegidos exigem login
        assert auth_client.get("/api/concerts").status_code == 401
        assert auth_client.get("/api/analytics/overview").status_code == 401
        assert auth_client.get("/api/uploads/qualquer.jpg").status_code == 401

        # Senha errada retorna 401
        bad_login = auth_client.post("/api/auth/login", json={"password": "errada"})
        assert bad_login.status_code == 401

        # Bearer token direto funciona
        bearer_resp = auth_client.get(
            "/api/concerts",
            headers={"Authorization": "Bearer senha-super-secreta"},
        )
        assert bearer_resp.status_code == 200

        # Login válido grava cookie HttpOnly e libera acesso inclusive a uploads
        ok_login = auth_client.post(
            "/api/auth/login", json={"password": "senha-super-secreta"}
        )
        assert ok_login.status_code == 200
        assert ok_login.json() == {"auth_enabled": True, "authenticated": True}
        assert auth_client.get("/api/concerts").status_code == 200

        concert = auth_client.post(
            "/api/concerts", json={"concert_date": "2026-10-01"}
        ).json()
        buf = BytesIO()
        Image.new("RGB", (60, 60), (200, 100, 50)).save(buf, format="PNG")
        up = auth_client.post(
            f"/api/concerts/{concert['id']}/program-image",
            files={"file": ("prog.png", buf.getvalue(), "image/png")},
        )
        assert up.status_code == 200
        img_url = up.json()["program_image_url"]
        assert auth_client.get(img_url).status_code == 200

        # Logout revoga acesso via cookie
        out = auth_client.post("/api/auth/logout")
        assert out.status_code == 200
        assert out.json() == {"auth_enabled": True, "authenticated": False}
        assert auth_client.get("/api/concerts").status_code == 401
        assert auth_client.get(img_url).status_code == 401
