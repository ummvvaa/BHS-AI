"""Безопасность: хэш паролей (bcrypt), JWT create/verify, зависимости
`get_current_user` и `require_role(*roles)`.

Решения: bcrypt, JWT HS256, TTL 12ч, без refresh.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.engine import Connection

from app.config import settings
from app.core.db import fetch_one, get_conn
from app.core.errors import forbidden, unauthorized
from app.core.schemas import Role, User

# auto_error=False → сами бросаем ApiError в едином формате (иначе FastAPI
# отдаст свой 403 мимо нашего обработчика).
_bearer = HTTPBearer(auto_error=False)


# ── Пароли ──────────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # Битый/пустой хэш в БД — считаем несовпадением, не 500.
        return False


# ── JWT ─────────────────────────────────────────────────────────────────────

def create_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.jwt_ttl_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_alg])
    except jwt.ExpiredSignatureError as exc:
        raise unauthorized("Срок действия токена истёк") from exc
    except jwt.PyJWTError as exc:
        raise unauthorized("Невалидный токен") from exc


# ── Зависимости FastAPI ─────────────────────────────────────────────────────

def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    conn: Connection = Depends(get_conn),
) -> User:
    """Достаёт пользователя из Bearer-токена и сверяет с БД (активен ли).

    Кладёт пользователя в request.state.user — удобно для аудита/логов.
    """
    if creds is None or not creds.credentials:
        raise unauthorized("Требуется заголовок Authorization: Bearer <token>")

    payload = decode_token(creds.credentials)
    sub = payload.get("sub")
    if sub is None:
        raise unauthorized("Невалидный токен")

    row = fetch_one(
        conn,
        """
        SELECT id, full_name, role, is_active
        FROM app.app_user
        WHERE id = :id
        """,
        {"id": int(sub)},
    )
    if row is None or not row["is_active"]:
        raise unauthorized("Пользователь не найден или деактивирован")

    user = User(id=row["id"], full_name=row["full_name"], role=Role(row["role"]))
    request.state.user = user
    return user


def require_role(*roles: Role | str):
    """Фабрика зависимости: пускает только перечисленные роли, иначе 403.

    owner видит всё всегда (даже если не указан явно). Использование:

        @router.get(..., dependencies=[Depends(require_role(Role.finance))])
        # или как значение, если нужен сам user:
        user = Depends(require_role("commercial"))
    """
    allowed = {r.value if isinstance(r, Role) else r for r in roles}
    allowed.add(Role.owner.value)  # владелец — всегда

    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role.value not in allowed:
            raise forbidden("Недостаточно прав для этого раздела")
        return user

    return _dep
