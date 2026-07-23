"""Настройки приложения из окружения (.env). Секретов в коде нет.

Единая точка правды по конфигу; всё остальное импортирует `settings`.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env лежит в КОРНЕ репозитория (там же docker-compose.yml), а запускаемся мы из
# backend/ — относительный путь ".env" резолвился от рабочей папки и файл молча
# не читался. Это не безобидно: приложение поднималось на дефолтном jwt_secret,
# совпадение остальных дефолтов с локальной средой прятало проблему.
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── База данных ─────────────────────────────────────────────────────────
    database_url: str = Field(
        default="postgresql+psycopg://bhs:bhs@localhost:5432/bhs",
        description="SQLAlchemy URL (psycopg3-драйвер).",
    )

    # ── JWT ─────────────────────────────────────────────────────────────────
    jwt_secret: str = Field(default="dev-change-me-please-32chars-minimum-secret")
    jwt_alg: str = Field(default="HS256")
    jwt_ttl_hours: int = Field(default=12)

    # ── Локаль / время ──────────────────────────────────────────────────────
    # Asia/Almaty: хранение в UTC, «текущий месяц» и days_overdue — в местной.
    app_tz: str = Field(default="Asia/Almaty")

    # ── Сиды ────────────────────────────────────────────────────────────────
    seed_password: str = Field(default="bhs12345")

    # ── CORS ────────────────────────────────────────────────────────────────
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
