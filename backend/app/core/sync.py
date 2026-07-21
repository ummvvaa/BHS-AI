"""Хелперы логирования ETL в raw.sync_run.

Единственное место, куда платформа ПИШЕТ на «сырой» стороне: лента запусков
синхронизации. Джобы ETL (модули etl/*, Этап 1+) оборачивают свою работу в
`sync_run(...)`; эндпоинт GET /api/sync/status потом это читает.

    from app.core.sync import sync_run
    with sync_run("amocrm") as run:
        rows = pull_amocrm(...)
        run.add_rows(len(rows))
    # commit/статус проставятся автоматически (success), при исключении — error.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.db import engine, fetch_val

# Канонический список источников (решение №4). Не enum в БД — источники
# добавляются без миграции; проверка кода здесь — «мягкая», для опечаток.
KNOWN_SOURCES = ("amocrm", "wazzup", "meta", "finance", "soniox")


class SyncRun:
    """Хэндл на строку raw.sync_run в пределах одной джобы."""

    def __init__(self, conn: Connection, run_id: int, source: str) -> None:
        self._conn = conn
        self.id = run_id
        self.source = source
        self.rows_read = 0

    def add_rows(self, n: int) -> None:
        self.rows_read += int(n)


def open_run(conn: Connection, source: str) -> SyncRun:
    """Создать запись запуска (status='running') и вернуть хэндл."""
    run_id = fetch_val(
        conn,
        """
        INSERT INTO raw.sync_run (source, status)
        VALUES (:source, 'running')
        RETURNING id
        """,
        {"source": source},
    )
    return SyncRun(conn, int(run_id), source)


def close_run(
    conn: Connection,
    run: SyncRun,
    *,
    status: str = "success",
    error_message: str | None = None,
) -> None:
    """Закрыть запись: finished_at=now(), статус, rows_read, ошибка."""
    conn.execute(
        text(
            """
            UPDATE raw.sync_run
               SET status = :status,
                   finished_at = now(),
                   rows_read = :rows,
                   error_message = :err
             WHERE id = :id
            """
        ),
        {
            "status": status,
            "rows": run.rows_read,
            "err": error_message,
            "id": run.id,
        },
    )


@contextmanager
def sync_run(source: str) -> Iterator[SyncRun]:
    """Контекст-менеджер: открывает запуск, коммитит success или помечает error.

    Каждая джоба получает своё соединение/транзакцию (независимо от HTTP-запросов).
    """
    if source not in KNOWN_SOURCES:
        # не блокируем, но подсвечиваем опечатку на этапе разработки
        import warnings

        warnings.warn(f"Неизвестный source '{source}' (ожидался один из {KNOWN_SOURCES})")

    # ВСЁ соединение — под try/finally, включая setup (open_run + первый commit).
    # Иначе сбой на INSERT 'running' или первом commit утёк бы соединением пула.
    conn = engine.connect()
    try:
        trans = conn.begin()
        run = open_run(conn, source)
        trans.commit()  # фиксируем 'running' сразу, чтобы статус был виден в ленте

        trans = conn.begin()
        try:
            yield run
            close_run(conn, run, status="success")
            trans.commit()
        except Exception as exc:  # noqa: BLE001 — логируем любую ошибку джобы
            trans.rollback()
            # статус ошибки пишем отдельной транзакцией, чтобы он сохранился
            err_trans = conn.begin()
            close_run(conn, run, status="error", error_message=str(exc)[:2000])
            err_trans.commit()
            raise
    finally:
        conn.close()
