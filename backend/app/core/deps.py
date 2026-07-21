"""Кросс-сквозные зависимости ядра. Пока — парсер периода `?from=&to=`.

Дефолт периода — текущий месяц в таймзоне приложения (Asia/Almaty):
даты в БД — это date без tz, но «сегодня»/«этот месяц» считаем
по местному календарю, иначе около полуночи UTC период съезжает.
"""
from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

from fastapi import Query

from app.config import settings
from app.core.errors import ApiError
from app.core.schemas import Period

_TZ = ZoneInfo(settings.app_tz)


def today_local() -> date:
    """Сегодня по таймзоне приложения (не UTC)."""
    from datetime import datetime

    return datetime.now(_TZ).date()


def _month_bounds(d: date) -> tuple[date, date]:
    """Первый и последний день месяца, в который попадает d."""
    first = d.replace(day=1)
    if d.month == 12:
        next_first = date(d.year + 1, 1, 1)
    else:
        next_first = date(d.year, d.month + 1, 1)
    last = date.fromordinal(next_first.toordinal() - 1)
    return first, last


def get_period(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
) -> Period:
    """Разбор и валидация периода. Правила:

    * оба не заданы  → текущий месяц (местный);
    * задан только один → второй достраивается до границы его месяца;
    * from > to        → 422 (validation_error).

    FastAPI сам валидирует формат YYYY-MM-DD (тип date); кривой формат →
    RequestValidationError → 422 в едином формате.
    """
    if date_from is None and date_to is None:
        return Period(date_from=_month_bounds(today_local())[0],
                      date_to=_month_bounds(today_local())[1])

    if date_from is None:
        date_from = _month_bounds(date_to)[0]
    if date_to is None:
        date_to = _month_bounds(date_from)[1]

    if date_from > date_to:
        raise ApiError(
            "validation_error",
            "Параметр 'from' не может быть позже 'to'",
            status_code=422,
            details={"from": date_from.isoformat(), "to": date_to.isoformat()},
        )

    return Period(date_from=date_from, date_to=date_to)
