"""Сборка ответа GET /api/dashboard — ОБОЛОЧКА ядра.

Что делает ядро (решения №2, №3):
* `occupancy` (+ матрица) — считает САМО ядро (простой COUNT, не бизнес-логика
  отдела; пятый модуль `school` не заводим);
* `kpis` / `funnel` / `revenue_chart` / `alerts` — берёт у модулей отделов через
  ЯВНЫЕ точки расширения (`_commerce_*`, `_finance_*`, `_legal_*`). Пока модулей
  нет — возвращаются нулевые заглушки нужной формы с пометками TODO(<модуль>);
* фильтрует блоки ПО РОЛИ: роль получает только разрешённые блоки, алерты —
  только своих типов. Блок, недоступный роли, в ответ не кладётся вовсе
  (фронт готов к отсутствующим ключам — decisions.md §2).

Когда модуль появится, он экспортирует в своём `service.py`:
    dashboard_kpis(conn, period) -> dict          # частичный kpis
    dashboard_funnel(conn, period) -> list         # этапы воронки
    dashboard_revenue_chart(conn, period) -> list  # недельные корзины план/факт
    dashboard_alerts(conn, period) -> list          # алерты своего домена
— и заглушка ниже заменяется на реальный вызов (см. try/except-импорты).
"""
from __future__ import annotations

from importlib import import_module
from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import fetch_all, fetch_val
from app.core.schemas import Period, Role, User

CURRENCY = "KZT"

# ── Матрица видимости блоков по ролям (decisions.md §2). owner — всё, неявно. ──
# Значения — множества ролей (кроме owner), которым блок доступен.
_BLOCK_ROLES: dict[str, set[str]] = {
    "occupancy":     {Role.commercial.value, Role.finance.value, Role.legal.value},
    "kpis_commerce": {Role.commercial.value},  # new_leads / conversion / ad_spend
    "kpis_finance":  {Role.finance.value},      # income / receivables
    "funnel":        {Role.commercial.value},
    "revenue_chart": {Role.finance.value},
}

# Алерты фильтруются по типу (decisions.md §2: commercial→лиды, finance→просрочки,
# legal→договоры/лицензии). owner видит все.
_ALERT_TYPE_ROLES: dict[str, set[str]] = {
    "overdue_payment":  {Role.finance.value},
    "cold_lead":        {Role.commercial.value},
    "incomplete_deal":  {Role.commercial.value},  # успешки без класса/языка/ФИО
    "contract_signing": {Role.legal.value},
    "license":          {Role.legal.value},  # тип алерта по контракту v1.1
}


def _can(role: Role, block: str) -> bool:
    if role == Role.owner:
        return True
    return role.value in _BLOCK_ROLES.get(block, set())


# ── occupancy — считает ядро (реальный SQL) ──────────────────────────────────

def _fallback_academic_year(d) -> str:
    # Дублирует логику seed_dim_date, если дата вне засеянного диапазона.
    return f"{d.year}-{d.year + 1}" if d.month >= 9 else f"{d.year - 1}-{d.year}"


def _resolve_academic_year(conn: Connection, period: Period) -> str | None:
    """Учебный год для наполненности.

    Базово — из dim_date по концу периода (decisions.md). НО в летнее окно
    приёма (напр. июль-2026) правило «сентябрьского переката» даёт УЖЕ
    завершившийся год (2025-2026), тогда как школа набирает СЛЕДУЮЩИЙ
    (2026-2027, единственный засеянный). Поэтому: если под выбранный год классов
    нет — берём ближайший предстоящий набор, у которого классы есть, иначе —
    самый поздний доступный. Формат 'YYYY-YYYY' → лексикографика = хронология.
    (Открытый вопрос семантики набора — в decisions.md «ещё открыто».)
    """
    derived = fetch_val(
        conn,
        "SELECT academic_year FROM core.dim_date WHERE date_day = :d",
        {"d": period.date_to},
    ) or _fallback_academic_year(period.date_to)

    if fetch_val(conn, "SELECT 1 FROM core.dim_class WHERE academic_year = :ay LIMIT 1",
                 {"ay": derived}):
        return derived

    upcoming = fetch_val(
        conn,
        "SELECT min(academic_year) FROM core.dim_class WHERE academic_year >= :ay",
        {"ay": derived},
    )
    return upcoming or fetch_val(conn, "SELECT max(academic_year) FROM core.dim_class")


def compute_occupancy(conn: Connection, period: Period) -> dict[str, Any]:
    """Наполненность классов на учебный год, релевантный периоду."""
    ay = _resolve_academic_year(conn, period)

    rows = fetch_all(
        conn,
        """
        SELECT c.grade,
               c.stream,
               count(s.id) FILTER (WHERE s.status = 'enrolled') AS enrolled,
               c.capacity
        FROM core.dim_class c
        LEFT JOIN core.dim_student s
               ON s.class_id = c.id AND s.status = 'enrolled'
        WHERE c.academic_year = :ay
        GROUP BY c.id, c.grade, c.stream, c.capacity
        ORDER BY c.grade, c.stream
        """,
        {"ay": ay},
    )

    matrix = [
        {
            "grade": r["grade"],
            "stream": r["stream"],
            "enrolled": int(r["enrolled"]),
            "capacity": int(r["capacity"]),
        }
        for r in rows
    ]
    enrolled = sum(m["enrolled"] for m in matrix)
    capacity = sum(m["capacity"] for m in matrix)
    percent = round(enrolled / capacity * 100, 1) if capacity else 0.0

    return {
        "enrolled": enrolled,
        "capacity": capacity,
        "percent": percent,
        "target": capacity,  # target = sum(capacity), НЕ план (решение №1)
        "matrix": matrix,
    }


