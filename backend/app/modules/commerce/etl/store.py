"""Запись в raw.* и учёт водяных знаков в etl.sync_state.

Перенос etl/amocrm/db.py боевой системы на слой БД ядра (SQLAlchemy Core +
psycopg3 вместо psycopg2/execute_values). Батч 1000 строк: executemany в
psycopg3 конвейеризован, отдельный execute_values не нужен.

Две детали, без которых боевой ETL падал:
  • дедуп внутри батча: одна команда INSERT ... ON CONFLICT DO UPDATE не может
    дважды затронуть одну целевую строку (CardinalityViolation), а фид amoCRM
    периодически отдаёт один и тот же id на соседних страницах;
  • payload кладём через CAST(:payload AS jsonb) — psycopg3 не угадывает тип
    для строки, а передавать dict в text()-запрос нельзя.
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_val

BATCH_SIZE = 1000


def _dedup_last(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """Оставить по одному вхождению на ключ — ПОСЛЕДНЕЕ (оно свежее)."""
    by_key = {r[key]: r for r in rows}   # dict сохраняет порядок вставки
    return list(by_key.values())


def _chunks(rows: Sequence[dict], size: int = BATCH_SIZE):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def run_batched(conn: Connection, sql: str, rows: list[dict]) -> int:
    """Выполнить один и тот же INSERT для всех строк батчами по BATCH_SIZE."""
    if not rows:
        return 0
    for chunk in _chunks(rows):
        execute(conn, sql, chunk)
    return len(rows)


# ── raw: сущности с водяным знаком ──────────────────────────────────────────

_UPSERT_ENTITY = """
INSERT INTO raw.amocrm_{table} (id, updated_at, payload)
VALUES (:id, :updated_at, CAST(:payload AS jsonb))
ON CONFLICT (id) DO UPDATE
   SET updated_at = EXCLUDED.updated_at,
       payload    = EXCLUDED.payload,
       ingested_at = now()
"""

_UPSERT_DICT = """
INSERT INTO raw.amocrm_{table} (id, payload)
VALUES (:id, CAST(:payload AS jsonb))
ON CONFLICT (id) DO UPDATE
   SET payload = EXCLUDED.payload,
       ingested_at = now()
"""


def upsert_entities(conn: Connection, table: str, items: list[dict]) -> int:
    """UPSERT сущностей (leads/contacts/tasks) в raw.amocrm_<table>."""
    if not items:
        return 0
    rows = [{"id": it["id"], "updated_at": it.get("updated_at"),
             "payload": json.dumps(it, ensure_ascii=False)} for it in items]
    return run_batched(conn, _UPSERT_ENTITY.format(table=table), _dedup_last(rows, "id"))


def upsert_dictionary(conn: Connection, table: str, items: list[dict]) -> int:
    """UPSERT словарей (users/pipelines/loss_reasons) — у них нет updated_at."""
    if not items:
        return 0
    rows = [{"id": it["id"], "payload": json.dumps(it, ensure_ascii=False)} for it in items]
    return run_batched(conn, _UPSERT_DICT.format(table=table), _dedup_last(rows, "id"))


# ── raw: события ────────────────────────────────────────────────────────────

_UPSERT_STATUS_EVENTS = """
INSERT INTO raw.amocrm_stage_changes (event_id, lead_id, changed_at, payload)
VALUES (:event_id, :lead_id, :changed_at, CAST(:payload AS jsonb))
ON CONFLICT (event_id) DO UPDATE
   SET lead_id    = EXCLUDED.lead_id,
       changed_at = EXCLUDED.changed_at,
       payload    = EXCLUDED.payload,
       ingested_at = now()
"""

_UPSERT_TAG_EVENTS = """
INSERT INTO raw.amocrm_tag_events (event_id, lead_id, tag_name, added_at, payload)
VALUES (:event_id, :lead_id, :tag_name, :added_at, CAST(:payload AS jsonb))
ON CONFLICT (event_id) DO UPDATE
   SET lead_id  = EXCLUDED.lead_id,
       tag_name = EXCLUDED.tag_name,
       added_at = EXCLUDED.added_at,
       payload  = EXCLUDED.payload,
       ingested_at = now()
