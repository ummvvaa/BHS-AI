"""Мигратор схемы: применяет migrations/*.sql по порядку, с учётом применённых.

Запуск (из каталога backend/):
    python -m scripts.migrate            # применить всё неприменённое
    python -m scripts.migrate --status   # показать, что применено, а что нет

До Промпта 01 v3 список миграций был захардкожен в scripts/init_db.py с прямой
пометкой «появится 003 — заводим таблицу учёта». Появились 003–008, и грубая
проверка «схема есть → миграции пропускаем» стала опасной: на уже
инициализированной базе новые файлы молча не применялись бы.

Без Alembic (решение decisions.md): миграции — простые .sql, применяются
по имени файла в лексикографическом порядке через psycopg3 (простой протокол
допускает несколько стейтментов в одном файле).

Учёт — в etl.schema_migrations. DDL этой таблицы бутстрапится здесь же, иначе
получился бы цикл: чтобы узнать, применена ли миграция, создающая таблицу
учёта, нужна таблица учёта.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

from app.config import settings

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "migrations"

BOOTSTRAP_SQL = """
CREATE SCHEMA IF NOT EXISTS etl;
CREATE TABLE IF NOT EXISTS etl.schema_migrations (
    filename    text PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


def dsn() -> str:
    """SQLAlchemy URL → libpq DSN для psycopg."""
    return settings.database_url.replace("+psycopg", "")


def migration_files() -> list[Path]:
    """Все .sql из migrations/ в порядке имени файла (нумерация = порядок)."""
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


def applied_set(conn: psycopg.Connection) -> set[str]:
    conn.execute(BOOTSTRAP_SQL)
    rows = conn.execute("SELECT filename FROM etl.schema_migrations").fetchall()
    return {r[0] for r in rows}


def apply_migrations(conn: psycopg.Connection, *, verbose: bool = True) -> list[str]:
    """Применить неприменённые миграции. Возвращает имена применённых файлов.

    Каждый файл — своя транзакция: упавшая миграция не оставляет полуприменённой
    схемы и не помечается применённой.
    """
    done = applied_set(conn)
    newly: list[str] = []

    for path in migration_files():
        if path.name in done:
            continue
        sql = path.read_text(encoding="utf-8")
        with conn.transaction():
            conn.execute(sql)
            conn.execute(
                "INSERT INTO etl.schema_migrations (filename) VALUES (%s)",
                (path.name,),
            )
        newly.append(path.name)
        if verbose:
            print(f"  ✓ {path.name}")

    if verbose and not newly:
        print("  — нечего применять (все миграции уже накатаны)")
    return newly


def print_status(conn: psycopg.Connection) -> None:
    done = applied_set(conn)
    for path in migration_files():
        mark = "✓" if path.name in done else " "
        print(f"  [{mark}] {path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Миграции BHS AI DWH")
    parser.add_argument("--status", action="store_true",
                        help="показать статус без применения")
    args = parser.parse_args()

    with psycopg.connect(dsn(), autocommit=True) as conn:
        if args.status:
            print("Статус миграций:")
            print_status(conn)
        else:
            print("Миграции:")
            apply_migrations(conn)

    return 0


if __name__ == "__main__":
    sys.exit(main())
