"""Базовые Pydantic-модели ответов ядра: роли, Period, User, токен.

Модули определяют СВОИ схемы ответов у себя; здесь — только то, что общее.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def iso_z(dt: datetime | None) -> str | None:
    """timestamptz → ISO-8601 в UTC с суффиксом 'Z' (форма контракта).

    БД отдаёт tz-aware datetime (в сессии может быть локальный offset). Приводим
    к UTC и печатаем 'Z' без микросекунд: '2026-07-20T09:00:12Z'. None → None.
    """
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Role(str, Enum):
    owner = "owner"
    commercial = "commercial"
    finance = "finance"
    legal = "legal"


class Period(BaseModel):
    """Разобранный период фильтра (?from=&to=). Всегда валиден: from <= to."""

    date_from: date = Field(serialization_alias="from")
    date_to: date = Field(serialization_alias="to")

    model_config = {"populate_by_name": True}

    def as_contract(self) -> dict[str, str]:
        """Форма { "from": "...", "to": "..." } для тела ответа (см. /dashboard)."""
        return {"from": self.date_from.isoformat(), "to": self.date_to.isoformat()}


class User(BaseModel):
    """Пользователь платформы (форма из api-contract.md: /auth/me, login.user)."""

    id: int
    full_name: str | None = None
    role: Role


class LoginRequest(BaseModel):
    login: str
    password: str


class LoginResponse(BaseModel):
    token: str
    user: User
