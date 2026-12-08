"""Aplicação principal FastAPI do Diário e Catálogo de Concertos."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import sqlite3

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.auth import is_auth_enabled
from app.config import get_settings
from app.database import ensure_data_dirs, get_db, init_db
from app.routers import analytics, auth, catalog, concerts, entities
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Garante diretórios e schema SQLite inicializados na subida do servidor."""
    ensure_data_dirs()
    init_db()
    yield


def create_app() -> FastAPI:
    """Constrói e configura a instância FastAPI."""
    settings = get_settings()
    application = FastAPI(
        title="Livro dos FIEIS",
        description="Livro dos FIEIS — API pessoal para catalogar concertos de música clássica.",
        version="0.1.0",
        lifespan=lifespan,
    )

    @application.get("/api/health", response_model=HealthResponse, tags=["health"])
    def health(conn: sqlite3.Connection = Depends(get_db)) -> HealthResponse:
        composers_count = conn.execute("SELECT COUNT(*) FROM composers").fetchone()[0]
        works_count = conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
        concerts_count = conn.execute("SELECT COUNT(*) FROM concerts").fetchone()[0]
        return HealthResponse(
            status="ok",
            database_path=str(get_settings().database_path),
            composers_count=composers_count,
            works_count=works_count,
            concerts_count=concerts_count,
            auth_enabled=is_auth_enabled(),
        )

    application.include_router(auth.router)
    application.include_router(catalog.router)
    application.include_router(entities.router)
    application.include_router(concerts.router)
    application.include_router(analytics.router)

    static_dir = settings.project_root / "static"
    if static_dir.is_dir():
        application.mount("/static", StaticFiles(directory=static_dir), name="static")

    @application.get("/favicon.ico", include_in_schema=False)
    def favicon() -> FileResponse:
        favicon_file = get_settings().project_root / "static" / "icons" / "favicon.ico"
        if not favicon_file.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Favicon não encontrado.",
            )
        return FileResponse(favicon_file, media_type="image/x-icon")

    @application.get("/manifest.json", include_in_schema=False)
    def pwa_manifest() -> FileResponse:
        manifest_file = get_settings().project_root / "static" / "manifest.json"
        if not manifest_file.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Manifesto PWA não encontrado.",
            )
        return FileResponse(manifest_file, media_type="application/manifest+json")

    @application.get("/sw.js", include_in_schema=False)
    def pwa_service_worker() -> FileResponse:
        sw_file = get_settings().project_root / "static" / "sw.js"
        if not sw_file.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service worker não encontrado.",
            )
        return FileResponse(
            sw_file,
            media_type="application/javascript",
            headers={
                "Service-Worker-Allowed": "/",
                "Cache-Control": "no-cache",
            },
        )

    @application.get("/", include_in_schema=False, response_model=None)
    def root() -> FileResponse | JSONResponse:
        index_file = get_settings().project_root / "static" / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return JSONResponse(
            {
                "name": "Livro dos FIEIS",
                "status": "ok",
                "docs": "/docs",
                "health": "/api/health",
            }
        )

    return application


app = create_app()
