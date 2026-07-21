"""AmoCRM → raw.amocrm_* → core (сделки, стадии, менеджеры, контакты, каналы, ученики).

Ключ связывания — телефон (E.164) → core.dim_contact. Стадии заводятся ДАННЫМИ
(из воронки AmoCRM), не хардкодом. Победные сделки минимально порождают
dim_student (status='enrolled'), чтобы ядро считало occupancy.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_all, fetch_one, fetch_val
from app.core.phone import normalize_phone_kz
from app.modules.commerce.etl.client import AmoCRMClient, get_amocrm_client
from app.modules.commerce.etl.common import (
    channel_code_from_utm,
    json_dumps,
    log,
    parse_ts,
    seed_channels,
)


def load_and_transform(conn: Connection, run_id: int, client: AmoCRMClient | None = None) -> int:
    client = client or get_amocrm_client()
    statuses = client.list_statuses()
    managers = client.list_managers()
    contacts = client.list_contacts()
    deals = client.list_deals()

    _land_raw(conn, contacts, deals, run_id)

    channel_map = seed_channels(conn)
    stage_map = _upsert_stages(conn, statuses)      # amocrm_id -> {id,is_won,is_lost}
    mgr_map = _upsert_managers(conn, managers)      # amocrm_id -> manager id
    contact_map = _upsert_contacts(conn, contacts)  # amocrm ext id (str) -> contact id

    deal_id_map = _upsert_deals(conn, deals, channel_map, stage_map, mgr_map, contact_map)
    _rebuild_stage_changes(conn, deals, deal_id_map, stage_map)
    _enroll_won_students(conn, deals, deal_id_map, contact_map)

    return len(deals) + len(contacts)


# ── raw landing ──────────────────────────────────────────────────────────────

def _land_raw(conn: Connection, contacts: list[dict], deals: list[dict], run_id: int) -> None:
    execute(
        conn,
        """
        INSERT INTO raw.amocrm_contact (external_id, payload, sync_run_id)
        VALUES (:eid, CAST(:payload AS jsonb), :run_id)
        ON CONFLICT (external_id) DO UPDATE
          SET payload = EXCLUDED.payload, loaded_at = now(), sync_run_id = EXCLUDED.sync_run_id
        """,
        [{"eid": c["id"], "payload": json_dumps(c), "run_id": run_id} for c in contacts],
    )
    execute(
        conn,
        """
        INSERT INTO raw.amocrm_deal (external_id, payload, sync_run_id)
        VALUES (:eid, CAST(:payload AS jsonb), :run_id)
        ON CONFLICT (external_id) DO UPDATE
          SET payload = EXCLUDED.payload, loaded_at = now(), sync_run_id = EXCLUDED.sync_run_id
        """,
        [{"eid": d["id"], "payload": json_dumps(d), "run_id": run_id} for d in deals],
    )


# ── dimensions ───────────────────────────────────────────────────────────────

def _upsert_stages(conn: Connection, statuses: list[dict]) -> dict[int, dict[str, Any]]:
    if statuses:
        execute(
            conn,
            """
            INSERT INTO core.dim_stage (amocrm_id, name, sort_order, is_won, is_lost)
            VALUES (:aid, :name, :sort, :won, :lost)
            ON CONFLICT (amocrm_id) DO UPDATE
              SET name = EXCLUDED.name, sort_order = EXCLUDED.sort_order,
                  is_won = EXCLUDED.is_won, is_lost = EXCLUDED.is_lost
            """,
            [
                {"aid": s["id"], "name": s["name"], "sort": s.get("sort", 0),
                 "won": s.get("is_won", False), "lost": s.get("is_lost", False)}
                for s in statuses
            ],
        )
    rows = fetch_all(conn, "SELECT id, amocrm_id, is_won, is_lost FROM core.dim_stage")
    return {r["amocrm_id"]: r for r in rows if r["amocrm_id"] is not None}


def _upsert_managers(conn: Connection, managers: list[dict]) -> dict[int, int]:
    if managers:
        execute(
            conn,
            """
            INSERT INTO core.dim_manager (amocrm_id, full_name, is_active)
            VALUES (:aid, :name, :active)
            ON CONFLICT (amocrm_id) DO UPDATE
              SET full_name = EXCLUDED.full_name, is_active = EXCLUDED.is_active
            """,
            [{"aid": m["id"], "name": m["name"], "active": m.get("is_active", True)} for m in managers],
        )
    rows = fetch_all(conn, "SELECT id, amocrm_id FROM core.dim_manager")
    return {r["amocrm_id"]: r["id"] for r in rows if r["amocrm_id"] is not None}


def _upsert_contacts(conn: Connection, contacts: list[dict]) -> dict[str, int]:
    """Entity-resolution: телефон (E.164) — ключ. Нет телефона → дедуп по
    contact_external_id. Возвращает amocrm ext id (str) → contact_id."""
    mapping: dict[str, int] = {}
    for c in contacts:
        ext_id = str(c["id"])
        phone = normalize_phone_kz(c.get("phone"))
        name = c.get("name")
        email = c.get("email")

        if phone:
            contact_id = fetch_val(
                conn,
                """
                INSERT INTO core.dim_contact (phone_normalized, full_name, email)
                VALUES (:phone, :name, :email)
                ON CONFLICT (phone_normalized) DO UPDATE
                  SET full_name = EXCLUDED.full_name,
                      email = COALESCE(EXCLUDED.email, core.dim_contact.email),
                      updated_at = now()
                RETURNING id
                """,
                {"phone": phone, "name": name, "email": email},
            )
        else:
            existing = fetch_val(
                conn,
                "SELECT contact_id FROM core.contact_external_id WHERE source='amocrm' AND external_id=:e",
                {"e": ext_id},
            )
            if existing is not None:
                contact_id = existing
                execute(conn, "UPDATE core.dim_contact SET full_name=:n, updated_at=now() WHERE id=:id",
                        {"n": name, "id": contact_id})
            else:
                contact_id = fetch_val(
                    conn,
                    "INSERT INTO core.dim_contact (full_name, email) VALUES (:n, :e) RETURNING id",
                    {"n": name, "e": email},
                )

        execute(
            conn,
            """
            INSERT INTO core.contact_external_id (source, external_id, contact_id)
            VALUES ('amocrm', :e, :cid)
            ON CONFLICT (source, external_id) DO UPDATE SET contact_id = EXCLUDED.contact_id
            """,
            {"e": ext_id, "cid": contact_id},
        )
        mapping[ext_id] = contact_id
    return mapping


# ── facts ────────────────────────────────────────────────────────────────────

def _resolve_campaign(conn: Connection, utm_campaign: str | None, channel_id: int | None) -> int | None:
    """Атрибуция сделки к кампании через UTM. Кампании заводит meta.py; если ещё
    не завелись (meta-джоб не прогонялся) → None (мягкая деградация)."""
    if not utm_campaign:
        return None
    return fetch_val(
        conn,
        "SELECT id FROM core.dim_campaign WHERE utm_campaign = :uc ORDER BY id LIMIT 1",
        {"uc": utm_campaign},
    )


def _upsert_deals(conn, deals, channel_map, stage_map, mgr_map, contact_map) -> dict[int, int]:
    for d in deals:
        code, degraded = channel_code_from_utm(d.get("utm"))
        if degraded:
            log.warning("deal %s: нет UTM → канал '%s' (деградация атрибуции)", d["id"], code)
        channel_id = channel_map.get(code)
        stage = stage_map.get(d["status_id"], {})
        status = "won" if stage.get("is_won") else "lost" if stage.get("is_lost") else "open"
        history = d.get("history") or []
        closed_at = parse_ts(history[-1]["at"]) if status in ("won", "lost") and history else None
        utm = d.get("utm") or {}
        campaign_id = _resolve_campaign(conn, utm.get("utm_campaign"), channel_id) if code == "meta" else None

        execute(
            conn,
            """
            INSERT INTO core.fct_deal
              (amocrm_id, contact_id, manager_id, channel_id, campaign_id, stage_id,
               status, amount, loss_reason, created_at, closed_at)
            VALUES
              (:aid, :contact, :manager, :channel, :campaign, :stage,
               :status, :amount, :loss, :created, :closed)
            ON CONFLICT (amocrm_id) DO UPDATE SET
              contact_id = EXCLUDED.contact_id, manager_id = EXCLUDED.manager_id,
              channel_id = EXCLUDED.channel_id, campaign_id = EXCLUDED.campaign_id,
              stage_id = EXCLUDED.stage_id, status = EXCLUDED.status, amount = EXCLUDED.amount,
              loss_reason = EXCLUDED.loss_reason, created_at = EXCLUDED.created_at,
              closed_at = EXCLUDED.closed_at, updated_at = now()
            """,
            {
                "aid": d["id"], "contact": contact_map.get(str(d["contact_id"])),
                "manager": mgr_map.get(d.get("responsible_user_id")), "channel": channel_id,
                "campaign": campaign_id, "stage": stage.get("id"), "status": status,
                "amount": d.get("price", 0), "loss": d.get("loss_reason"),
                "created": parse_ts(d["created_at"]), "closed": closed_at,
            },
        )
    rows = fetch_all(conn, "SELECT id, amocrm_id FROM core.fct_deal")
    return {r["amocrm_id"]: r["id"] for r in rows}


def _rebuild_stage_changes(conn, deals, deal_id_map, stage_map) -> None:
    """Идемпотентно: переходы пересобираются целиком (нет естественного ключа)."""
    deal_ids = [deal_id_map[d["id"]] for d in deals if d["id"] in deal_id_map]
    if deal_ids:
        execute(conn, "DELETE FROM core.fct_stage_change WHERE deal_id = ANY(:ids)", {"ids": deal_ids})
    rows: list[dict] = []
    for d in deals:
        deal_id = deal_id_map.get(d["id"])
        history = d.get("history") or []
        prev_stage: int | None = None
        for h in history:
            to_stage = stage_map.get(h["status_id"], {}).get("id")
            rows.append({"deal": deal_id, "from": prev_stage, "to": to_stage, "at": parse_ts(h["at"])})
            prev_stage = to_stage
    if rows:
        execute(
            conn,
            """
            INSERT INTO core.fct_stage_change (deal_id, from_stage_id, to_stage_id, changed_at)
            VALUES (:deal, :from, :to, :at)
            """,
            rows,
        )


def _enroll_won_students(conn, deals, deal_id_map, contact_map) -> None:
    """Победная сделка → dim_student(enrolled). Идемпотентно через fct_deal.student_id."""
    for d in deals:
        enroll = d.get("enroll")
        deal_id = deal_id_map.get(d["id"])
        if not enroll or deal_id is None:
            continue
        cls = fetch_one(
            conn,
            """
            SELECT id, academic_year FROM core.dim_class
            WHERE grade = :g AND stream = :s
            ORDER BY academic_year DESC LIMIT 1
            """,
            {"g": enroll["grade"], "s": enroll["stream"]},
        )
        if cls is None:
            log.warning("deal %s: класс %s/%s не найден — ученик не заведён",
                        d["id"], enroll["grade"], enroll["stream"])
            continue
        contact_id = contact_map.get(str(d["contact_id"]))
        name = fetch_val(conn, "SELECT full_name FROM core.dim_contact WHERE id = :id", {"id": contact_id})
        student_id = fetch_val(conn, "SELECT student_id FROM core.fct_deal WHERE id = :id", {"id": deal_id})
        created = parse_ts(d.get("created_at"))
        enrolled_at = created.date() if created else None

        if student_id is None:
            student_id = fetch_val(
                conn,
                """
                INSERT INTO core.dim_student
                  (full_name, parent_contact_id, class_id, academic_year, status, enrolled_at)
                VALUES (:name, :contact, :class, :ay, 'enrolled', :enrolled_at)
                RETURNING id
                """,
                {"name": name, "contact": contact_id, "class": cls["id"],
                 "ay": cls["academic_year"], "enrolled_at": enrolled_at},
            )
            execute(conn, "UPDATE core.fct_deal SET student_id = :sid WHERE id = :id",
                    {"sid": student_id, "id": deal_id})
        else:
            execute(
                conn,
                """
                UPDATE core.dim_student
                SET class_id = :class, academic_year = :ay, status = 'enrolled', full_name = :name
                WHERE id = :sid
                """,
                {"class": cls["id"], "ay": cls["academic_year"], "name": name, "sid": student_id},
            )
