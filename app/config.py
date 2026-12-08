"""Configurações portáveis carregadas a partir de variáveis de ambiente e `.env`."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _resolve_path(raw: str | None, default: str) -> Path:
    """Resolve um caminho relativo à raiz do projeto ou mantém se já for absoluto."""
    candidate = Path((raw or default).strip() or default)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


@dataclass(frozen=True)
class Settings:
    """Configurações da aplicação para desenvolvimento local e Raspberry Pi 3."""

    project_root: Path
    database_path: Path
    uploads_dir: Path
    schema_path: Path
    host: str
    port: int
    app_password: str
    session_secret: str
    gemini_api_key: str
    gemini_model: str
    open_opus_dump_url: str


def get_settings() -> Settings:
    """Lê as configurações atuais do ambiente para permitir sobrescrita em testes."""
    port_raw = os.environ.get("PORT", "8000").strip() or "8000"
    return Settings(
        project_root=PROJECT_ROOT,
        database_path=_resolve_path(os.environ.get("DATABASE_PATH"), "data/diario.db"),
        uploads_dir=_resolve_path(os.environ.get("UPLOADS_DIR"), "data/uploads"),
        schema_path=PROJECT_ROOT / "db" / "schema.sql",
        host=os.environ.get("HOST", "0.0.0.0").strip() or "0.0.0.0",
        port=int(port_raw),
        app_password=os.environ.get("APP_PASSWORD", ""),
        session_secret=os.environ.get("SESSION_SECRET", ""),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
        or "gemini-2.5-flash",
        open_opus_dump_url=os.environ.get(
            "OPEN_OPUS_DUMP_URL", "https://api.openopus.org/work/dump.json"
        ).strip()
        or "https://api.openopus.org/work/dump.json",
    )
