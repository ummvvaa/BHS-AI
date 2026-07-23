"""Meta Ads → raw.meta_* → stg: расход по кабинету и по объявлениям + курс.

Перенос etl/meta/{http_client,api,raw_loaders,stg_loaders}.py боевой системы,
собранный в один модуль: Meta-часть невелика и читается лучше целиком.

Тянем ДВА разреза, и оба нужны:
  • account-level — авторитетный итог расхода за день. От него проверяется
    инвариант «Σ разнесённого по каналам + нераспределённое = итог кабинета»;
  • ad-level — единственный источник, по которому расход вообще можно разнести
    на «Таргет / WhatsApp» против «Таргет / Лендинг» (правила commerce.spend_rules).
    У аккаунт-итога такого разреза нет, а без него CAC по каналам не посчитать.

Окно перезапрашивается «хвостом» (lookback): Meta доуточняет статистику задним
числом несколько суток, поэтому одного прохода по свежему дню недостаточно.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re

import httpx
from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_val
from app.modules.commerce.config import commerce_settings
from app.modules.commerce.etl import fx
from app.modules.commerce.etl.store import run_batched

logger = logging.getLogger(__name__)

# Meta передаёт токен параметром запроса, поэтому он попадает в текст ошибки
# httpx («... for url ...?access_token=EAA...»). Такое сообщение уходит в лог, а
# в проде — в journald: секрет утекает без единой строчки кода про логирование.
_TOKEN_IN_URL = re.compile(r"(access_token=)[^&\s'\"]+")


def redact(text: object) -> str:
    """Скрыть токен в любом тексте перед выводом в лог или на экран."""
    return _TOKEN_IN_URL.sub(r"\1<скрыт>", str(text))

ACCOUNT_FIELDS = "spend,impressions,clicks,reach,inline_link_clicks"
# adset_id берём прямо из insights: так связь «расход → назначение» не зависит
# от эндпоинта /ads, который на крупных кабинетах отвечает 500.
AD_FIELDS = ("spend,impressions,clicks,inline_link_clicks,"
             "ad_id,ad_name,campaign_name,adset_id")
ADSET_FIELDS = "id,name,destination_type,optimization_goal"
PAGE_LIMIT = 500
TIMEOUT_SEC = 60


class MetaNotConfigured(RuntimeError):
    """Нет токена или id рекламного кабинета."""


def _get(path: str, params: dict, token: str) -> dict:
    url = f"{commerce_settings.meta_base_url.rstrip('/')}{path}"
    query = dict(params, access_token=token)
    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        response = client.get(url, params=query)
    response.raise_for_status()
    return response.json()


def _get_url(url: str) -> dict:
    """Следующая страница по готовой ссылке paging.next (токен уже внутри неё)."""
    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        response = client.get(url)
    response.raise_for_status()
    return response.json()


def _fetch_insights(account_id: str, token: str, level: str, fields: str,
                    since: dt.date, until: dt.date) -> list[dict]:
    params = {
        "level": level,
        "time_increment": 1,          # разбивка по дням; без неё придёт один агрегат
        "fields": fields,
        "time_range[since]": since.isoformat(),
        "time_range[until]": until.isoformat(),
        "limit": PAGE_LIMIT,
    }
    data = _get(f"/act_{account_id}/insights", params, token)
    items = list(data.get("data") or [])
    while (data.get("paging") or {}).get("next"):
        data = _get_url(data["paging"]["next"])
        items.extend(data.get("data") or [])
    return items


def fetch_account_insights(account_id: str, token: str,
                           since: dt.date, until: dt.date) -> list[dict]:
    return _fetch_insights(account_id, token, "account", ACCOUNT_FIELDS, since, until)


def fetch_ad_insights(account_id: str, token: str,
                      since: dt.date, until: dt.date) -> list[dict]:
    return _fetch_insights(account_id, token, "ad", AD_FIELDS, since, until)


# instagram_actor_id в v21 снят: возвращается пустым, а в связке с другими
# полями кабинет отвечает 500. Рабочее поле — instagram_user_id;
# object_story_spec оставлен запасным путём для старых объявлений.
AD_CARD_FIELDS = "id,name,creative{id,instagram_user_id,object_story_spec}"


def fetch_ads(account_id: str, token: str) -> list[dict]:
    """Карточки объявлений кабинета — источник связи «объявление → страница».

    Запрос не по дням, а по кабинету целиком: объявлений сотни, а не десятки
    тысяч, и страница у объявления не меняется.

    Размер страницы подбирается вниз: на кабинете с 300+ объявлениями Meta
    отвечает 500 при limit=200, но спокойно отдаёт по 100. Это её внутреннее
    ограничение на вес ответа, а не наша ошибка — поэтому не падаем, а просим
    меньшими порциями.
    """
    last_error: httpx.HTTPError | None = None
    for limit in (100, 50, 25):
        try:
            data = _get(f"/act_{account_id}/ads",
                        {"fields": AD_CARD_FIELDS, "limit": limit}, token)
            items = list(data.get("data") or [])
            while (data.get("paging") or {}).get("next"):
                data = _get_url(data["paging"]["next"])
                items.extend(data.get("data") or [])
            return items
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise
            last_error = exc
            logger.info("commerce/meta: act_%s отдал %d при limit=%d — пробую меньше",
                        account_id, exc.response.status_code, limit)
    raise last_error if last_error else RuntimeError("fetch_ads: не удалось выгрузить")


def fetch_adsets(account_id: str, token: str) -> list[dict]:
    """Группы объявлений — источник назначения (`destination_type`).

    Назначение задаётся при настройке кампании и хранится в Meta, поэтому оно
    известно у всех групп — в отличие от имени кампании, которое каждый
    таргетолог пишет по-своему.
    """
    data = _get(f"/act_{account_id}/adsets", {"fields": ADSET_FIELDS, "limit": 100}, token)
    items = list(data.get("data") or [])
    while (data.get("paging") or {}).get("next"):
        data = _get_url(data["paging"]["next"])
        items.extend(data.get("data") or [])
    return items


def instagram_user_id(ad: dict) -> str:
    """Инстаграм-страница объявления, с запасным путём через object_story_spec."""
    creative = ad.get("creative") or {}
    story = creative.get("object_story_spec") or {}
    return str(creative.get("instagram_user_id")
               or story.get("instagram_user_id")
               or story.get("instagram_actor_id")
               or "")


BASE_ACCOUNT_FIELDS = "account_id,name,account_status,currency"


def list_ad_accounts(token: str) -> list[dict]:
    """Кабинеты, доступные токену (по возможности — с их бизнес-менеджером).

    Нужно, чтобы не выспрашивать act-id глазами: у школы кабинеты в разных БП и
    с одинаковыми названиями, различить их можно только по id.

    Поле `business` требует права business_management, которого у токена может не
    быть. Это не повод падать: имя БП — украшение, а id кабинетов доступны и по
    ads_read. Поэтому при отказе повторяем запрос без него.
    """
    for fields in (f"{BASE_ACCOUNT_FIELDS},business{{id,name}}", BASE_ACCOUNT_FIELDS):
        try:
            data = _get("/me/adaccounts", {"fields": fields, "limit": 200}, token)
        except httpx.HTTPStatusError as exc:
            # 100 = запрошено поле, на которое у токена нет прав.
            if fields != BASE_ACCOUNT_FIELDS and exc.response.status_code == 400:
                logger.info("commerce/meta: нет business_management — "
                            "запрашиваю кабинеты без имени бизнес-менеджера")
                continue
            raise
        items = list(data.get("data") or [])
        while (data.get("paging") or {}).get("next"):
            data = _get_url(data["paging"]["next"])
            items.extend(data.get("data") or [])
        return items
    return []


# ── raw ─────────────────────────────────────────────────────────────────────

_UPSERT_ACCOUNT = """
INSERT INTO raw.meta_insights (account_id, day, payload)
VALUES (:account_id, CAST(:day AS date), CAST(:payload AS jsonb))
ON CONFLICT (account_id, day) DO UPDATE
   SET payload = EXCLUDED.payload, ingested_at = now()
