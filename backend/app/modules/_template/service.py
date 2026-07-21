"""ШАБЛОН сервиса модуля отдела — чистые функции `(conn, period) -> dict|list`.

Вся математика отдела — здесь (не в router.py и не в ядре). Функции принимают
подключение и период, возвращают готовую к сериализации структуру формы контракта.

Опциональные ДАШБОРД-ХУКИ (подхватываются core/dashboard.py, если объявлены):
    def dashboard_kpis(conn, period) -> dict:          ...  # частичный kpis
    def dashboard_funnel(conn, period) -> list:         ...  # этапы воронки
    def dashboard_revenue_chart(conn, period) -> list:  ...  # недельные корзины
    def dashboard_alerts(conn, period) -> list:          ...  # алерты своего домена
Определять их НЕобязательно — ядро использует нулевые заглушки, пока их нет.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import fetch_all
from app.core.schemas import Period


def example(conn: Connection, period: Period) -> dict[str, Any]:
    """Демо: читаем из core с учётом периода. Замените реальной логикой раздела."""
    rows = fetch_all(
        conn,
        """
        SELECT count(*) AS deals
        FROM core.fct_deal
        WHERE created_at::date BETWEEN :date_from AND :date_to
        """,
        {"date_from": period.date_from, "date_to": period.date_to},
    )
    return {"deals": rows[0]["deals"] if rows else 0, "period": period.as_contract()}
