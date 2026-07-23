"""Слой БД: engine, сессии-подключения, хелперы запросов.

SQLAlchemy 2.0 Core, синхронно, драйвер psycopg3 (решение из decisions.md).
Модули и core читают ТОЛЬКО из схемы `core` (в источники ничего не пишем,
кроме raw.sync_run через core/sync.py при работе ETL).

Использование в эндпоинте:

    from app.core.db import get_conn
    from sqlalchemy import text

    @router.get(...)
    def handler(conn = Depends(get_conn)):
        rows = fetch_all(conn, "SELECT ... WHERE d >= :from", {"from": period.date_from})
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from app.config import settings

# pool_pre_ping — переживаем разрыв соединения (docker db рестартовал и т.п.).
# future=True — семантика SQLAlchemy 2.0.
# connect_args timezone — сессия БД в таймзоне приложения (Asia/Almaty): чтобы
#   '::date'-бакетирование timestamptz в запросах совпадало с МЕСТНЫМ днём (период
#   считается локально). Иначе near-midnight записи попадают не в тот день. Решение
#   decisions.md: «хранение в UTC, но день/месяц — местные».
engine: Engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
    connect_args={"options": f"-c timezone={settings.app_tz}"},
)


def get_conn() -> Iterator[Connection]:
    """FastAPI-зависимость: одно подключение на запрос, транзакция на запрос.

    `engine.begin()` открывает транзакцию и коммитит/откатывает по выходу.
    Для read-only ручек это дёшево и корректно (пустой коммит).
    """
    with engine.begin() as conn:
        yield conn


# ── Хелперы запросов (тонкие обёртки, чтобы не тащить text() в каждый сервис) ──

def fetch_all(
    conn: Connection, sql: str, params: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Список строк как list[dict] (ключи = имена колонок)."""
    result = conn.execute(text(sql), params or {})
    return [dict(row) for row in result.mappings().all()]


def fetch_one(
    conn: Connection, sql: str, params: Mapping[str, Any] | None = None
) -> dict[str, Any] | None:
    """Первая строка как dict или None."""
    result = conn.execute(text(sql), params or {})
    row = result.mappings().first()
    return dict(row) if row is not None else None


def fetch_val(
    conn: Connection, sql: str, params: Mapping[str, Any] | None = None
) -> Any:
    """Скалярное значение (первая колонка первой строки) или None."""
    result = conn.execute(text(sql), params or {})
    return result.scalar()


def execute(
    conn: Connection,
    sql: str,
    params: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None = None,
) -> None:
    """Выполнить запрос без возврата строк (INSERT/UPDATE, в т.ч. executemany).

    Пустой список параметров (executemany без строк) → no-op: иначе `[] or {}`
    выродилось бы в один execute с несвязанными плейсхолдерами и упало бы.
    """
    if isinstance(params, (list, tuple)) and not params:
        return
    conn.execute(text(sql), params if params is not None else {})


def ping() -> bool:
    """Проверка живости БД для /health."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
