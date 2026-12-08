"""Importação idempotente do catálogo Open Opus (`work/dump.json`) para SQLite."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

import httpx

from app.config import get_settings
from app.database import get_connection, init_db


def _clean_str(value: Any) -> str | None:
    """Normaliza strings vazias ou literais `'null'` para `None`."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() == "null":
        return None
    return text


def _norm_part(value: Any) -> str:
    """Normaliza um campo textual para compor chave determinística."""
    return (_clean_str(value) or "").lower()


def make_composer_open_opus_id(composer: dict[str, Any]) -> str:
    """Gera identificador estável para compositores vindos do Open Opus."""
    raw_id = _clean_str(composer.get("id"))
    if raw_id is not None:
        return f"oo:c:{raw_id}"

    raw_key = "|".join(
        [
            _norm_part(composer.get("complete_name")),
            _norm_part(composer.get("name")),
            _norm_part(composer.get("birth")),
        ]
    )
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]
    return f"oo:c:{digest}"


def make_work_open_opus_id(composer_oo_id: str, work: dict[str, Any]) -> str:
    """Gera identificador estável para obras vindas do Open Opus."""
    raw_id = _clean_str(work.get("id"))
    if raw_id is not None:
        return f"oo:w:{raw_id}"

    raw_key = "|".join(
        [
            composer_oo_id.lower(),
            _norm_part(work.get("title")),
            _norm_part(work.get("subtitle")),
            _norm_part(work.get("genre")),
        ]
    )
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]
    return f"oo:w:{digest}"