"""

_UPSERT_AD = """
INSERT INTO raw.meta_ad_insights (account_id, day, ad_id, ad_name, campaign_name, payload)
VALUES (:account_id, CAST(:day AS date), :ad_id, :ad_name, :campaign_name,
        CAST(:payload AS jsonb))
ON CONFLICT (account_id, day, ad_id) DO UPDATE
   SET ad_name = EXCLUDED.ad_name,
       campaign_name = EXCLUDED.campaign_name,
       payload = EXCLUDED.payload,
       ingested_at = now()
"""

_UPSERT_FX = """
INSERT INTO raw.fx_rates (rate_date, base, quote, rate, payload)
VALUES (CAST(:rate_date AS date), 'USD', 'KZT', :rate, CAST(:payload AS jsonb))
ON CONFLICT (rate_date, base, quote) DO UPDATE
   SET rate = EXCLUDED.rate, payload = EXCLUDED.payload, ingested_at = now()
"""


def load_account_insights(conn: Connection, account_id: str, items: list[dict]) -> int:
    rows = [{"account_id": account_id, "day": it["date_start"],
             "payload": json.dumps(it, ensure_ascii=False)}
            for it in items if it.get("date_start")]
    return run_batched(conn, _UPSERT_ACCOUNT, rows)


def load_ad_insights(conn: Connection, account_id: str, items: list[dict]) -> int:
    rows = [{"account_id": account_id, "day": it["date_start"], "ad_id": it["ad_id"],
             "ad_name": it.get("ad_name") or "",
             "campaign_name": it.get("campaign_name") or "",
             "payload": json.dumps(it, ensure_ascii=False)}
            for it in items if it.get("date_start") and it.get("ad_id")]
    return run_batched(conn, _UPSERT_AD, rows)


_UPSERT_AD_CARD = """
INSERT INTO raw.meta_ads (account_id, ad_id, ad_name, payload)
VALUES (:account_id, :ad_id, :ad_name, CAST(:payload AS jsonb))
ON CONFLICT (account_id, ad_id) DO UPDATE
   SET ad_name = EXCLUDED.ad_name,
       payload = EXCLUDED.payload,
       ingested_at = now()
