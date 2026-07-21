"""ШАБЛОН роутера модуля отдела. Скопируйте папку _template/ → <name>/.

Конвенция (decisions.md):
* `router = APIRouter(prefix="/<name>")` — префикс раздела; ядро добавит `/api`,
  итог: `/api/<name>/...`. Пути и формы ответов — строго по docs/api-contract.md.
* доступ ограничивайте через `require_role(...)` (owner подставляется всегда).
* период фильтра берите зависимостью `get_period` (валидированный Period).
* читайте ТОЛЬКО из схемы core; бизнес-логику держите в service.py (чистые
  функции), а router.py — тонкий (валидация入/выход, вызов сервиса).

Регистрация: добавьте имя модуля в MODULE_NAMES (app/modules/__init__.py).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.core.db import get_conn
from app.core.deps import get_period
from app.core.schemas import Period, Role, User
from app.core.security import require_role

from . import service

# Замените "template" на имя раздела (commerce | finance | legal).
router = APIRouter(prefix="/template", tags=["template"])


@router.get("/example")
def example(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    # роль-владелец раздела; owner видит всегда
    user: User = Depends(require_role(Role.commercial)),
) -> dict[str, Any]:
    return service.example(conn, period)
