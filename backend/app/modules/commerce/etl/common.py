"""Общие хелперы ETL коммерции: разбор времени, JSON, сид каналов, канал из UTM."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_all

log = logging.getLogger("commerce.etl")

# Каналы привлечения (сид ETL — dim_channel ядром не сидируется).
# is_paid: платный ли трафик. Коды совпадают с api-contract.md.
CHANNELS = [
    ("meta",              "Meta Ads",             True),
    ("2gis",              "2ГИС",                 True),
    ("referral",          "Сарафан",              False),
    ("instagram_organic", "Instagram (органика)", False),
    ("other",             "Другое",               False),
]


def parse_ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def parse_date(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def seed_channels(conn: Connection) -> dict[str, int]:
    """Идемпотентно завести каналы, вернуть code → id."""
    execute(
        conn,
        """
        INSERT INTO core.dim_channel (code, title, is_paid)
        VALUES (:code, :title, :is_paid)
        ON CONFLICT (code) DO UPDATE SET title = EXCLUDED.title, is_paid = EXCLUDED.is_paid
        """,
        [{"code": c, "title": t, "is_paid": p} for c, t, p in CHANNELS],
    )
    rows = fetch_all(conn, "SELECT id, code FROM core.dim_channel")
    return {r["code"]: r["id"] for r in rows}


def channel_code_from_utm(utm: dict[str, Any] | None) -> tuple[str, bool]:
    """UTM сделки → (код канала, degraded?). degraded=True → атрибуции по UTM не было."""
    utm = utm or {}
    src = (utm.get("utm_source") or "").strip().lower()
    med = (utm.get("utm_medium") or "").strip().lower()
    if src in ("facebook", "fb", "meta"):
        return "meta", False
    if src == "instagram":
        return ("instagram_organic", False) if med == "organic" else ("meta", False)
    if src == "2gis":
        return "2gis", False
    if not src:
        # Нет UTM → мягкая деградация: считаем сарафаном (untracked), помечаем degraded.
        return "referral", True
    return "other", False
