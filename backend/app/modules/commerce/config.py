"""Настройки модуля commerce (креды источников + бизнес-пороги).

Читает те же `.env`, но живёт в модуле — ядро не знает про commerce-специфику.
Нет токена источника → ETL работает на сохранённых образцах payload (fixtures).
"""
from __future__ import annotations

import os
from datetime import date
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import ENV_FILE


def _env_file_values() -> dict[str, str]:
    """Все пары KEY=VALUE из .env — включая переменные, которых нет в модели.

    pydantic-settings достаёт из .env только объявленные поля, а нам нужно
    разыменовать произвольное имя (`env:META_TOKEN_2`). Парсер намеренно
    примитивный: .env здесь — плоский список без кавычек и подстановок.
    """
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def _resolve_token(spec: str) -> str:
    """`env:ИМЯ` → значение переменной; всё остальное — сам токен."""
    if not spec:
        return ""
    if not spec.startswith("env:"):
        return spec
    name = spec.removeprefix("env:").strip()
    return os.environ.get(name) or _env_file_values().get(name, "")


class CommerceSettings(BaseSettings):
    # Тот же .env, что и у ядра, и по тому же абсолютному пути (см. app/config.py):
    # относительный путь читался бы только при запуске из корня репозитория.
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8",
                                      extra="ignore")

    # ── AmoCRM (read-only) ──────────────────────────────────────────────────
    amocrm_base_url: str = Field(default="")   # https://<subdomain>.amocrm.ru
    # Долгоживущий JWT СВОЕЙ интеграции (решение блока 0: интеграцию старого
    # дашборда не переиспользуем). Refresh-цикла нет — есть мониторинг срока.
    amocrm_token: str = Field(default="")
    # Нижняя граница первой выгрузки. MVP считает только июльские данные;
    # бэкфилл истории — отдельным шагом после демо (решение блока 0 №7).
    amocrm_since: date = Field(default=date(2026, 7, 1))
    # События добавления тегов тянем ГЛУБЖЕ остальных сущностей: first-touch
    # атрибуция смотрит, какой тег появился на сделке раньше, а тег на июльской
    # сделке мог быть навешен раньше июля. Без запаса first-touch выродился бы
    # в fallback по priority.
    amocrm_tag_events_since: date = Field(default=date(2026, 5, 1))

    # ── Wazzup (read-only) ──────────────────────────────────────────────────
    wazzup_base_url: str = Field(default="https://api.wazzup24.com")
    wazzup_token: str = Field(default="")

    # ── Meta Ads (read-only) ────────────────────────────────────────────────
    meta_base_url: str = Field(default="https://graph.facebook.com/v19.0")
    meta_token: str = Field(default="")
    # Один кабинет — исторический вариант, оставлен для совместимости.
    meta_ad_account_id: str = Field(default="")
    # Кабинетов может быть НЕСКОЛЬКО и в РАЗНЫХ бизнес-менеджерах (в июне-июле
    # школа крутила рекламу из двух БП). Токен системного пользователя выдаётся
    # в пределах своего БП, поэтому у кабинета может быть собственный токен.
    # Формат: "act_123,act_456:env:META_TOKEN_2" — через запятую; после двоеточия
    # указывается токен, если он отличается от общего META_TOKEN. Лучше не сам
    # токен, а ссылка `env:ИМЯ_ПЕРЕМЕННОЙ`: секрет остаётся в одном месте .env,
    # а не размазывается по строке с кабинетами.
    meta_ad_accounts: str = Field(default="")
    # Meta доуточняет статистику задним числом, поэтому окно перезапрашивается
    # хвостом: один проход по свежему дню оставил бы расход заниженным.
    meta_lookback_days: int = Field(default=7)

    # ── Кастомные поля amoCRM, из которых выводится класс ученика ───────────
    # Нужны, чтобы occupancy (считает ядро) видел поступивших. Пока не заданы —
    # ученик заводится без класса, и прогон об этом честно сообщает.
    commerce_field_grade: int | None = Field(default=None)
    commerce_field_stream: int | None = Field(default=None)

    # ── Бизнес-пороги ───────────────────────────────────────────────────────
    # Лид «холодный», если на входящее нет ответа дольше N часов.
    commerce_cold_lead_hours: int = Field(default=4)
    # CAC выше порога → канал «дорогой» (verdict=expensive).
    commerce_cac_expensive_kzt: int = Field(default=100000)

    @field_validator("commerce_field_grade", "commerce_field_stream",
                     "meta_lookback_days", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """Пустая переменная в .env (`FOO=`) — это «не задано», а не пустая строка.

        Без этого закомментированный-по-факту параметр роняет запуск целиком:
        pydantic не умеет привести '' к int | None. В .env.example такие ключи
        стоят пустыми намеренно, чтобы их было видно.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def amocrm_live(self) -> bool:
        return bool(self.amocrm_token and self.amocrm_base_url)

    @property
    def wazzup_live(self) -> bool:
        return bool(self.wazzup_token)

    @property
    def meta_accounts(self) -> list[tuple[str, str]]:
        """Список (account_id, token). Пустой — источник не подключён.

        `act_` в начале id необязателен: Meta принимает и голый номер, а в
        интерфейсе он показывается по-разному. Приводим к одному виду, иначе
        один и тот же кабинет попал бы в raw дважды под разными ключами.

        Токен после двоеточия может быть либо самим значением, либо ссылкой
        `env:ИМЯ` на другую переменную окружения/.env — так секрет второго
        бизнес-менеджера лежит в своей строке, а не внутри списка кабинетов.
        """
        raw = self.meta_ad_accounts or self.meta_ad_account_id
        accounts: list[tuple[str, str]] = []
        for chunk in raw.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            account_id, _, token_spec = chunk.partition(":")
            account_id = account_id.strip().removeprefix("act_")
            token = _resolve_token(token_spec.strip()) or self.meta_token
            if account_id and token:
                accounts.append((account_id, token))
        return accounts

    @property
    def meta_live(self) -> bool:
        return bool(self.meta_accounts)


@lru_cache
def get_commerce_settings() -> CommerceSettings:
    return CommerceSettings()


commerce_settings = get_commerce_settings()