"""


def upsert_status_events(conn: Connection, events: list[dict]) -> int:
    if not events:
        return 0
    rows = [{"event_id": e["id"], "lead_id": e.get("entity_id"),
             "changed_at": e.get("created_at"),
             "payload": json.dumps(e, ensure_ascii=False)} for e in events]
    return run_batched(conn, _UPSERT_STATUS_EVENTS, _dedup_last(rows, "event_id"))


def upsert_tag_events(conn: Connection, events: list[dict]) -> int:
    """Событие entity_tag_added: имя тега лежит в value_after[0].tag.name."""
    if not events:
        return 0
    rows = []
    for e in events:
        value_after = e.get("value_after") or []
        tag = ((value_after[0] or {}).get("tag") or {}).get("name") if value_after else None
        rows.append({"event_id": e["id"], "lead_id": e.get("entity_id"),
                     "tag_name": tag, "added_at": e.get("created_at"),
                     "payload": json.dumps(e, ensure_ascii=False)})
    return run_batched(conn, _UPSERT_TAG_EVENTS, _dedup_last(rows, "event_id"))


def delete_leads(conn: Connection, lead_ids: list[int]) -> int:
    """Жёстко удалить сделки из raw.amocrm_leads.

    Мягкое удаление здесь было бы вредно: stg.leads полностью пересобирается из
    raw, поэтому «удалено» пришлось бы протаскивать через каждый запрос слоя
    метрик. Жёсткий DELETE в raw уносит сделку из всех витрин автоматически.
    Возвращает число реально удалённых строк.
    """
    ids = sorted({int(i) for i in lead_ids})
    if not ids:
        return 0
    before = fetch_val(conn, "SELECT count(*) FROM raw.amocrm_leads WHERE id = ANY(:ids)",
                       {"ids": ids})
    execute(conn, "DELETE FROM raw.amocrm_leads WHERE id = ANY(:ids)", {"ids": ids})
    return int(before or 0)


# ── Водяные знаки ───────────────────────────────────────────────────────────

def get_watermark(conn: Connection, entity: str) -> int | None:
    """Водяной знак сущности в unix-секундах (None — сущность ещё не синкали)."""
    return fetch_val(
        conn,
        """
        SELECT EXTRACT(EPOCH FROM last_watermark_ts)::bigint
          FROM etl.sync_state
         WHERE entity = :entity
        """,
        {"entity": entity},
    )


def save_state(conn: Connection, entity: str, *, status: str,
               watermark_ts: int | None = None, rows: int = 0,
               error: str | None = None, sla_minutes: int = 90) -> None:
    """Записать итог прогона сущности.

    Водяной знак сохраняется через COALESCE: пустой инкремент (ничего не
    изменилось) не должен обнулять знак и заставлять следующий прогон тянуть
    всё заново.
    """
    execute(
        conn,
        """
        INSERT INTO etl.sync_state (entity, last_watermark_ts, last_run_at,
                                    last_run_status, rows_added, error, sla_minutes)
        VALUES (:entity,
                -- Приведение обязательно: у нетипизированного NULL Postgres не
                -- может вывести тип параметра (AmbiguousParameter), а водяного
                -- знака при первом/упавшем прогоне как раз нет.
                to_timestamp(CAST(:wm AS double precision)),
                now(), :status, :rows, :error, :sla)
        ON CONFLICT (entity) DO UPDATE
           SET last_watermark_ts = COALESCE(EXCLUDED.last_watermark_ts,
                                            etl.sync_state.last_watermark_ts),
               last_run_at     = now(),
               last_run_status = EXCLUDED.last_run_status,
               rows_added      = EXCLUDED.rows_added,
               error           = EXCLUDED.error,
               sla_minutes     = EXCLUDED.sla_minutes
        """,
        {"entity": entity, "wm": watermark_ts, "status": status,
         "rows": rows, "error": error, "sla": sla_minutes},
    )


def last_success_at(conn: Connection) -> Any:
    """Время самого свежего успешного прогона — футер «Данные на ЧЧ:ММ»."""
    return fetch_val(
        conn,
        "SELECT max(last_run_at) FROM etl.sync_state WHERE last_run_status = 'success'",
    )
