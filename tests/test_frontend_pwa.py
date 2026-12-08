"""Testes da Etapa 3: entrega do shell PWA, manifesto, Service Worker e arquivos estáticos."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import create_app


def test_pwa_shell_manifest_service_worker_and_assets(client: TestClient) -> None:
    # Página principal
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "text/html" in root_resp.headers["content-type"]
    assert "Livro dos FIEIS" in root_resp.text
    assert '/manifest.json' in root_resp.text
    assert '/static/css/styles.css' in root_resp.text
    assert '/static/js/app.js' in root_resp.text

    # Manifesto PWA e ícones listados
    manifest_resp = client.get("/manifest.json")
    assert manifest_resp.status_code == 200
    manifest = manifest_resp.json()
    assert manifest["name"] == "Livro dos FIEIS"
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert len(manifest["icons"]) >= 2

    for icon in manifest["icons"]:
        icon_resp = client.get(icon["src"])
        assert icon_resp.status_code == 200, f"Ícone ausente: {icon['src']}"

    # Service Worker na raiz
    sw_resp = client.get("/sw.js")
    assert sw_resp.status_code == 200
    assert "javascript" in sw_resp.headers["content-type"]
    assert sw_resp.headers.get("service-worker-allowed") == "/"
    assert "/api/" in sw_resp.text

    # Todos os módulos estáticos do frontend
    static_paths = [
        "/favicon.ico",
        "/static/icons/favicon.svg",
        "/static/icons/favicon-32.png",
        "/static/icons/nav/diary.svg",
        "/static/icons/nav/new.svg",
        "/static/icons/nav/stats.png",
        "/static/icons/nav/catalog.svg",
        "/static/icons/nav/fieis.svg",
        "/static/css/styles.css",
        "/static/fonts/HoldMoney-Regular.ttf",
        "/static/fonts/FloralCapitals.ttf",
        "/static/img/eufonio.png",
        "/static/js/api.js",
        "/static/js/utils.js",
        "/static/js/app.js",
        "/static/js/diary.js",
        "/static/js/concert_form.js",
        "/static/js/analytics.js",
        "/static/js/catalog.js",
        "/static/js/fieis.js",
    ]
    for path in static_paths:
        resp = client.get(path)
        assert resp.status_code == 200, f"Asset estático falhou: {path}"


def test_pwa_shell_stays_accessible_when_auth_is_enabled(
    temp_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Com APP_PASSWORD ativo, o navegador precisa carregar o shell para exibir o login."""
    monkeypatch.setenv("APP_PASSWORD", "segredo-pwa")
    monkeypatch.setenv("SESSION_SECRET", "chave-pwa")

    with TestClient(create_app()) as auth_client:
        assert auth_client.get("/").status_code == 200
        assert auth_client.get("/manifest.json").status_code == 200
        assert auth_client.get("/sw.js").status_code == 200
        assert auth_client.get("/static/js/app.js").status_code == 200
        assert auth_client.get("/api/concerts").status_code == 401
