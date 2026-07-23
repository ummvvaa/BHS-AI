"""Слой метрик коммерции — чистые `(conn, period) -> dict`, role-agnostic.

Переиспользуется и ручками /api/commerce/*, и хуками дашборда: одна формула —
одно место, поэтому дашборд не может разойтись с разделом. Маскирование PII
здесь НЕ делается: телефоны отдаются как есть, роутер маскирует по роли
(решение №5).

Формы ответов — по api-contract.md. Там, где семантика богаче контракта v1.1,
поля ДОБАВЛЯЮТСЯ (существующие не меняются) и фиксируются в v1.3:
  • две базы расчёта: контракт знал одну цифру конверсии, здесь есть и когортная,
    и закрытая — это разные вопросы бизнеса, сводить их в одну нельзя;
  • разнесение расхода Meta: рядом с каналами отдаётся блок invariant, где видно
    нераспределённый остаток. Без него «Σ по каналам» молча не сходилась бы с
    выпиской рекламного кабинета;
  • честные NULL: нет курса ₸ — spend/cac = null и fx_note, а не выдуманное число.

Дашборд-хуки (их имена ищет getattr в core/dashboard.py): dashboard_kpis,
dashboard_funnel, dashboard_alerts.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Connection

from app.core.db import fetch_all, fetch_one, fetch_val
from app.core.schemas import Period, iso_z
from app.modules.commerce import queries as q
from app.modules.commerce.config import commerce_settings

FX_NOTE = "Курс ₸ недоступен за часть периода — расход показан только в USD"


def _period_params(period: Period) -> dict[str, Any]:
    return {"date_from": period.date_from, "date_to": period.date_to}


def _pct(numerator: float | int, denominator: float | int) -> float:
    """Процент с одним знаком. Нулевой знаменатель → 0.0, а не деление на ноль."""
    return round(100.0 * numerator / denominator, 1) if denominator else 0.0


def _div(numerator: float | None, denominator: float | int | None) -> float | None:
    """Деление, дающее None при отсутствующем значении или нулевом знаменателе.

    Именно None, а не 0: «мы не знаем CAC» и «CAC равен нулю» — разные ответы,
    и на дашборде их нельзя показывать одинаково.
    """
    if numerator is None or not denominator:
        return None
    return round(numerator / denominator, 2)


# ── Воронка ─────────────────────────────────────────────────────────────────

def funnel(conn: Connection, period: Period) -> dict[str, Any]:
    """Этапы главной воронки за период.

    `count` — сколько сделок ВОШЛО в этап за период (не сколько стоит сейчас).
    `conv_pct` — доля от первого этапа. Значение может расти к концу воронки:
    это не ошибка, часть сделок заводят сразу в середине.
    """
    rows = fetch_all(conn, q.FUNNEL, _period_params(period))
    # База конверсии — первый НЕПУСТОЙ этап по порядку воронки, а не буквально
    # первый. В боевой воронке начальный статус («Неразобранное») пустует: заявки
    # падают сразу в «Новую заявку». Деление на него обнуляло бы всю воронку.
    base = next((row["entered"] for row in rows if row["entered"]), 0)

    stages = [
        {
            "stage": row["stage"],
            "count": int(row["entered"]),
            "conv_pct": _pct(row["entered"], base),
            "avg_days_in_stage": float(row["avg_days_in_stage"] or 0.0),
            # Дополнения v1.3: текущий срез и признаки успеха/отказа — фронту
            # нужны, чтобы подсветить итоговые этапы.
            "current_count": int(row["current_count"]),
            "is_won": bool(row["is_won"]),
            "is_lost": bool(row["is_lost"]),
        }
        for row in rows
    ]
    return {"stages": stages, "basis": "entered", "period": period.as_contract()}


# ── Каналы ──────────────────────────────────────────────────────────────────

def _spend_by_channel(conn: Connection, period: Period) -> dict[str, Any]:
    """Расход Meta, разнесённый по каналам, плюс проверка инварианта.

    Возвращает разнесённые суммы, авторитетный итог кабинета и остаток, который
    ни под одно правило не подошёл. Остаток показывается, а не размазывается:
    молча распределённые деньги — это выдуманный CAC.
    """
    total = fetch_one(conn, q.SPEND_TOTAL, _period_params(period)) or {}
    split = fetch_one(conn, q.SPEND_SPLIT, _period_params(period)) or {}
    by_channel = fetch_all(conn, q.SPEND_BY_CHANNEL, _period_params(period))

    # За период нет НИ ОДНОГО дня выгрузки Meta → расход неизвестен, и это не
    # то же самое, что «расход равен нулю». Ноль здесь читался бы как «реклама
    # не крутилась», а CAC получился бы 0 ₸ — самое опасное из возможных чисел.
    has_data = int(total.get("days") or 0) > 0
    missing_fx = bool(split.get("any_missing_fx")) or any(
        row["any_missing_fx"] for row in by_channel
    )

    allocated_usd = sum(row["spend_usd"] or 0.0 for row in by_channel)
    # Базой для CAC/ROAS служит ШКОЛЬНЫЙ расход, а не итог кабинетов: в одном
    # кабинете рядом крутится лагерь.
    total_usd = (split.get("school_usd") or 0.0) if has_data else None
    total_kzt = None if (missing_fx or not has_data) else (split.get("school_kzt") or 0.0)

    spend_map: dict[str, dict[str, Any]] = {}
    for row in by_channel:
        spend_map[row["channel_code"]] = {
            "spend_usd": round(row["spend_usd"] or 0.0, 2),
            "spend_kzt": None if missing_fx else round(row["spend_kzt"] or 0.0, 2),
        }

    allocated_kzt = (None if missing_fx
                     else round(sum(v["spend_kzt"] or 0.0 for v in spend_map.values()), 2))

    if not has_data:
        note = "Нет данных Meta Ads за период — расход и CAC неизвестны"
    elif missing_fx:
        note = FX_NOTE
    else:
        note = None

    return {
        "has_data": has_data,
        "by_channel": spend_map,
        "invariant": {
            # Школьный расход — база CAC/ROAS.
            "total_usd": None if total_usd is None else round(total_usd, 2),
            "total_kzt": None if total_kzt is None else round(total_kzt, 2),
            "allocated_usd": round(allocated_usd, 2) if has_data else None,
            "allocated_kzt": allocated_kzt if has_data else None,
            # Остаток = школьный расход − разнесённое по каналам. Растёт →
            # правила разнесения отстали от нейминга кампаний в Meta.
            "unallocated_usd": (None if total_usd is None
                                else round(total_usd - allocated_usd, 2)),
            "unallocated_kzt": (None if total_kzt is None or allocated_kzt is None
                                else round(total_kzt - allocated_kzt, 2)),
            # Что осталось за пределами школьного расхода. Показывается, а не
            # выбрасывается: иначе дашборд не сойдётся с выпиской кабинета.
            "camp_usd": round(split.get("camp_usd") or 0.0, 2) if has_data else None,
            "unclassified_usd": (round(split.get("unclassified_usd") or 0.0, 2)
                                 if has_data else None),
            "account_total_usd": (round(total.get("spend_usd") or 0.0, 2)
                                  if has_data else None),
            # Расхождение ad-level против итога кабинета: Meta округляет и
            # доуточняет разрезы независимо. Заметная разница = повод не верить
            # разнесению, поэтому её видно, а не сглажено.
            "reconciliation_diff_usd": (
                None if not has_data
                else round((total.get("spend_usd") or 0.0)
                           - (split.get("ad_total_usd") or 0.0), 2)),
            "impressions": int(total.get("impressions") or 0),
            "clicks": int(total.get("clicks") or 0),
        },
        "fx_note": note,
    }


def _verdict(spend_kzt: float | None, cac: float | None, contracts: int) -> str:
    """Оценка канала для дашборда.

    Вердикт зависит от ФАКТА расхода, а не от пометки «платный» в справочнике:
    после перехода на разнесение по назначению группы объявлений расход может
    прийти на любой канал (так и вскрылось, что Instagram Direct давно платный).

    'no_data' — расход неизвестен (нет курса или нет выгрузки). Показывать это
    как 'free' было бы прямой ложью.
    """
    if spend_kzt is None:
        return "no_data"
    if spend_kzt == 0:
        return "free"
    if not contracts:
        # Деньги потрачены, договоров нет — CAC не посчитать, но это точно не
        # «эффективно»: худший из возможных результатов, а не отсутствие данных.
        return "expensive"
    if cac is None:
        return "no_data"
    return "expensive" if cac > commerce_settings.commerce_cac_expensive_kzt else "effective"


def channels(conn: Connection, period: Period) -> dict[str, Any]:
    """Каналы привлечения за период.

    База — КОГОРТА созданных в периоде сделок: только так лиды и продажи
    соотносятся с расходом этого же периода. Закрытая база отдаётся отдельными
    полями (deals_closed / deals_won_closed / revenue_closed).
    """
    cohort = {row["code"]: row for row in fetch_all(conn, q.CHANNELS_COHORT,
                                                    _period_params(period))}
    closed = {row["code"]: row for row in fetch_all(conn, q.CHANNELS_CLOSED,
                                                    _period_params(period))}
    spend = _spend_by_channel(conn, period)

    catalog = fetch_all(
        conn,
        "SELECT code, title, is_paid, sort FROM commerce.channels ORDER BY sort, code",
    )

    result = []
    for channel in catalog:
        code = channel["code"]
        row = cohort.get(code, {})
        closed_row = closed.get(code, {})
        channel_spend = spend["by_channel"].get(code, {})

        leads = int(row.get("leads") or 0)
        contracts = int(row.get("contracts") or 0)
        # Есть выгрузка Meta → расход канала это то, что на него разнеслось
        # (0, если ничего). Нет выгрузки → неизвестно для платных каналов и 0
        # для тех, куда реклама не ведёт в принципе (сарафан, 2ГИС).
        if spend["has_data"]:
            spend_kzt: float | None = channel_spend.get("spend_kzt", 0.0)
        else:
            spend_kzt = None if channel["is_paid"] else 0.0
        cac = _div(spend_kzt, contracts)

        result.append({
            # Поля контракта v1.1
            "code": code,
            "title": channel["title"],
            "leads": leads,
            "contracts": contracts,
            "conversion_pct": _pct(contracts, leads),
            "spend": spend_kzt,
            "cac": cac,
            "verdict": _verdict(spend_kzt, cac, contracts),
            # Дополнения v1.3
            "spend_usd": (channel_spend.get("spend_usd", 0.0)
                          if spend["has_data"] else
                          (None if channel["is_paid"] else 0.0)),
            "qual": int(row.get("qual") or 0),
            "disqual": int(row.get("disqual") or 0),
            # Лиды канала, которым продали НЕ школу. Расход по ним остался в
            # канале, а продажа не засчитана — этот счётчик показывает, сколько
            # платного трафика утекло в другой продукт.
            "other_product": int(row.get("other_product") or 0),
            "revenue_cohort": round(row.get("revenue") or 0.0, 2),
            "roas": _div(row.get("revenue") or 0.0, spend_kzt),
            "deals_closed": int(closed_row.get("deals_closed") or 0),
            "deals_won_closed": int(closed_row.get("deals_won") or 0),
            "revenue_closed": round(closed_row.get("revenue_closed") or 0.0, 2),
        })

    return {
        "channels": result,
        "basis": "created_cohort",
        # Продажи периода по дате закрытия — вторая база (см. sales_closed).
        "sales_closed": sales_closed(conn, period),
        "spend_invariant": spend["invariant"],
        "fx_note": spend["fx_note"],
        "period": period.as_contract(),
    }


def sales_closed(conn: Connection, period: Period) -> dict[str, Any]:
    """Продажи периода по дате ЗАКРЫТИЯ, разложенные по продуктам.

    Отдельная база от когорты: сделка, созданная в июне и выигранная в июле, —
    продажа июля, хотя в июльскую когорту она не входит. Обе цифры нужны и
    отвечают на разные вопросы («что принёс трафик месяца» против «сколько
    продали за месяц»).

    Продажи других продуктов показываются наравне со школьными: это деньги
    отдела, просто не школьные, и прятать их — значит терять работу менеджеров
    из виду. В школьные метрики (CAC, occupancy) они по-прежнему не идут.
    """
    rows = fetch_all(conn, q.SALES_CLOSED, _period_params(period))

    def _bucket(name: str) -> dict[str, Any]:
        picked = [r for r in rows if r["bucket"] == name]
        return {
            "deals": sum(int(r["deals"]) for r in picked),
            "revenue": round(sum(r["revenue"] or 0.0 for r in picked), 2),
        }

    other = [r for r in rows if r["bucket"] == "other"]
    return {
        "basis": "closed",
        "school": _bucket("school"),
        "other_products": {
            **_bucket("other"),
            "by_product": [
                {"product": r["product"],
                 "deals": int(r["deals"]),
                 "revenue": round(r["revenue"] or 0.0, 2)}
                for r in other
            ],
        },
        # Выиграно, но продукт не заполнен и класса нет — не школа и не «другое»,
        # а «неизвестно». Отдельная корзина, чтобы такие сделки не растворялись:
        # каждая из них — либо потерянный школьный договор, либо чужая продажа.
        "unclassified": _bucket("unclassified"),
        "period": period.as_contract(),
    }


# ── Причины отказа ──────────────────────────────────────────────────────────

def loss_reasons(conn: Connection, period: Period) -> dict[str, Any]:
    """Причины отказа по сделкам, ЗАКРЫТЫМ в периоде (closed-база)."""
    rows = fetch_all(conn, q.LOSS_REASONS, _period_params(period))
    total = sum(int(row["count"]) for row in rows)

    reasons = [
        {
            "reason": row["reason"],
            "count": int(row["count"]),
            "pct": _pct(row["count"], total),
            "revenue_lost": round(row["revenue_lost"] or 0.0, 2),   # дополнение v1.3
        }
        for row in rows
    ]
    return {"reasons": reasons, "basis": "closed", "period": period.as_contract()}


# ── Менеджеры ───────────────────────────────────────────────────────────────

def managers(conn: Connection, period: Period) -> dict[str, Any]:
    """Менеджеры по когорте сделок периода.

    `avg_response_min` — null: скорость ответа считается по перепискам Wazzup,
    который подключается вебхуком после MVP (решение блока 0 №8). Ноль здесь был
    бы хуже пустоты — его прочитали бы как «отвечают мгновенно».
    """
    rows = fetch_all(conn, q.MANAGERS, _period_params(period))
    result = [
        {
            "name": row["name"],
            "deals": int(row["deals"]),
            "won": int(row["won"]),
            "conversion_pct": _pct(row["won"], row["deals"]),
            "avg_response_min": None,
            "lost": int(row["lost"]),                               # дополнение v1.3
            "revenue": round(row["revenue"] or 0.0, 2),             # дополнение v1.3
        }
        for row in rows
    ]
    return {"managers": result, "basis": "created_cohort", "period": period.as_contract()}


# ── Скорость первого ответа ─────────────────────────────────────────────────

def response_time(conn: Connection, period: Period) -> dict[str, Any]:
    """Скорость первого ответа — ИСТОЧНИК НЕ ПОДКЛЮЧЁН (решение блока 0 №8).

    Метрика считается по перепискам Wazzup; в MVP его нет. Форма контракта
    сохранена, значения пустые, и это явно помечено `source_connected: false` —
    фронт покажет «нет данных» вместо правдоподобных нулей.
    """
    return {
        "avg_first_response_min": None,
        "worst": [],
        "by_manager": [],
        "source_connected": False,                                  # дополнение v1.3
        "source_note": "Wazzup подключается вебхуком после MVP — данных пока нет",
        "period": period.as_contract(),
    }


# ── Данные к дозаполнению (для комдира) ─────────────────────────────────────

def _amocrm_lead_url(lead_id: int) -> str | None:
    """Прямая ссылка на карточку сделки — комдиру кликнуть и раздать поручение."""
    base = commerce_settings.amocrm_base_url.rstrip("/")
    return f"{base}/leads/detail/{lead_id}" if base else None


def incomplete_won(conn: Connection, period: Period) -> dict[str, Any]:
    """Школьные успешки с пустыми обязательными полями (класс/язык/ФИО ученика).

    Список для коммерческого директора: по нему он раздаёт поручения заполнить
    карточки. Список ЖИВОЙ — каждый часовой прогон ETL пересобирает stg, поэтому
    исправленная в amoCRM сделка исчезает отсюда на ближайшем синке. Отдельной
    крон-проверки не нужно: свежесть данных = свежесть последнего синка.
    """
    rows = fetch_all(conn, q.INCOMPLETE_WON, _period_params(period))
    field_labels = {"missing_class": "класс", "missing_language": "язык обучения",
                    "missing_student_name": "ФИО ученика"}

    deals = []
    for row in rows:
        missing = [label for key, label in field_labels.items() if row[key]]
        deals.append({
            "lead_id": int(row["lead_id"]),
            "url": _amocrm_lead_url(row["lead_id"]),
            "pipeline": row["pipeline"],
            "amount": round(row["amount"] or 0.0, 2),
            "manager": row["manager"],
            "closed_at": row["closed_at"].isoformat() if row["closed_at"] else None,
            "missing": missing,
        })
    return {
        "incomplete_won": deals,
        "count": len(deals),
        "checked_at": data_freshness(conn),   # когда данные последний раз обновлялись
        "period": period.as_contract(),
    }


# ── Свежесть данных ─────────────────────────────────────────────────────────

def data_freshness(conn: Connection) -> str | None:
    """Время последнего успешного синка — футер «Данные на ЧЧ:ММ»."""
    return iso_z(fetch_val(conn, q.DATA_FRESHNESS))


# ── Хуки дашборда (их вызывает core/dashboard.py через getattr) ─────────────

def dashboard_kpis(conn: Connection, period: Period) -> dict[str, Any]:
    """KPI коммерции: лиды когорты с дельтой, конверсия когорты, расход и CAC."""
    span = (period.date_to - period.date_from).days + 1
    row = fetch_one(conn, q.KPI_LEADS,
                    {**_period_params(period), "span": span}) or {}

    leads = int(row.get("leads") or 0)
    leads_prev = int(row.get("leads_prev") or 0)
    won_cohort = int(row.get("won_cohort") or 0)

    spend = _spend_by_channel(conn, period)
    spend_kzt = spend["invariant"]["total_kzt"]

    return {
        "new_leads": {
            "count": leads,
            # Прошлого периода не было (нет данных) → дельта не 0, а 0.0 только
            # если и сейчас пусто; иначе рост «с нуля» показывать процентом
            # бессмысленно.
            "delta_pct": _pct(leads - leads_prev, leads_prev) if leads_prev else 0.0,
        },
        "conversion": {"lead_to_contract_pct": _pct(won_cohort, leads)},
        "ad_spend": {"amount": spend_kzt, "cac": _div(spend_kzt, won_cohort)},
    }


def dashboard_funnel(conn: Connection, period: Period) -> list[dict[str, Any]]:
    """Этапы воронки для оболочки дашборда — та же функция, что и у ручки."""
    return funnel(conn, period)["stages"]


def dashboard_alerts(conn: Connection, period: Period) -> list[dict[str, Any]]:
    """Алерты коммерции: холодные лиды и успешки с недозаполненными полями."""
    alerts: list[dict[str, Any]] = []

    cold = int(fetch_val(conn, q.COLD_LEADS,
                         {**_period_params(period),
                          "cold_hours": commerce_settings.commerce_cold_lead_hours}) or 0)
    if cold:
        hours = commerce_settings.commerce_cold_lead_hours
        alerts.append({
            "type": "cold_lead",
            "count": cold,
            "text": f"{cold} лидов без движения дольше {hours} ч",
        })

    # Успешки с пустыми обязательными полями — комдиру раздать поручения.
    # Детальный список отдаёт GET /api/commerce/data-quality.
    incomplete = int(fetch_val(
        conn,
        f"SELECT count(*) FROM ({q.INCOMPLETE_WON}) t",
        _period_params(period)) or 0)
    if incomplete:
        alerts.append({
            "type": "incomplete_deal",
            "count": incomplete,
            "text": f"{incomplete} оплаченных сделок без класса/языка/ФИО ученика",
        })

    return alerts