# ── Контрибьюторы модулей (точки расширения). Пока — заглушки формы контракта. ─

def _module_hook(mod_name: str, hook_name: str):
    """Вернуть `service.<hook_name>` модуля отдела, либо None.

    Дашборд-хуки ОПЦИОНАЛЬНЫ (см. _template/service.py): модуль может
    существовать, но не объявлять конкретный хук — тогда ядро берёт заглушку.
    Поэтому:
    * модуль/его service.py отсутствует → None (заглушка);
    * хук не объявлен → None (заглушка);
    * НО реальная ошибка импорта ВНУТРИ модуля (сломанный `import foo`)
      пробрасывается — это баг модуля, а не повод молча подставить нули.
    """
    target = f"app.modules.{mod_name}"
    try:
        module = import_module(f"{target}.service")
    except ModuleNotFoundError as exc:
        if exc.name and (exc.name == target or exc.name.startswith(target + ".")):
            return None
        raise
    return getattr(module, hook_name, None)


def _commerce_kpis(conn: Connection, period: Period) -> dict[str, Any]:
    # TODO(commerce): new_leads = COUNT(fct_deal) за период + delta_pct к
    #   предыдущему периоду той же длины; conversion = won/leads;
    #   ad_spend = SUM(fct_ad_spend.spend), cac = spend / contracts.
    stub = {
        "new_leads": {"count": 0, "delta_pct": 0.0},
        "conversion": {"lead_to_contract_pct": 0.0},
        "ad_spend": {"amount": 0, "cac": 0},
    }
    fn = _module_hook("commerce", "dashboard_kpis")
    return fn(conn, period) if fn is not None else stub


def _finance_kpis(conn: Connection, period: Period) -> dict[str, Any]:
    # TODO(finance): income.plan = SUM(fct_plan income за месяцы периода),
    #   income.fact = SUM(fct_finance_entry income); receivables = дебиторка
    #   (fct_payment_schedule: due_date<today и не оплачено) + число семей.
    stub = {
        "income": {"plan": 0, "fact": 0, "currency": CURRENCY},
        "receivables": {"amount": 0, "families": 0},
    }
    fn = _module_hook("finance", "dashboard_kpis")
    return fn(conn, period) if fn is not None else stub


def _commerce_funnel(conn: Connection, period: Period) -> list[dict[str, Any]]:
    # TODO(commerce): этапы из dim_stage/fct_stage_change с conv_pct.
    fn = _module_hook("commerce", "dashboard_funnel")
    return fn(conn, period) if fn is not None else []


def _finance_revenue_chart(conn: Connection, period: Period) -> list[dict[str, Any]]:
    # TODO(finance): недельные корзины периода — plan (месячный план,
    #   разбитый по неделям) и fact (SUM оплат/проводок по неделе).
    fn = _module_hook("finance", "dashboard_revenue_chart")
    return fn(conn, period) if fn is not None else []


def _collect_alerts(conn: Connection, period: Period) -> list[dict[str, Any]]:
    # TODO(<модуль>): finance→overdue_payment, commerce→cold_lead,
    #   legal→contract_signing/license.
    alerts: list[dict[str, Any]] = []
    for mod_name in ("finance", "commerce", "legal"):
        fn = _module_hook(mod_name, "dashboard_alerts")
        if fn is not None:
            alerts.extend(fn(conn, period))
    return alerts


def _alerts_for_role(conn: Connection, period: Period, role: Role) -> list[dict[str, Any]]:
    alerts = _collect_alerts(conn, period)
    if role == Role.owner:
        return alerts
    allowed = {t for t, roles in _ALERT_TYPE_ROLES.items() if role.value in roles}
    return [a for a in alerts if a.get("type") in allowed]


# ── Сборка ответа по роли ────────────────────────────────────────────────────

def build_dashboard(conn: Connection, period: Period, user: User) -> dict[str, Any]:
    role = user.role
    resp: dict[str, Any] = {"period": period.as_contract()}

    # occupancy — всем ролям (decisions.md §2).
    if _can(role, "occupancy"):
        resp["occupancy"] = compute_occupancy(conn, period)

    # kpis — собираем только разрешённые роли под-блоки (не считаем чужое вовсе).
    kpis: dict[str, Any] = {}
    if _can(role, "kpis_commerce"):
        kpis.update(_commerce_kpis(conn, period))
    if _can(role, "kpis_finance"):
        kpis.update(_finance_kpis(conn, period))
    if kpis:
        resp["kpis"] = kpis

    if _can(role, "funnel"):
        resp["funnel"] = _commerce_funnel(conn, period)

    if _can(role, "revenue_chart"):
        resp["revenue_chart"] = _finance_revenue_chart(conn, period)

    # alerts — есть у всех ролей, но отфильтрованы по типу.
    resp["alerts"] = _alerts_for_role(conn, period, role)

    return resp
