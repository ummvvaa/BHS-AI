"""Клиенты источников коммерции (ТОЛЬКО чтение).

Каждый источник — интерфейс + две реализации:
* Fixture* — читает сохранённый образец payload (fixtures/*.json). Используется,
  когда в .env нет кред: ETL полностью прогоняется оффлайн.
* Live*    — реальные read-only вызовы API (urllib, stdlib). Выбирается фабрикой,
  когда креды заданы. Скелет: пагинация/ретраи — TODO при подключении реальных ключей.

Транформации в amocrm/wazzup/meta.py работают ПРОТИВ интерфейса — им всё равно,
живой источник или fixture.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any, Protocol

from app.modules.commerce.config import commerce_settings as cfg

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _http_get_json(url: str, headers: dict[str, str], timeout: int = 30) -> Any:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — доверенные хосты API
        return json.loads(resp.read().decode("utf-8"))


# ── AmoCRM ──────────────────────────────────────────────────────────────────

class AmoCRMClient(Protocol):
    def list_statuses(self) -> list[dict[str, Any]]: ...
    def list_managers(self) -> list[dict[str, Any]]: ...
    def list_contacts(self) -> list[dict[str, Any]]: ...
    def list_deals(self) -> list[dict[str, Any]]: ...


class FixtureAmoCRMClient:
    def __init__(self) -> None:
        self._data = _load_fixture("amocrm.json")

    def list_statuses(self) -> list[dict[str, Any]]:
        return self._data["statuses"]

    def list_managers(self) -> list[dict[str, Any]]:
        return self._data["managers"]

    def list_contacts(self) -> list[dict[str, Any]]:
        return self._data["contacts"]

    def list_deals(self) -> list[dict[str, Any]]:
        return self._data["deals"]


class LiveAmoCRMClient:
    """Скелет реального клиента AmoCRM (read-only). Реальные ответы AmoCRM
    отличаются по форме — адаптер должен привести их к форме fixture-образца.
    TODO(live): пагинация (_embedded, page), custom_fields → phone, since-фильтры."""

    def __init__(self) -> None:
        self._base = cfg.amocrm_base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {cfg.amocrm_token}"}

    def _get(self, path: str) -> Any:
        return _http_get_json(f"{self._base}{path}", self._headers)

    def list_statuses(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveAmoCRMClient.list_statuses: подключить /api/v4/leads/pipelines")

    def list_managers(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveAmoCRMClient.list_managers: подключить /api/v4/users")

    def list_contacts(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveAmoCRMClient.list_contacts: подключить /api/v4/contacts")

    def list_deals(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveAmoCRMClient.list_deals: подключить /api/v4/leads")


def get_amocrm_client() -> AmoCRMClient:
    return LiveAmoCRMClient() if cfg.amocrm_live else FixtureAmoCRMClient()


# ── Wazzup ──────────────────────────────────────────────────────────────────

class WazzupClient(Protocol):
    def list_messages(self) -> list[dict[str, Any]]: ...


class FixtureWazzupClient:
    def list_messages(self) -> list[dict[str, Any]]:
        return _load_fixture("wazzup.json")["messages"]


class LiveWazzupClient:
    """Скелет реального клиента Wazzup (read-only). TODO(live): пагинация, since."""

    def __init__(self) -> None:
        self._base = cfg.wazzup_base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {cfg.wazzup_token}"}

    def list_messages(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveWazzupClient.list_messages: подключить /v3/messages")


def get_wazzup_client() -> WazzupClient:
    return LiveWazzupClient() if cfg.wazzup_live else FixtureWazzupClient()


# ── Meta Ads ────────────────────────────────────────────────────────────────

class MetaClient(Protocol):
    def list_insights(self) -> list[dict[str, Any]]: ...


class FixtureMetaClient:
    def list_insights(self) -> list[dict[str, Any]]:
        return _load_fixture("meta.json")["insights"]


class LiveMetaClient:
    """Скелет реального клиента Meta Marketing API (read-only).
    TODO(live): /act_<id>/insights?level=campaign&time_increment=1&fields=spend,impressions,clicks."""

    def __init__(self) -> None:
        self._base = cfg.meta_base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {cfg.meta_token}"}

    def list_insights(self) -> list[dict[str, Any]]:
        raise NotImplementedError("LiveMetaClient.list_insights: подключить /act_<id>/insights")


def get_meta_client() -> MetaClient:
    return LiveMetaClient() if cfg.meta_live else FixtureMetaClient()
