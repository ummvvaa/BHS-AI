"""Единый формат ошибок и обработчики исключений.

Форма (решение из decisions.md, внесена в api-contract.md):

    { "error": { "code": "...", "message": "...", "details": ... } }

`code` — машиночитаемый слаг (unauthorized|forbidden|not_found|validation_error|
internal_error|<кастомный>); `message` — человекочитаемо; `details` — опционально
(напр. список ошибок валидации) либо null.

Модули бросают `ApiError` (или его наследников) — обработчик сам соберёт форму.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    """Доменная ошибка API с явными code/status.

    Пример: raise ApiError("forbidden", "Нет доступа к разделу", status_code=403)
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


# Частые ошибки — короткие фабрики, чтобы модули не помнили коды/статусы.
def unauthorized(message: str = "Требуется авторизация") -> ApiError:
    return ApiError("unauthorized", message, status_code=status.HTTP_401_UNAUTHORIZED)


def forbidden(message: str = "Недостаточно прав") -> ApiError:
    return ApiError("forbidden", message, status_code=status.HTTP_403_FORBIDDEN)


def not_found(message: str = "Не найдено") -> ApiError:
    return ApiError("not_found", message, status_code=status.HTTP_404_NOT_FOUND)


# ── Сборка тела ответа ──────────────────────────────────────────────────────

def _body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


# Маппинг стандартных HTTP-статусов на наши code-слаги.
_STATUS_CODE_SLUG = {
    status.HTTP_401_UNAUTHORIZED: "unauthorized",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_409_CONFLICT: "conflict",
    422: "validation_error",  # literal: HTTP_422_* переименован в новых Starlette
}


def register_error_handlers(app: FastAPI) -> None:
    """Навесить обработчики на приложение (вызывается в main.py)."""

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(exc.code, exc.message, exc.details),
            headers=_auth_headers(exc.status_code),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _STATUS_CODE_SLUG.get(exc.status_code, "http_error")
        message = exc.detail if isinstance(exc.detail, str) else code
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(code, message),
            headers=_auth_headers(exc.status_code),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Ошибки валидации query/body/path — details = список проблем.
        return JSONResponse(
            status_code=422,
            content=_body(
                "validation_error",
                "Некорректные параметры запроса",
                details=_jsonable(exc.errors()),
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        # Наружу не отдаём стектрейс/детали — только 500 в едином формате.
        # (Реальный трейс — в логах uvicorn.)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_body("server_error", "Внутренняя ошибка сервера"),
        )


def _auth_headers(status_code: int) -> dict[str, str]:
    # По RFC для 401 полагается WWW-Authenticate.
    if status_code == status.HTTP_401_UNAUTHORIZED:
        return {"WWW-Authenticate": "Bearer"}
    return {}


def _jsonable(errors: Any) -> Any:
    """Pydantic v2 иногда кладёт в errors() несериализуемые объекты (ctx с
    исключением). Приводим к строкам, чтобы JSONResponse не падал."""
    out = []
    for err in errors:
        e = dict(err)
        ctx = e.get("ctx")
        if isinstance(ctx, dict):
            e["ctx"] = {k: str(v) for k, v in ctx.items()}
        out.append(e)
    return out
