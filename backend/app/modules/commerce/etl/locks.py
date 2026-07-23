"""Защита от перекрывающихся прогонов ETL — advisory-lock Postgres.

Перенос etl/amocrm/locks.py боевой системы на SQLAlchemy.

Почему advisory-lock, а не файловый flock: переносимо (одинаково на macOS и на
сервере), не зависит от файловой системы, и лок видят все, кто подключён к той
же БД — включая будущий контейнер планировщика.

Берём СЕССИОННЫЙ лок (pg_try_advisory_lock, не _xact_): он переживает
commit/rollback внутри прогона и держится, пока открыто соединение, а при
падении процесса снимается сам вместе с сессией.
"""
from __future__ import annotations

import contextlib
import logging
import zlib
from collections.abc import Iterator

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_val

logger = logging.getLogger(__name__)

LOCK_NAME = "commerce_etl_sync"


def _lock_key(name: str) -> int:
    """Детерминированный bigint-ключ из имени: одинаков во всех процессах.
    crc32 даёт 0..2^32-1 — сдвигаем в знаковый диапазон int8 Postgres."""
    return zlib.crc32(name.encode()) - 2 ** 31


@contextlib.contextmanager
def advisory_lock(conn: Connection, name: str = LOCK_NAME) -> Iterator[bool]:
    """Внутри блока значение — получен ли лок.

    Лок не получен → это НЕ ошибка: предыдущий прогон ещё идёт, следующий cron
    подхватит. Вызывающий просто выходит с кодом 0.
    """
    key = _lock_key(name)
    acquired = bool(fetch_val(conn, "SELECT pg_try_advisory_lock(:key)", {"key": key}))
    try:
        yield acquired
    finally:
        if acquired:
            try:
                execute(conn, "SELECT pg_advisory_unlock(:key)", {"key": key})
            except Exception:  # noqa: BLE001 — лок уйдёт с закрытием сессии
                logger.warning("не удалось явно снять advisory-lock", exc_info=True)
