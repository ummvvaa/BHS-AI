"""Обёртки над эндпоинтами amoCRM — по одной на сущность.

Перенос etl/amocrm/api.py боевой системы. Низкий уровень (троттлинг, ретраи,
пагинация) — в http.py; здесь только «что тянем и каким фильтром».

Два разных инкремента, и их нельзя путать:
  • сущности (сделки/контакты/задачи) меняются → фильтр по updated_at;
  • события (/api/v4/events) неизменяемы → фильтр по created_at.
Инкремент событий по updated_at пропускал бы часть истории.

Источники ТОЛЬКО на чтение: ни одного POST/PATCH/DELETE в этом модуле нет.
"""
from __future__ import annotations

import httpx

from app.modules.commerce.config import commerce_settings
from app.modules.commerce.etl.http import TIMEOUT_SEC, fetch_all_pages

LEADS_PATH = "/api/v4/leads"
EVENTS_PATH = "/api/v4/events"


def _since(params: dict | None, since_ts: int | None, field: str = "updated_at") -> dict:
    """Добавить фильтр инкремента, если водяной знак известен."""
    out = dict(params or {})
    if since_ts is not None:
        out[f"filter[{field}][from]"] = since_ts
    return out


# ── Сущности (инкремент по updated_at) ──────────────────────────────────────

def fetch_leads(since_ts: int | None = None) -> list[dict]:
    """Сделки. `with=contacts` подтягивает связанные контакты в _embedded —
    иначе основной контакт сделки пришлось бы добирать отдельным запросом."""
    return fetch_all_pages(LEADS_PATH, "leads", _since({"with": "contacts"}, since_ts))


def fetch_contacts(since_ts: int | None = None) -> list[dict]:
    return fetch_all_pages("/api/v4/contacts", "contacts", _since(None, since_ts))


def fetch_tasks(since_ts: int | None = None) -> list[dict]:
    return fetch_all_pages("/api/v4/tasks", "tasks", _since(None, since_ts))


# ── Словари (тянутся целиком каждый прогон) ─────────────────────────────────

def fetch_users() -> list[dict]:
    return fetch_all_pages("/api/v4/users", "users")


def fetch_pipelines() -> list[dict]:
    """Воронки; статусы приходят внутри payload._embedded.statuses."""
    return fetch_all_pages(f"{LEADS_PATH}/pipelines", "pipelines")


def fetch_loss_reasons() -> list[dict]:
    return fetch_all_pages(f"{LEADS_PATH}/loss_reasons", "loss_reasons")


# ── События (инкремент по created_at) ───────────────────────────────────────

def fetch_status_events(since_ts: int | None = None) -> list[dict]:
    """Смены статуса сделок (история воронки). value_before/value_after уже
    приходят в форме [{"lead_status": {"id", "pipeline_id"}}]."""
    params = _since({"filter[type]": "lead_status_changed", "filter[entity]": "lead"},
                    since_ts, "created_at")
    return fetch_all_pages(EVENTS_PATH, "events", params)


def fetch_tag_events(since_ts: int | None = None) -> list[dict]:
    """Добавления тегов к сделкам — ОСНОВА first-touch атрибуции.
    entity_id = сделка, created_at = когда навесили,
    value_after[0].tag.name = имя тега."""
    params = _since({"filter[type]": "entity_tag_added", "filter[entity]": "lead"},
                    since_ts, "created_at")
    return fetch_all_pages(EVENTS_PATH, "events", params)


def fetch_deletion_events(since_ts: int | None = None) -> list[dict]:
    """События удаления сделок. Единственный способ узнать об удалении:
    /api/v4/leads удалённые сделки просто не возвращает, и без этих событий
    они вечно «фантомят» в raw."""
    params = _since({"filter[type]": "lead_deleted", "filter[entity]": "lead"},
                    since_ts, "created_at")
    return fetch_all_pages(EVENTS_PATH, "events", params)


# ── Сверка (reconcile) ──────────────────────────────────────────────────────

def fetch_leads_created_since(since_ts: int) -> list[dict]:
    """Сделки, СОЗДАННЫЕ за окно — вход суточной сверки. Именно created_at:
    инкремент идёт по updated_at, и сравнивать окна разных смыслов нельзя."""
    return fetch_all_pages(LEADS_PATH, "leads", {"filter[created_at][from]": since_ts})


def lead_is_deleted(lead_id: int) -> bool:
    """True ТОЛЬКО если amoCRM явно не отдаёт сделку (204/404 → удалена/слита).

    200 (живая) и любой другой ответ (5xx, таймаут) → False: на неопределённости
    НЕ удаляем. Это точечное подтверждение кандидата сверки — защита от ложного
    удаления живой сделки, «проскочившей» между страницами пагинации.
    """
    url = f"{commerce_settings.amocrm_base_url.rstrip('/')}{LEADS_PATH}/{lead_id}"
    headers = {"Authorization": f"Bearer {commerce_settings.amocrm_token}"}
    try:
        response = httpx.get(url, headers=headers, timeout=TIMEOUT_SEC)
    except httpx.HTTPError:
        return False
    return response.status_code in (204, 404)
