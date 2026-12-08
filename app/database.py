"""Gerenciamento de conexões SQLite e inicialização do schema."""

from collections.abc import Iterator
from pathlib import Path
import sqlite3

from app.config import get_settings


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Abre uma conexão SQLite configurada com foreign_keys, WAL-friendly e Row factory."""
    if db_path is None:
        target: str | Path = get_settings().database_path
    else:
        target = db_path

    is_memory = str(target) == ":memory:"
    if not is_memory:
        resolved = Path(target)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        target_str = str(resolved)
    else:
        target_str = ":memory:"

    conn = sqlite3.connect(target_str, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if not is_memory:
        conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


_CONCERT_MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("bet_my_guess", "INTEGER CHECK (bet_my_guess BETWEEN 0 AND 10)"),
    ("bet_dad_guess", "INTEGER CHECK (bet_dad_guess BETWEEN 0 AND 10)"),
    ("bet_result", "INTEGER CHECK (bet_result BETWEEN 0 AND 10)"),
)


def _apply_migrations(conn: sqlite3.Connection) -> None:
    """Adiciona colunas introduzidas após a criação inicial do banco de forma idempotente."""
    existing_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(concerts)").fetchall()
    }
    for col_name, col_def in _CONCERT_MIGRATION_COLUMNS:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE concerts ADD COLUMN {col_name} {col_def}")


def init_db(
    db_path: Path | str | None = None,
    schema_path: Path | None = None,
) -> Path:
    """Executa db/schema.sql de forma idempotente e retorna o caminho do banco."""
    settings = get_settings()
    resolved_db = Path(db_path) if db_path is not None else settings.database_path
    resolved_schema = schema_path or settings.schema_path

    schema_sql = resolved_schema.read_text(encoding="utf-8")
    conn = get_connection(resolved_db)
    try:
        conn.executescript(schema_sql)
        _apply_migrations(conn)
        conn.commit()
    finally:
        conn.close()

    return resolved_db


def ensure_data_dirs() -> None:
    """Garante a existência das pastas de banco de dados e uploads."""
    settings = get_settings()
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)


def get_db() -> Iterator[sqlite3.Connection]:
    """Dependência FastAPI para abrir e fechar a conexão SQLite por requisição."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