"""


def load_ads(conn: Connection, account_id: str, ads: list[dict]) -> int:
    rows = [{"account_id": account_id, "ad_id": str(ad["id"]),
             "ad_name": ad.get("name") or "",
             "payload": json.dumps(ad, ensure_ascii=False)}
            for ad in ads if ad.get("id")]
    return run_batched(conn, _UPSERT_AD_CARD, rows)


_UPSERT_ADSET = """
INSERT INTO raw.meta_adsets (account_id, adset_id, name, payload)
VALUES (:account_id, :adset_id, :name, CAST(:payload AS jsonb))
ON CONFLICT (account_id, adset_id) DO UPDATE
   SET name = EXCLUDED.name, payload = EXCLUDED.payload, ingested_at = now()
"""


def load_adsets(conn: Connection, account_id: str, adsets: list[dict]) -> int:
    rows = [{"account_id": account_id, "adset_id": str(a["id"]),
             "name": a.get("name") or "",
             "payload": json.dumps(a, ensure_ascii=False)}
            for a in adsets if a.get("id")]
    return run_batched(conn, _UPSERT_ADSET, rows)


def load_fx_rates(conn: Connection, rates: list[dict]) -> int:
    rows = [{"rate_date": r["rate_date"].isoformat(), "rate": r["usd_kzt"],
             "payload": json.dumps({"source": "nationalbank.kz",
                                    "usd_kzt": r["usd_kzt"]}, ensure_ascii=False)}
            for r in rates]
    return run_batched(conn, _UPSERT_FX, rows)


# ── stg ─────────────────────────────────────────────────────────────────────
# Полная перепроекция из raw, как и у amoCRM: raw — источник правды.

_PROJECT_ACCOUNT = """
INSERT INTO stg.meta_ad_daily (account_id, day, spend_usd, impressions, clicks,
                               reach, link_clicks)
SELECT account_id,
       day,
       COALESCE(etl.to_numeric(payload->>'spend'), 0),
       COALESCE(etl.to_bigint(payload->>'impressions'), 0),
       COALESCE(etl.to_bigint(payload->>'clicks'), 0),
       COALESCE(etl.to_bigint(payload->>'reach'), 0),
       COALESCE(etl.to_bigint(payload->>'inline_link_clicks'), 0)
  FROM raw.meta_insights
"""

_PROJECT_ADSETS = """
INSERT INTO stg.meta_adsets (account_id, adset_id, name, destination_type, optimization_goal)
SELECT account_id,
       adset_id,
       name,
       COALESCE(payload->>'destination_type', ''),
       COALESCE(payload->>'optimization_goal', '')
  FROM raw.meta_adsets
"""

_PROJECT_AD_CARDS = """
INSERT INTO stg.meta_ads (account_id, ad_id, ad_name, instagram_user_id)
SELECT account_id,
       ad_id,
       ad_name,
       COALESCE(
           payload->'creative'->>'instagram_user_id',
           payload->'creative'->'object_story_spec'->>'instagram_user_id',
           payload->'creative'->'object_story_spec'->>'instagram_actor_id',
           '')
  FROM raw.meta_ads
"""

# Страница проставляется здесь, а не джойном в каждом запросе метрик: фильтр
# «школьный расход» должен быть одним условием, иначе его однажды забудут.
_PROJECT_AD = """
INSERT INTO stg.meta_creative_daily (account_id, day, ad_id, ad_name, campaign_name,
                                     spend_usd, impressions, clicks, instagram_user_id,
                                     adset_id, destination_type, optimization_goal)
SELECT i.account_id,
       i.day,
       i.ad_id,
       i.ad_name,
       i.campaign_name,
       COALESCE(etl.to_numeric(i.payload->>'spend'), 0),
       COALESCE(etl.to_bigint(i.payload->>'impressions'), 0),
       COALESCE(etl.to_bigint(i.payload->>'clicks'), 0),
       COALESCE(a.instagram_user_id, ''),
       COALESCE(i.payload->>'adset_id', ''),
       COALESCE(s.destination_type, ''),
       COALESCE(s.optimization_goal, '')
  FROM raw.meta_ad_insights i
  LEFT JOIN stg.meta_ads a
         ON a.account_id = i.account_id AND a.ad_id = i.ad_id
  LEFT JOIN stg.meta_adsets s
         ON s.account_id = i.account_id AND s.adset_id = i.payload->>'adset_id'
