"""Wazzup → raw.wazzup_message → core.fct_message (скорость ответа, вовлечённость).

Связывание сообщения с контактом — по телефону (E.164). Ответственный на
исходящем → dim_manager (по amocrm_id)."""
from __future__ import annotations

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_all, fetch_val
from app.core.phone import normalize_phone_kz
from app.modules.commerce.etl.client import WazzupClient, get_wazzup_client
from app.modules.commerce.etl.common import json_dumps, log, parse_ts


def load_and_transform(conn: Connection, run_id: int, client: WazzupClient | None = None) -> int:
    client = client or get_wazzup_client()
    messages = client.list_messages()

    _land_raw(conn, messages, run_id)

    mgr_map = {
        r["amocrm_id"]: r["id"]
        for r in fetch_all(conn, "SELECT id, amocrm_id FROM core.dim_manager")
        if r["amocrm_id"] is not None
    }

    for m in messages:
        phone = normalize_phone_kz(m.get("phone"))
        if not phone:
            log.warning("wazzup %s: не распознан телефон '%s' — пропуск", m.get("id"), m.get("phone"))
            continue
        contact_id = _get_or_create_contact(conn, phone)
        manager_id = mgr_map.get(m.get("manager_id")) if m.get("manager_id") else None

        execute(
            conn,
            """
            INSERT INTO core.fct_message
              (external_id, contact_id, manager_id, direction, sent_at, body)
            VALUES (:eid, :contact, :manager, :direction, :sent_at, :body)
            ON CONFLICT (external_id) DO UPDATE SET
              contact_id = EXCLUDED.contact_id, manager_id = EXCLUDED.manager_id,
              direction = EXCLUDED.direction, sent_at = EXCLUDED.sent_at, body = EXCLUDED.body
            """,
            {
                "eid": m["id"], "contact": contact_id, "manager": manager_id,
                "direction": m["direction"], "sent_at": parse_ts(m["at"]), "body": m.get("text"),
            },
        )
    return len(messages)


def _land_raw(conn: Connection, messages: list[dict], run_id: int) -> None:
    execute(
        conn,
        """
        INSERT INTO raw.wazzup_message (external_id, payload, sync_run_id)
        VALUES (:eid, CAST(:payload AS jsonb), :run_id)
        ON CONFLICT (external_id) DO UPDATE
          SET payload = EXCLUDED.payload, loaded_at = now(), sync_run_id = EXCLUDED.sync_run_id
        """,
        [{"eid": m["id"], "payload": json_dumps(m), "run_id": run_id} for m in messages],
    )


def _get_or_create_contact(conn: Connection, phone: str) -> int:
    """Контакт по телефону; если из Wazzup пришёл незнакомый номер — заводим минимальный."""
    return fetch_val(
        conn,
        """
        INSERT INTO core.dim_contact (phone_normalized)
        VALUES (:phone)
        ON CONFLICT (phone_normalized) DO UPDATE SET updated_at = now()
        RETURNING id
        """,
        {"phone": phone},
    )
