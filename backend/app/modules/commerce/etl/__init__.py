"""ETL коммерции: три джоба (amocrm/wazzup/meta), каждый логируется в raw.sync_run.

Данные пишем в ОТДЕЛЬНОЙ транзакции `engine.begin()` внутри `sync_run(...)`:
успех → данные и статус success коммитятся; исключение → данные откатываются,
а статус error фиксируется ядром (см. core/sync.py). Ядро при этом не меняем.

Вызываемые функции — точки входа для планировщика (ежечасно) и CLI
(scripts/run_etl.py). Планировщика в ядре пока нет → ручной триггер.
"""
from __future__ import annotations

from app.core.db import engine
from app.core.sync import sync_run
from app.modules.commerce.etl import amocrm, meta, wazzup


def run_amocrm() -> int:
    with sync_run("amocrm") as run:
        with engine.begin() as conn:
            n = amocrm.load_and_transform(conn, run.id)
            run.add_rows(n)
    return n


def run_wazzup() -> int:
    with sync_run("wazzup") as run:
        with engine.begin() as conn:
            n = wazzup.load_and_transform(conn, run.id)
            run.add_rows(n)
    return n


def run_meta() -> int:
    with sync_run("meta") as run:
        with engine.begin() as conn:
            n = meta.load_and_transform(conn, run.id)
            run.add_rows(n)
    return n


def run_all() -> dict[str, int]:
    """Полный прогон в порядке зависимостей:
    meta (кампании) → amocrm (контакты/менеджеры + линковка сделок к кампаниям) →
    wazzup (сообщения ссылаются на контактов/менеджеров)."""
    return {"meta": run_meta(), "amocrm": run_amocrm(), "wazzup": run_wazzup()}
