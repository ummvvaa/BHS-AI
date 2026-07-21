"""Точка входа: создаёт FastAPI-приложение, навешивает обработчики ошибок,
CORS и монтирует роутеры.

Структура монтирования:
* /health                      — health-check (корень)
* /api/auth/*, /api/settings/*,
  /api/sync/*, /api/dashboard   — кросс-сквозные ручки ЯДРА (принадлежат core)
* /api/<module>/*               — роутеры модулей отделов из реестра
                                  (app/modules/__init__.py:MODULE_NAMES)

Запуск: uvicorn app.main:app --reload  (из каталога backend/)
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, dashboard, health, settings as settings_api, sync
from app.config import settings
from app.core.errors import register_error_handlers
from app.modules import get_module_routers


def create_app() -> FastAPI:
    app = FastAPI(
        title="BHS AI — backend",
        version="0.1.0",
        description="Модульный монолит: ядро + модули отделов. Читает из core DWH.",
    )

    # Единый формат ошибок (401/403/404/422/500).
    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health в корне (не под /api).
    app.include_router(health.router)

    # Кросс-сквозные ручки ядра под /api.
    for core_router in (auth.router, settings_api.router, sync.router, dashboard.router):
        app.include_router(core_router, prefix="/api")

    # Роутеры модулей отделов (каждый со своим prefix), тоже под /api.
    for module_router in get_module_routers():
        app.include_router(module_router, prefix="/api")

    return app


app = create_app()
