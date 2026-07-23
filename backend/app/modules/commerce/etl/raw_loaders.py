"""API → raw.* с graceful degradation и обработкой удалений.

Перенос etl/amocrm/raw_loaders.py боевой системы.

«Graceful degradation»: упавшая сущность (нет сети, 5xx, протух токен) НЕ роняет
процесс — загрузчик возвращает ok=False, остальные сущности и перепроекция stg
идут дальше на тех данных, что уже есть в raw. Но это не «тихий успех»:
sync.py по итогам ставит exit≠0 и шлёт алёрт (см. его summarize_run).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy.engine import Connection

from app.core.db import fetch_all
from app.modules.commerce.etl import api, store

logger = logging.getLogger(__name__)

# Порог, за которым сверка отказывается удалять: max(50, 5% окна).
RECONCILE_MAX_STALE_FRAC = 0.05
RECONCILE_MIN_FLOOR = 50
RECONCILE_WINDOW_DAYS = 90


@dataclass
class LoadResult:
    """Итог загрузки одной сущности."""
    entity: str
    ok: bool
    rows: int = 0
    watermark: int | None = None      # max(updated_at|created_at) среди выгруженных
    error: str | None = None


def _max_field(items: list[dict], field: str) -> int | None:
    values = [i.get(field) for i in items if i.get(field)]
    return max(values) if values else None


def _degrade(entity: str, exc: Exception, tail: str) -> LoadResult:
    logger.warning("commerce/%s: выгрузка не удалась — %s: %s (%s)",
                   entity, exc.__class__.__name__, exc, tail)
    return LoadResult(entity, False, error=f"{exc.__class__.__name__}: {exc}")


# ── Сущности (инкремент по updated_at) ──────────────────────────────────────

def _load_entity(conn: Connection, entity: str, table: str, fetch_fn,
                 since_ts: int | None) -> LoadResult:
    try:
        items = fetch_fn(since_ts)
        rows = store.upsert_entities(conn, table, items)
        return LoadResult(entity, True, rows, _max_field(items, "updated_at"))
    except Exception as exc:  # noqa: BLE001 — graceful degradation
        return _degrade(entity, exc, f"продолжаем на данных из raw.amocrm_{table}")


def load_leads(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_entity(conn, "leads", "leads", api.fetch_leads, since_ts)


def load_contacts(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_entity(conn, "contacts", "contacts", api.fetch_contacts, since_ts)


def load_tasks(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_entity(conn, "tasks", "tasks", api.fetch_tasks, since_ts)


# ── События (инкремент по created_at) ───────────────────────────────────────

def load_status_events(conn: Connection, since_ts: int | None = None) -> LoadResult:
    entity = "stage_changes"
    try:
        events = api.fetch_status_events(since_ts)
        rows = store.upsert_status_events(conn, events)
        return LoadResult(entity, True, rows, _max_field(events, "created_at"))
    except Exception as exc:  # noqa: BLE001
        return _degrade(entity, exc, "продолжаем на данных из raw.amocrm_stage_changes")


def load_tag_events(conn: Connection, since_ts: int | None = None) -> LoadResult:
    """Первый прогон (знака нет) = полный бэкфилл истории тегов — без неё
    first-touch выродится в fallback по priority."""
    entity = "tag_events"
    try:
        events = api.fetch_tag_events(since_ts)
        rows = store.upsert_tag_events(conn, events)
        return LoadResult(entity, True, rows, _max_field(events, "created_at"))
    except Exception as exc:  # noqa: BLE001
        return _degrade(entity, exc, "продолжаем на данных из raw.amocrm_tag_events")


def load_deletions(conn: Connection, since_ts: int | None = None) -> LoadResult:
    """События lead_deleted → ЖЁСТКИЙ DELETE из raw.amocrm_leads.

    rows здесь — число реально удалённых строк raw, а НЕ число событий: событий
    почти всегда больше (часть удалённых сделок мы и не синкали).
    """
    entity = "lead_deletions"
    try:
        events = api.fetch_deletion_events(since_ts)
        ids = [e["entity_id"] for e in events if e.get("entity_id")]
        rows = store.delete_leads(conn, ids)
        return LoadResult(entity, True, rows, _max_field(events, "created_at"))
    except Exception as exc:  # noqa: BLE001
        return _degrade(entity, exc, "raw.amocrm_leads без изменений")


# ── Словари (целиком каждый прогон) ─────────────────────────────────────────

def _load_dict(conn: Connection, entity: str, table: str, fetch_fn) -> LoadResult:
    try:
        items = fetch_fn()
        rows = store.upsert_dictionary(conn, table, items)
        return LoadResult(entity, True, rows)
    except Exception as exc:  # noqa: BLE001
        return _degrade(entity, exc, f"продолжаем на данных из raw.amocrm_{table}")


def load_users(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_dict(conn, "users", "users", api.fetch_users)


def load_pipelines(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_dict(conn, "pipelines", "pipelines", api.fetch_pipelines)


def load_loss_reasons(conn: Connection, since_ts: int | None = None) -> LoadResult:
    return _load_dict(conn, "loss_reasons", "loss_reasons", api.fetch_loss_reasons)


# ── Суточная сверка (бэкстоп к событиям удаления) ───────────────────────────

def stale_lead_ids(raw_ids, api_ids, *,
                   max_stale_frac: float = RECONCILE_MAX_STALE_FRAC,
                   min_floor: int = RECONCILE_MIN_FLOOR) -> tuple[set[int], str | None]:
    """Кандидаты на удаление = raw − api, с ПРЕДОХРАНИТЕЛЕМ.

    Если кандидатов подозрительно много относительно окна, это почти наверняка
    неполная выгрузка API (упала на середине пагинации), а не реальное массовое
    удаление сделок. Отказываемся: возвращаем (∅, причина). Массово удалять по
    сомнительным данным нельзя — восстанавливать будет нечем.

    Чистая функция без I/O — на неё легко навесить тесты.
    """
    raw_ids, api_ids = set(raw_ids), set(api_ids)
    stale = raw_ids - api_ids
    cap = max(min_floor, int(len(raw_ids) * max_stale_frac))
    if len(stale) > cap:
        return set(), (f"кандидатов к удалению {len(stale)} > порога {cap} — пропуск "
                       f"(вероятно неполная выгрузка API, а не массовое удаление)")
    return stale, None


def reconcile_leads(conn: Connection, days: int = RECONCILE_WINDOW_DAYS, *,
                    apply: bool = True) -> LoadResult:
    """Сверить id сделок за окно с актуальной выдачей API и подмести пропущенные
    удаления/слияния (события lead_deleted иногда теряются).

    Каждый кандидат подтверждается точечным GET /leads/{id}: список API
    пагинируется по живому фиду, сделка может «проскочить» между страницами и
    ложно попасть в кандидаты. Удаляем только тех, кого API явно не отдаёт.
    apply=False → dry-run (считает и логирует, ничего не удаляет).
    """
    entity = "lead_reconcile"
    try:
        since = int(time.time()) - days * 86400
        api_ids = {lead["id"] for lead in api.fetch_leads_created_since(since)}
        raw_rows = fetch_all(
            conn,
            """
            SELECT id FROM raw.amocrm_leads
             WHERE (payload->>'created_at')::bigint >= :since
            """,
            {"since": since},
        )
        raw_ids = {r["id"] for r in raw_rows}

        candidates, reason = stale_lead_ids(raw_ids, api_ids)
        if reason:
            logger.warning("commerce/%s: %s", entity, reason)
            return LoadResult(entity, False, error=reason)

        confirmed = [lead_id for lead_id in candidates if api.lead_is_deleted(lead_id)]
        if not apply:
            logger.info("commerce/%s (dry-run): кандидатов %d, подтверждено удалённых %d",
                        entity, len(candidates), len(confirmed))
            return LoadResult(entity, True, 0)

        rows = store.delete_leads(conn, confirmed)
        return LoadResult(entity, True, rows)
    except Exception as exc:  # noqa: BLE001
        return _degrade(entity, exc, "raw.amocrm_leads без изменений")
