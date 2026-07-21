"""Реестр модулей отделов.

Каждый модуль отдела живёт в `app/modules/<name>/` и экспортирует
`router = APIRouter(prefix="/<name>")` в `router.py`. Ядро монтирует все
перечисленные здесь роутеры под `/api` (см. main.py).

Чтобы добавить модуль (например, commerce):
  1) скопировать `_template/` → `commerce/`;
  2) в `commerce/router.py` задать prefix="/commerce" и ручки по контракту;
  3) добавить "commerce" в MODULE_NAMES ниже.
Дашборд-хуки (dashboard_kpis/funnel/revenue_chart/alerts в service.py)
подхватываются автоматически — см. app/core/dashboard.py.

`_template` — это документированная конвенция, НЕ рабочий модуль: он не в списке.
"""
from __future__ import annotations

from importlib import import_module

from fastapi import APIRouter

# Модули отделов, монтируемые под /api. Пусто на этапе ядра — commerce/finance/
# legal добавляются своими промптами.
MODULE_NAMES: list[str] = []


def get_module_routers() -> list[APIRouter]:
    """Собрать роутеры всех зарегистрированных модулей."""
    routers: list[APIRouter] = []
    for name in MODULE_NAMES:
        module = import_module(f"app.modules.{name}.router")
        router = getattr(module, "router", None)
        if router is None:
            raise RuntimeError(
                f"Модуль '{name}' не экспортирует 'router' в router.py"
            )
        routers.append(router)
    return routers
