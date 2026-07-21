"""Meta Ads → raw.meta_insight → core.dim_campaign + core.fct_ad_spend (расход, CAC).

Meta не даёт данных по человеку → атрибуция на уровне КАМПАНИИ; связь со сделками —
через utm_campaign (см. amocrm.py::_resolve_campaign)."""
from __future__ import annotations

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_all
from app.modules.commerce.etl.client import MetaClient, get_meta_client
from app.modules.commerce.etl.common import json_dumps, parse_date, seed_channels


def load_and_transform(conn: Connection, run_id: int, client: MetaClient | None = None) -> int:
    client = client or get_meta_client()
    insights = client.list_insights()

    _land_raw(conn, insights, run_id)

    channel_map = seed_channels(conn)
    meta_channel_id = channel_map["meta"]

    # Кампании (уникальные) — заводим/обновляем в dim_campaign.
    campaigns = {ins["campaign_id"]: ins for ins in insights}
    if campaigns:
        execute(
            conn,
            """
            INSERT INTO core.dim_campaign (channel_id, external_id, name, utm_campaign)
            VALUES (:channel, :external, :name, :utm)
            ON CONFLICT (channel_id, external_id) DO UPDATE
              SET name = EXCLUDED.name, utm_campaign = EXCLUDED.utm_campaign
            """,
            [
                {"channel": meta_channel_id, "external": cid,
                 "name": ins.get("campaign_name"), "utm": ins.get("utm_campaign")}
                for cid, ins in campaigns.items()
            ],
        )
    camp_map = {
        r["external_id"]: r["id"]
        for r in fetch_all(
            conn, "SELECT id, external_id FROM core.dim_campaign WHERE channel_id = :c",
            {"c": meta_channel_id},
        )
    }

    if insights:
        execute(
            conn,
            """
            INSERT INTO core.fct_ad_spend
              (campaign_id, date_day, spend, impressions, clicks, leads)
            VALUES (:campaign, :day, :spend, :impr, :clicks, :leads)
            ON CONFLICT (campaign_id, date_day) DO UPDATE SET
              spend = EXCLUDED.spend, impressions = EXCLUDED.impressions,
              clicks = EXCLUDED.clicks, leads = EXCLUDED.leads
            """,
            [
                {"campaign": camp_map.get(ins["campaign_id"]), "day": parse_date(ins["date"]),
                 "spend": ins.get("spend", 0), "impr": ins.get("impressions", 0),
                 "clicks": ins.get("clicks", 0), "leads": ins.get("leads", 0)}
                for ins in insights
            ],
        )
    return len(insights)


def _land_raw(conn: Connection, insights: list[dict], run_id: int) -> None:
    execute(
        conn,
        """
        INSERT INTO raw.meta_insight (campaign_id, date_day, payload, sync_run_id)
        VALUES (:cid, :day, CAST(:payload AS jsonb), :run_id)
        ON CONFLICT (campaign_id, date_day) DO UPDATE
          SET payload = EXCLUDED.payload, loaded_at = now(), sync_run_id = EXCLUDED.sync_run_id
        """,
        [{"cid": ins["campaign_id"], "day": parse_date(ins["date"]),
          "payload": json_dumps(ins), "run_id": run_id} for ins in insights],
    )
