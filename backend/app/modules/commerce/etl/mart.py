"""Пересчёт витрин mart.* после перепроекции stg.

Перенос etl/amocrm/refresh_mart.py боевой системы.

Обычный REFRESH (без CONCURRENTLY): он допустим внутри транзакции, а весь шаг
перепроекции у нас — одна транзакция. CONCURRENTLY внутри транзакции Postgres
запрещает, и ради него пришлось бы выносить пересчёт в отдельное соединение с
autocommit. На нынешнем объёме (десятки тысяч сделок) пересчёт занимает доли
секунды, поэтому цена блокировки ниже цены усложнения. Уникальные индексы на
витринах уже созданы (008), так что переход на CONCURRENTLY — это правка одной
строки здесь плюс вынос шага из транзакции.
"""
from __future__ import annotations

import logging

from sqlalchemy.engine import Connection

from app.core.db import execute

logger = logging.getLogger(__name__)

MART_VIEWS = (
    "funnel",
    "manager_stats",
    "deals_overview",
    "loss_reasons",
    "overdue_tasks",
    "traffic",
)


def refresh_all(conn: Connection) -> int:
    """Пересчитать все витрины. Возвращает их количество."""
    for view in MART_VIEWS:
        execute(conn, f"REFRESH MATERIALIZED VIEW mart.{view}")
    logger.info("commerce/mart: обновлено витрин: %d", len(MART_VIEWS))
    return len(MART_VIEWS)
