"""Курс USD→KZT из Нацбанка РК (публичный источник, без токена).

Перенос etl/meta/fx.py боевой системы. Вынесено отдельным модулем, чтобы фид
можно было заменить, не трогая Meta-загрузчик.

У НБ РК нет параметра диапазона — один запрос на дату. Синк ходит за коротким
хвостом дней, поэтому это дёшево. Carry-forward пропущенных дней (выходные,
праздники) делается на ЧТЕНИИ, в слое метрик, а не здесь: здесь хранится только
то, что реально опубликовано.
"""
from __future__ import annotations

import datetime as dt
import logging
import time
import xml.etree.ElementTree as ET

import httpx

logger = logging.getLogger(__name__)

NBK_URL = "https://nationalbank.kz/rss/get_rates.cfm"
MAX_RETRIES = 3
_MIN_INTERVAL = 0.2
_last_request_at = 0.0


def _throttle() -> None:
    global _last_request_at
    wait = _MIN_INTERVAL - (time.monotonic() - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.monotonic()


def _parse_usd(xml_text: str) -> float | None:
    """USD→KZT из XML НБ РК. None, если курса в документе нет.

    `quant` — номинал (сколько единиц валюты котируется), для USD обычно 1,
    но делим честно: у некоторых валют номинал 100.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    for item in root.findall(".//item"):
        if (item.findtext("title") or "").strip() != "USD":
            continue
        description = item.findtext("description")
        quant = item.findtext("quant") or "1"
        if description is None:
            return None
        try:
            return round(float(description) / float(quant), 6)
        except (ValueError, ZeroDivisionError):
            return None
    return None


def _get_rates_xml(day: dt.date) -> str:
    params = {"fdate": day.strftime("%d.%m.%Y")}
    attempts = 0
    while True:
        _throttle()
        try:
            with httpx.Client(timeout=30) as client:
                response = client.get(NBK_URL, params=params)
            response.raise_for_status()
            return response.text
        except httpx.HTTPError:
            attempts += 1
            if attempts > MAX_RETRIES:
                raise
            time.sleep(min(2 ** attempts, 30))


def fetch_usd_kzt(since: dt.date, until: dt.date) -> list[dict]:
    """По одной записи {rate_date, usd_kzt} на каждый день с опубликованным курсом."""
    rates: list[dict] = []
    day = since
    while day <= until:
        rate = _parse_usd(_get_rates_xml(day))
        if rate is not None:
            rates.append({"rate_date": day, "usd_kzt": rate})
        day += dt.timedelta(days=1)
    logger.info("НБ РК: получено курсов USD→KZT: %d за %s..%s", len(rates), since, until)
    return rates
