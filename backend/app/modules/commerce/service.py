"""Агрегации коммерции — чистые `(conn, period) -> dict/list`, role-agnostic.

Переиспользуются эндпоинтами и дашбордом. Маскирование PII здесь НЕ делаем —
телефоны отдаём как есть, роутер маскирует по роли (решение №5). Формы — по
api-contract.md v1.1.

Дашборд-хуки (имена — под getattr в core/dashboard.py): dashboard_kpis,
dashboard_funnel, dashboard_alerts. Ядро само режет их по роли.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import fetch_all, fetch_one, fetch_val
from app.core.schemas import Period
from app.modules.commerce import queries as q
from app.modules.commerce.config import commerce_settings


def _p(period: Period) -> dict[str, Any]:
    return {"date_from": period.date_from, "date_to": period.date_to}


def _pct(part: float, whole: float) -> float:
    """Доля в процентах, 1 знак. whole=0 → 0.0."""
    return round(part / whole * 100, 1) if whole else 0.0


def _pct_int(part: float, whole: float) -> int:
    return round(part / whole * 100) if whole else 0


def _prev_period(period: Period) -> dict[str, Any]:
    length = (period.date_to - period.date_from).days + 1
    prev_to = period.date_from - timedelta(days=1)
    prev_from = prev_to - timedelta(days=length - 1)
    return {"date_from": prev_from, "date_to": prev_to}


def _delta_pct(cur: int, prev: int) -> float:
    if prev == 0:
        return 0.0 if cur == 0 else 100.0
    return round((cur - prev) / prev * 100, 1)


# ── funnel ───────────────────────────────────────────────────────────────────

def _funnel_stages(conn: Connection, period: Period, *, with_days: bool) -> list[dict[str, Any]]:
    reached = fetch_all(conn, q.FUNNEL_REACHED, _p(period))
    avg_days = {r["to_stage_id"]: r["avg_days"] for r in fetch_all(conn, q.FUNNEL_AVG_DAYS, _p(period))}

    stages: list[dict[str, Any]] = []
    prev_count: int | None = None
    for r in reached:
        if r["is_lost"]:  # проигрышную стадию в воронке не показываем
            continue
        count = int(r["reached"] or 0)
        conv = 100 if prev_count is None else _pct_int(count, prev_count)
        item: dict[str, Any] = {"stage": r["name"], "count": count, "conv_pct": conv}
        if with_days:
            d = avg_days.get(r["id"])
            item["avg_days_in_stage"] = round(float(d), 1) if d is not None else 0
        stages.append(item)
        prev_count = count
    return stages


def funnel(conn: Connection, period: Period) -> dict[str, Any]:
    return {"stages": _funnel_stages(conn, period, with_days=True)}


# ── channels ─────────────────────────────────────────────────────────────────

def _verdict(is_paid: bool, spend: int, contracts: int, cac: int) -> str:
    if not is_paid or spend == 0:
        return "free"
    if contracts == 0:  # потратили деньги, но 0 договоров → CAC бесконечен, не «дёшево»
        return "expensive"
    if cac > commerce_settings.commerce_cac_expensive_kzt:
        return "expensive"
    return "effective"


def channels(conn: Connection, period: Period) -> dict[str, Any]:
    rows = fetch_all(conn, q.CHANNELS_DEALS, _p(period))
    spend_by_ch = {r["channel_id"]: int(r["spend"] or 0)
                   for r in fetch_all(conn, q.CHANNELS_SPEND, _p(period))}
    result = []
    for r in rows:
        leads, contracts = int(r["leads"] or 0), int(r["contracts"] or 0)
        spend = spend_by_ch.get(r["id"], 0)
        if leads == 0 and spend == 0:  # пустые каналы не показываем
            continue
        cac = round(spend / contracts) if contracts else 0
        result.append({
            "code": r["code"], "title": r["title"],
            "leads": leads, "contracts": contracts,
            "conversion_pct": _pct(contracts, leads),
            "spend": spend, "cac": cac,
            "verdict": _verdict(r["is_paid"], spend, contracts, cac),
        })
    return {"channels": result}


# ── loss reasons ─────────────────────────────────────────────────────────────

def loss_reasons(conn: Connection, period: Period) -> dict[str, Any]:
    rows = fetch_all(conn, q.LOSS_REASONS, _p(period))
    total = sum(int(r["count"]) for r in rows)
    return {"reasons": [
        {"reason": r["reason"], "count": int(r["count"]), "pct": _pct_int(int(r["count"]), total)}
        for r in rows
    ]}


# ── response time (shared by managers + response_time) ───────────────────────

def _response_rows(conn: Connection, period: Period) -> list[dict[str, Any]]:
    return fetch_all(conn, q.FIRST_RESPONSE, _p(period))


def _avg_response_by_manager(rows: list[dict[str, Any]]) -> dict[int, int]:
    agg: dict[int, list[float]] = {}
    for r in rows:
        mid = r["manager_id"]
        if mid is None:
            continue
        agg.setdefault(mid, []).append(float(r["minutes"]))
    return {mid: round(sum(v) / len(v)) for mid, v in agg.items()}


# ── managers ─────────────────────────────────────────────────────────────────

def managers(conn: Connection, period: Period) -> dict[str, Any]:
    rows = fetch_all(conn, q.MANAGERS_DEALS, _p(period))
    resp = _avg_response_by_manager(_response_rows(conn, period))
    result = []
    for r in rows:
        deals = int(r["deals"] or 0)
        if deals == 0:
            continue
        won = int(r["won"] or 0)
        result.append({
            "name": r["full_name"], "deals": deals, "won": won,
            "conversion_pct": _pct(won, deals),
            # 0 = нет измеренного времени ответа (у менеджера есть сделки, но нет
            # первого ответа в Wazzup за период). Контракт ждёт int, не null.
            "avg_response_min": resp.get(r["id"], 0),
        })
    return {"managers": result}


# ── response time endpoint ───────────────────────────────────────────────────

def response_time(conn: Connection, period: Period) -> dict[str, Any]:
    """worst[].contact — СЫРОЙ телефон; роутер маскирует по роли."""
    rows = _response_rows(conn, period)  # already ordered by minutes desc
    minutes = [float(r["minutes"]) for r in rows]
    names = {m["id"]: m["full_name"] for m in fetch_all(conn, q.MANAGER_NAMES)}

    by_manager = [
        {"name": names.get(mid, "—"), "avg_min": avg}
        for mid, avg in _avg_response_by_manager(rows).items()
    ]
    return {
        "avg_first_response_min": round(sum(minutes) / len(minutes)) if minutes else 0,
        "worst": [{"contact": r["phone"], "minutes": round(float(r["minutes"]))} for r in rows[:3]],
        "by_manager": by_manager,
    }


# ── dashboard contributors (имена — под getattr в core/dashboard.py) ─────────

def dashboard_kpis(conn: Connection, period: Period) -> dict[str, Any]:
    cur = int(fetch_val(conn, q.DEALS_COUNT_RANGE, _p(period)) or 0)
    prev = int(fetch_val(conn, q.DEALS_COUNT_RANGE, _prev_period(period)) or 0)
    conv = fetch_one(conn, q.CONVERSION, _p(period)) or {"leads": 0, "won": 0}
    ad = fetch_one(conn, q.AD_SPEND_TOTAL, _p(period)) or {"spend": 0, "paid_contracts": 0}
    spend = int(ad["spend"] or 0)
    paid_contracts = int(ad["paid_contracts"] or 0)
    return {
        "new_leads": {"count": cur, "delta_pct": _delta_pct(cur, prev)},
        "conversion": {"lead_to_contract_pct": _pct(int(conv["won"] or 0), int(conv["leads"] or 0))},
        "ad_spend": {"amount": spend, "cac": round(spend / paid_contracts) if paid_contracts else 0},
    }


def dashboard_funnel(conn: Connection, period: Period) -> list[dict[str, Any]]:
    return _funnel_stages(conn, period, with_days=False)


def dashboard_alerts(conn: Connection, period: Period) -> list[dict[str, Any]]:
    hours = commerce_settings.commerce_cold_lead_hours
    n = int(fetch_val(conn, q.COLD_LEADS_COUNT, {"hours": hours}) or 0)
    if n == 0:
        return []
    return [{
        "type": "cold_lead", "severity": "medium",
        "title": f"{n} лидов без ответа > {hours}ч", "count": n,
    }]
