"""Авторизация — кросс-сквозная ручка ядра.

POST /api/auth/login, GET /api/auth/me. Формы строго по api-contract.md.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.core.db import fetch_one, get_conn
from app.core.errors import unauthorized
from app.core.schemas import LoginRequest, LoginResponse, Role, User
from app.core.security import create_token, get_current_user, verify_password

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, conn: Connection = Depends(get_conn)) -> LoginResponse:
    row = fetch_one(
        conn,
        """
        SELECT id, login, password_hash, full_name, role, is_active
        FROM app.app_user
        WHERE login = :login
        """,
        {"login": body.login},
    )
    # Единое сообщение на «нет юзера» и «неверный пароль» — не палим существование логина.
    if row is None or not row["is_active"] or not verify_password(body.password, row["password_hash"]):
        raise unauthorized("Неверный логин или пароль")

    user = User(id=row["id"], full_name=row["full_name"], role=Role(row["role"]))
    token = create_token(user_id=user.id, role=user.role.value)
    return LoginResponse(token=token, user=user)


@router.get("/auth/me", response_model=User)
def me(user: User = Depends(get_current_user)) -> User:
    return user
