"""Роутер модуля commerce. Пути/формы — по api-contract.md v1.1.

Доступ: commercial + owner (owner подставляется require_role автоматически).
Маскирование PII — на слое ОТВЕТА по роли (сервис role-agnostic): решение №5.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.core.db import get_conn
from app.core.deps import get_period
from app.core.masking import apply_phone
from app.core.schemas import Period, Role, User
from app.core.security import require_role

from . import service

router = APIRouter(prefix="/commerce", tags=["commerce"])

# Роль-владелец раздела; owner видит всегда (внутри require_role).
_commercial = require_role(Role.commercial)


@router.get("/funnel")
def funnel(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    _: User = Depends(_commercial),
) -> dict[str, Any]:
    return service.funnel(conn, period)


@router.get("/channels")
def channels(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    _: User = Depends(_commercial),
) -> dict[str, Any]:
    return service.channels(conn, period)


@router.get("/loss-reasons")
def loss_reasons(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    _: User = Depends(_commercial),
) -> dict[str, Any]:
    return service.loss_reasons(conn, period)


@router.get("/managers")
def managers(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    _: User = Depends(_commercial),
) -> dict[str, Any]:
    return service.managers(conn, period)


@router.get("/data-quality")
def data_quality(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    _: User = Depends(_commercial),
) -> dict[str, Any]:
    """Успешки с недозаполненными полями — комдир раздаёт поручения.
    Список живой: часовой синк убирает исправленные карточки сам."""
    return service.incomplete_won(conn, period)


@router.get("/response-time")
def response_time(
    conn: Connection = Depends(get_conn),
    period: Period = Depends(get_period),
    user: User = Depends(_commercial),
) -> dict[str, Any]:
    data = service.response_time(conn, period)
    # worst[].contact — телефон: owner видит полный, остальные — маскированный.
    data["worst"] = [
        {**w, "contact": apply_phone(w["contact"], user.role)} for w in data["worst"]
    ]
    return data