"""

_PROJECT_FX = """
INSERT INTO stg.fx_rates (rate_date, usd_kzt)
SELECT rate_date, rate FROM raw.fx_rates WHERE base = 'USD' AND quote = 'KZT'
"""


def project_to_stg(conn: Connection) -> dict[str, int]:
    """raw.meta_* / raw.fx_rates → stg.*. Внутри транзакции вызывающего."""
    counts: dict[str, int] = {}
    # Порядок важен: карточки объявлений раскладываются ДО дневного расхода —
    # из них берётся инстаграм-страница.
    for table, sql in (("stg.meta_adsets", _PROJECT_ADSETS),
                       ("stg.meta_ads", _PROJECT_AD_CARDS),
                       ("stg.meta_ad_daily", _PROJECT_ACCOUNT),
                       ("stg.meta_creative_daily", _PROJECT_AD),
                       ("stg.fx_rates", _PROJECT_FX)):
        execute(conn, f"TRUNCATE {table}")
        execute(conn, sql)
        counts[table.split(".", 1)[1]] = int(
            fetch_val(conn, f"SELECT count(*) FROM {table}") or 0)
    return counts


def sync_window(conn: Connection, since: dt.date, until: dt.date) -> dict[str, int]:
    """Полный цикл Meta за окно: расход по всем кабинетам + курсы → raw → stg.

    Кабинеты обходятся по одному и НЕЗАВИСИМО: если у токена отозвали доступ к
    одному БП, остальные кабинеты всё равно догрузятся. Иначе один сломанный
    кабинет обнулял бы расход целиком, а нулевой расход — это ложный «бесплатный
    канал» на дашборде.
    """
    accounts = commerce_settings.meta_accounts
    if not accounts:
        raise MetaNotConfigured(
            "Нет META_TOKEN или META_AD_ACCOUNTS в .env — источник не подключён"
        )

    loaded = {"accounts": len(accounts), "account_days": 0, "ad_rows": 0, "failed": 0}
    errors: list[str] = []

    for account_id, token in accounts:
        # Расход грузим и сохраняем ПЕРВЫМ делом.
        try:
            account_items = fetch_account_insights(account_id, token, since, until)
            loaded["account_days"] += load_account_insights(conn, account_id, account_items)
            ad_items = fetch_ad_insights(account_id, token, since, until)
            loaded["ad_rows"] += load_ad_insights(conn, account_id, ad_items)
        except httpx.HTTPError as exc:
            loaded["failed"] += 1
            errors.append(f"act_{account_id}: {exc.__class__.__name__}: {redact(exc)}")
            logger.warning("commerce/meta: кабинет act_%s не выгружен — %s",
                           account_id, redact(exc))
            continue

        # Группы объявлений — назначение, по которому расход ложится на каналы.
        try:
            loaded["adsets"] = (loaded.get("adsets", 0)
                                + load_adsets(conn, account_id, fetch_adsets(account_id, token)))
        except httpx.HTTPError as exc:
            loaded["adsets_failed"] = loaded.get("adsets_failed", 0) + 1
            logger.warning("commerce/meta: группы объявлений act_%s не обновлены (%s) — "
                           "расход сохранён, но останется нераспределённым",
                           account_id, redact(exc))

        # Карточки объявлений — ОТДЕЛЬНЫМ шагом. Они нужны только для разметки
        # «школа или лагерь»; их падение не должно стоить нам расхода кабинета,
        # который уже выгружен (именно так и терялись 48 дней статистики).
        try:
            loaded["ad_cards"] = (loaded.get("ad_cards", 0)
                                  + load_ads(conn, account_id, fetch_ads(account_id, token)))
        except httpx.HTTPError as exc:
            loaded["cards_failed"] = loaded.get("cards_failed", 0) + 1
            logger.warning("commerce/meta: карточки объявлений act_%s не обновлены (%s) — "
                           "расход сохранён, но новые объявления останутся "
                           "неклассифицированными", account_id, redact(exc))

    loaded["fx_days"] = load_fx_rates(conn, fx.fetch_usd_kzt(since, until))
    loaded.update(project_to_stg(conn))

    if errors and loaded["failed"] == len(accounts):
        # Не выгрузился НИ ОДИН кабинет — это уже не деградация, а сбой источника.
        raise RuntimeError("Meta: ни один кабинет не выгружен — " + "; ".join(errors))
    return loaded
