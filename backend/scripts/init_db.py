"""Инициализация БД: применить миграции + сиды + демо-пользователей.

Запуск (из каталога backend/):
    python -m scripts.init_db            # применить схему (если ещё нет) + сиды
    python -m scripts.init_db --reset    # снести схемы и накатить заново

Идемпотентно: если схема уже есть — миграции пропускаются, применяются только
сиды (они сами идемпотентны через ON CONFLICT). Демо-юзеры — ON CONFLICT DO NOTHING.

Без Alembic (решение из decisions.md): миграции — простые .sql, применяются по
порядку через psycopg3 (простой протокол → допускает много стейтментов в файле).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

from app.config import settings
from app.core.security import hash_password

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "migrations"
SEEDS_DIR = REPO_ROOT / "seeds"

# Порядок важен.
MIGRATION_FILES = ["001_init.sql", "002_fct_plan.sql"]
SEED_FILES = ["seed_dim_date.sql", "seed_dim_class.sql", "seed_plans.sql"]

# Демо-пользователи (по одному на роль). Пароль — общий, из SEED_PASSWORD.
DEMO_USERS = [
    ("owner",      "owner",      "Иван Бекұлы (владелец)"),
    ("commercial", "commercial", "Айгерім (коммерция)"),
    ("finance",    "finance",    "Дана (финансы)"),
    ("legal",      "legal",      "Юрист (юр/безопасность)"),
]

SCHEMAS = ("raw", "core", "app", "legal")


def _dsn() -> str:
    """SQLAlchemy URL → libpq DSN для psycopg."""
    return settings.database_url.replace("+psycopg", "")


def _apply_sql_file(conn: psycopg.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    conn.execute(sql)  # без параметров → простой протокол, много стейтментов OK
    print(f"  ✓ {path.name}")


def _already_initialized(conn: psycopg.Connection) -> bool:
    # Грубый признак «схема накатана». Ограничение: если позже появится 003_*.sql,
    # на УЖЕ инициализированной БД без --reset миграции пропустятся целиком.
    # Для MVP путь — `--reset` (мигратор без Alembic). Появится 003 — заводим
    # таблицу учёта применённых миграций.
    row = conn.execute("SELECT to_regclass('core.dim_class')").fetchone()
    return row is not None and row[0] is not None


def _drop_schemas(conn: psycopg.Connection) -> None:
    for schema in SCHEMAS:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    print(f"  ✓ снесены схемы: {', '.join(SCHEMAS)}")


def _seed_users(conn: psycopg.Connection) -> None:
    password_hash = hash_password(settings.seed_password)
    for login, role, full_name in DEMO_USERS:
        conn.execute(
            """
            INSERT INTO app.app_user (login, password_hash, full_name, role)
            VALUES (%(login)s, %(hash)s, %(full_name)s, %(role)s)
            ON CONFLICT (login) DO NOTHING
            """,
            {"login": login, "hash": password_hash, "full_name": full_name, "role": role},
        )
    print(f"  ✓ демо-пользователи: {', '.join(u[0] for u in DEMO_USERS)} "
          f"(пароль из SEED_PASSWORD)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Инициализация BHS AI DWH")
    parser.add_argument("--reset", action="store_true",
                        help="снести схемы (raw/core/app/legal) и накатить заново")
    args = parser.parse_args()

    with psycopg.connect(_dsn(), autocommit=True) as conn:
        if args.reset:
            print("Reset:")
            _drop_schemas(conn)

        initialized = _already_initialized(conn)

        if initialized and not args.reset:
            print("Схема уже существует — применяю только сиды.")
        else:
            print("Миграции:")
            for name in MIGRATION_FILES:
                _apply_sql_file(conn, MIGRATIONS_DIR / name)

        print("Сиды:")
        for name in SEED_FILES:
            _apply_sql_file(conn, SEEDS_DIR / name)

        print("Пользователи:")
        _seed_users(conn)

    print("\nГотово. БД инициализирована.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
