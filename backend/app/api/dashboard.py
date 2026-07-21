"""Дашборд — кросс-сквозная ручка ядра (оболочка).

GET /api/dashboard?from=&to= — доступен всем авторизованным ролям; наполнение
и фильтрация по роли — в core/dashboard.py (occupancy считает ядро, остальное —
точки расширения модулей).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.core.dashboard import build_dashboard
from app.core.db import get_conn
from app.core.deps import get_period
from app.core.schemas import Period, User
from app.core.security import get_current_user

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return build_dashboard(conn, period, user)
