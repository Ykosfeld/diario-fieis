"""Backup seguro do SQLite (modo WAL) e das fotos em uploads/.

Uso:
    .venv/bin/python deploy/backup.py
    .venv/bin/python deploy/backup.py --dest /home/pi/backups --keep 14 --include-uploads
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tarfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings


def backup_sqlite(source_db: Path, target_db: Path) -> None:
    """Usa a API nativa `.backup()` do SQLite, segura mesmo com o servidor rodando em WAL."""
    if not source_db.is_file():
        raise FileNotFoundError(f"Banco SQLite não encontrado: {source_db}")

    target_db.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
    dst = sqlite3.connect(target_db)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()


def backup_uploads(uploads_dir: Path, target_tar: Path) -> bool:
    """Compacta a pasta de fotos dos programas em `.tar.gz`, se existir e tiver arquivos."""
    if not uploads_dir.is_dir() or not any(uploads_dir.iterdir()):
        return False

    target_tar.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target_tar, "w:gz") as tar:
        tar.add(uploads_dir, arcname="uploads")
    return True


def prune_old_files(dest_dir: Path, pattern: str, keep: int) -> int:
    """Mantém apenas os `keep` arquivos mais recentes que casam com `pattern`."""
    if keep <= 0:
        return 0
    files = sorted(dest_dir.glob(pattern), key=lambda p: p.name, reverse=True)
    removed = 0
    for old_file in files[keep:]:
        old_file.unlink(missing_ok=True)
        removed += 1
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description="Backup seguro do Livro dos FIEIS.")
    parser.add_argument(
        "--dest",
        type=Path,
        default=PROJECT_ROOT / "backups",
        help="Diretório de destino dos backups (padrão: ./backups).",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=7,
        help="Quantos backups recentes manter no disco (padrão: 7).",
    )
    parser.add_argument(
        "--include-uploads",
        action="store_true",
        help="Também gera um arquivo .tar.gz com as fotos de data/uploads/.",
    )
    args = parser.parse_args()

    settings = get_settings()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = args.dest.expanduser().resolve()

    db_backup_path = dest_dir / f"diario_{stamp}.db"
    backup_sqlite(settings.database_path, db_backup_path)
    pruned_db = prune_old_files(dest_dir, "diario_*.db", args.keep)
    print(f"Backup SQLite salvo em: {db_backup_path} (removidos antigos: {pruned_db})")

    if args.include_uploads:
        uploads_backup_path = dest_dir / f"uploads_{stamp}.tar.gz"
        if backup_uploads(settings.uploads_dir, uploads_backup_path):
            pruned_up = prune_old_files(dest_dir, "uploads_*.tar.gz", args.keep)
            print(f"Backup de uploads salvo em: {uploads_backup_path} (removidos antigos: {pruned_up})")
        else:
            print("Nenhum arquivo em uploads/ para arquivar.")


if __name__ == "__main__":
    main()
