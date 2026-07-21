"""Настройки модуля commerce (креды источников + бизнес-пороги).

Читает те же `.env`, но живёт в модуле — ядро не знает про commerce-специфику.
Нет токена источника → ETL работает на сохранённых образцах payload (fixtures).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CommerceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── AmoCRM (read-only) ──────────────────────────────────────────────────
    amocrm_base_url: str = Field(default="")   # https://<subdomain>.amocrm.ru
    amocrm_token: str = Field(default="")      # long-lived / OAuth access token

    # ── Wazzup (read-only) ──────────────────────────────────────────────────
    wazzup_base_url: str = Field(default="https://api.wazzup24.com")
    wazzup_token: str = Field(default="")

    # ── Meta Ads (read-only) ────────────────────────────────────────────────
    meta_base_url: str = Field(default="https://graph.facebook.com/v19.0")
    meta_token: str = Field(default="")
    meta_ad_account_id: str = Field(default="")

    # ── Бизнес-пороги ───────────────────────────────────────────────────────
    # Лид «холодный», если на входящее нет ответа дольше N часов.
    commerce_cold_lead_hours: int = Field(default=4)
    # CAC выше порога → канал «дорогой» (verdict=expensive).
    commerce_cac_expensive_kzt: int = Field(default=100000)

    @property
    def amocrm_live(self) -> bool:
        return bool(self.amocrm_token and self.amocrm_base_url)

    @property
    def wazzup_live(self) -> bool:
        return bool(self.wazzup_token)

    @property
    def meta_live(self) -> bool:
        return bool(self.meta_token and self.meta_ad_account_id)


@lru_cache
def get_commerce_settings() -> CommerceSettings:
    return CommerceSettings()


commerce_settings = get_commerce_settings()