def fetch_open_opus_dump(url: str, timeout: float = 60.0) -> dict[str, Any]:
    """Baixa o dump JSON oficial do Open Opus."""
    response = httpx.get(url, follow_redirects=True, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Resposta do Open Opus não é um objeto JSON válido.")
    return payload


def seed_from_dict(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, int]:
    """Importa compositores e obras de forma idempotente preservando dados manuais."""
    composers_raw = payload.get("composers")
    if not isinstance(composers_raw, list):
        raise ValueError("Payload do Open Opus inválido: chave 'composers' ausente ou não é lista.")

    stats: dict[str, int] = {
        "composers_inserted": 0,
        "composers_updated": 0,
        "composers_unchanged": 0,
        "works_inserted": 0,
        "works_updated": 0,
        "works_unchanged": 0,
        "works_duplicates_skipped": 0,
    }

    seen_work_oo_ids: set[str] = set()

    with conn:
        existing_composers = {
            row["open_opus_id"]: dict(row)
            for row in conn.execute(
                """
                SELECT id, open_opus_id, name, complete_name, birth_date, death_date, epoch
                FROM composers
                WHERE open_opus_id IS NOT NULL
                """
            )
        }
        existing_works = {
            row["open_opus_id"]: dict(row)
            for row in conn.execute(
                """
                SELECT id, composer_id, open_opus_id, title, subtitle, search_terms, genre
                FROM works
                WHERE open_opus_id IS NOT NULL
                """
            )
        }

        for composer in composers_raw:
            if not isinstance(composer, dict):
                continue

            name = _clean_str(composer.get("name"))
            if name is None:
                continue

            complete_name = _clean_str(composer.get("complete_name")) or name
            birth_date = _clean_str(composer.get("birth"))
            death_date = _clean_str(composer.get("death"))
            epoch = _clean_str(composer.get("epoch"))
            composer_oo_id = make_composer_open_opus_id(composer)

            existing_c = existing_composers.get(composer_oo_id)
            if existing_c is None:
                cursor = conn.execute(
                    """
                    INSERT INTO composers (
                        open_opus_id, name, complete_name, birth_date, death_date, epoch
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (composer_oo_id, name, complete_name, birth_date, death_date, epoch),
                )
                composer_db_id = int(cursor.lastrowid)
                existing_composers[composer_oo_id] = {
                    "id": composer_db_id,
                    "open_opus_id": composer_oo_id,
                    "name": name,
                    "complete_name": complete_name,
                    "birth_date": birth_date,
                    "death_date": death_date,
                    "epoch": epoch,
                }
                stats["composers_inserted"] += 1
            else:
                composer_db_id = int(existing_c["id"])
                changed = (
                    existing_c["name"] != name
                    or existing_c["complete_name"] != complete_name
                    or existing_c["birth_date"] != birth_date
                    or existing_c["death_date"] != death_date
                    or existing_c["epoch"] != epoch
                )
                if changed:
                    conn.execute(
                        """
                        UPDATE composers
                        SET name = ?, complete_name = ?, birth_date = ?, death_date = ?, epoch = ?
                        WHERE id = ?
                        """,
                        (name, complete_name, birth_date, death_date, epoch, composer_db_id),
                    )
                    existing_c.update(
                        {
                            "name": name,
                            "complete_name": complete_name,
                            "birth_date": birth_date,
                            "death_date": death_date,
                            "epoch": epoch,
                        }
                    )
                    stats["composers_updated"] += 1
                else:
                    stats["composers_unchanged"] += 1

            works_raw = composer.get("works") or []
            if not isinstance(works_raw, list):
                continue

            for work in works_raw:
                if not isinstance(work, dict):
                    continue

                title = _clean_str(work.get("title"))
                if title is None:
                    continue

                subtitle = _clean_str(work.get("subtitle"))
                search_terms = _clean_str(work.get("searchterms"))
                genre = _clean_str(work.get("genre"))
                work_oo_id = make_work_open_opus_id(composer_oo_id, work)

                if work_oo_id in seen_work_oo_ids:
                    stats["works_duplicates_skipped"] += 1
                    continue
                seen_work_oo_ids.add(work_oo_id)

                existing_w = existing_works.get(work_oo_id)
                if existing_w is None:
                    cursor = conn.execute(
                        """
                        INSERT INTO works (
                            composer_id, open_opus_id, title, subtitle, search_terms, genre
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (composer_db_id, work_oo_id, title, subtitle, search_terms, genre),
                    )
                    work_db_id = int(cursor.lastrowid)
                    existing_works[work_oo_id] = {
                        "id": work_db_id,
                        "composer_id": composer_db_id,
                        "open_opus_id": work_oo_id,
                        "title": title,
                        "subtitle": subtitle,
                        "search_terms": search_terms,
                        "genre": genre,
                    }
                    stats["works_inserted"] += 1
                else:
                    changed = (
                        existing_w["composer_id"] != composer_db_id
                        or existing_w["title"] != title
                        or existing_w["subtitle"] != subtitle
                        or existing_w["search_terms"] != search_terms
                        or existing_w["genre"] != genre
                    )
                    if changed:
                        conn.execute(
                            """
                            UPDATE works
                            SET composer_id = ?, title = ?, subtitle = ?, search_terms = ?, genre = ?
                            WHERE id = ?
                            """,
                            (
                                composer_db_id,
                                title,
                                subtitle,
                                search_terms,
                                genre,
                                int(existing_w["id"]),
                            ),
                        )
                        existing_w.update(
                            {
                                "composer_id": composer_db_id,
                                "title": title,
                                "subtitle": subtitle,
                                "search_terms": search_terms,
                                "genre": genre,
                            }
                        )
                        stats["works_updated"] += 1
                    else:
                        stats["works_unchanged"] += 1

    stats["total_composers"] = conn.execute("SELECT COUNT(*) FROM composers").fetchone()[0]
    stats["total_works"] = conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    stats["total_works_fts"] = conn.execute("SELECT COUNT(*) FROM works_fts").fetchone()[0]
    return stats


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Configura os argumentos de linha de comando para importação do catálogo."""
    parser = argparse.ArgumentParser(
        description="Inicializa o banco SQLite e importa o dump do Open Opus de forma idempotente."
    )
    parser.add_argument(
        "--file",
        type=Path,
        help="Lê o JSON do Open Opus de um arquivo local em vez de baixar da internet.",
    )
    parser.add_argument(
        "--url",
        type=str,
        help="URL alternativa do dump JSON do Open Opus.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        help="Caminho do arquivo SQLite de destino (padrão: DATABASE_PATH ou data/diario.db).",
    )
    parser.add_argument(
        "--save-dump",
        type=Path,
        help="Salva o JSON baixado no caminho especificado.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada CLI do seed do Open Opus."""
    args = parse_args(argv)
    settings = get_settings()

    db_path = args.db if args.db is not None else settings.database_path
    init_db(db_path)

    if args.file is not None:
        print(f"Lendo dump local de: {args.file}")
        payload = json.loads(args.file.read_text(encoding="utf-8"))
    else:
        url = args.url or settings.open_opus_dump_url
        print(f"Baixando dump do Open Opus de: {url}")
        payload = fetch_open_opus_dump(url)
        if args.save_dump is not None:
            args.save_dump.parent.mkdir(parents=True, exist_ok=True)
            args.save_dump.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            print(f"Dump salvo em: {args.save_dump}")

    conn = get_connection(db_path)
    try:
        stats = seed_from_dict(conn, payload)
    finally:
        conn.close()

    print("\nImportação concluída com sucesso:")
    print(f"  Banco SQLite: {db_path}")
    print(
        "  Compositores: "
        f"{stats['composers_inserted']} inseridos, "
        f"{stats['composers_updated']} atualizados, "
        f"{stats['composers_unchanged']} inalterados "
        f"(total no banco: {stats['total_composers']})"
    )
    print(
        "  Obras:        "
        f"{stats['works_inserted']} inseridas, "
        f"{stats['works_updated']} atualizadas, "
        f"{stats['works_unchanged']} inalteradas, "
        f"{stats['works_duplicates_skipped']} duplicadas ignoradas "
        f"(total no banco: {stats['total_works']}, índice FTS5: {stats['total_works_fts']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
