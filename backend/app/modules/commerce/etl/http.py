"""HTTP-клиент amoCRM: троттлинг 7 rps, ретраи 429/5xx/сеть, пагинация.

Перенос etl/amocrm/http_client.py боевой системы. Отличие одно, но важное:
там авторизация жила на OAuth с refresh-токеном, здесь — ДОЛГОЖИВУЩИЙ JWT
(решение блока 0: у BHS своя интеграция со своим ключом, интеграцию старого
дашборда не трогаем). Поэтому refresh-цикла нет, зато есть мониторинг срока
годности ключа — токен молча протухнет через полгода, и без предупреждения
это выглядит как «ETL перестал работать без причины».

Лимит amoCRM — 7 запросов в секунду на аккаунт. Троттлинг здесь глобальный на
процесс: параллельных прогонов не бывает (advisory-lock в sync.py).
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from datetime import UTC, datetime

import httpx

from app.modules.commerce.config import commerce_settings

logger = logging.getLogger(__name__)

# 7 rps → минимальный интервал между запросами ≈ 143 мс.
_MIN_INTERVAL = 1.0 / 7
_last_request_at = 0.0

PAGE_LIMIT = 250       # максимум, который отдаёт amoCRM за страницу
MAX_RETRIES = 5
TIMEOUT_SEC = 60


class AmocrmNotConfigured(RuntimeError):
    """Нет базового URL или токена — источник не подключён."""


def _throttle() -> None:
    global _last_request_at
    wait = _MIN_INTERVAL - (time.monotonic() - _last_request_at)
    if wait > 0:
        time.sleep(wait)
    _last_request_at = time.monotonic()


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {commerce_settings.amocrm_token}"}


def get(path: str, params: dict | None = None) -> dict:
    """GET к amoCRM API с ретраями. Возвращает разобранный JSON (или {}).

    Ретраим три класса сбоев, каждый со своим счётчиком: 429 (по Retry-After),
    сетевые обрывы (линейный бэкофф) и 5xx (экспоненциальный). Исчерпали
    попытки — пробрасываем наверх, там graceful degradation в raw_loaders.
    """
    if not commerce_settings.amocrm_live:
        raise AmocrmNotConfigured(
            "Нет AMOCRM_BASE_URL или AMOCRM_TOKEN в .env — источник не подключён"
        )

    url = f"{commerce_settings.amocrm_base_url.rstrip('/')}{path}"

    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        net_attempts = 0
        server_attempts = 0
        while True:
            _throttle()
            try:
                response = client.get(url, headers=_headers(), params=params)
            except (httpx.ReadTimeout, httpx.ConnectTimeout,
                    httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                net_attempts += 1
                if net_attempts > MAX_RETRIES:
                    raise
                wait = min(10 * net_attempts, 60)
                logger.warning("amoCRM: сетевая ошибка %s, попытка %d/%d, жду %d с",
                               exc.__class__.__name__, net_attempts, MAX_RETRIES, wait)
                time.sleep(wait)
                continue

            if response.status_code == 429:
                # amoCRM подсказывает, сколько ждать; своего счётчика попыток у
                # 429 нет намеренно — это не сбой, а обратное давление.
                retry_after = int(response.headers.get("Retry-After", 5))
                logger.warning("amoCRM: rate limit (429), жду %d с", retry_after)
                time.sleep(retry_after)
                continue

            if response.status_code >= 500:
                server_attempts += 1
                if server_attempts > MAX_RETRIES:
                    response.raise_for_status()
                wait = min(2 ** server_attempts, 60)
                logger.warning("amoCRM: ошибка сервера %d, попытка %d/%d, жду %d с",
                               response.status_code, server_attempts, MAX_RETRIES, wait)
                time.sleep(wait)
                continue

            response.raise_for_status()
            # 204 No Content — под фильтр ничего не попало. .json() на пустом
            # теле падает, поэтому отдаём пустой объект.
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()


def fetch_all_pages(path: str, embed_key: str, params: dict | None = None) -> list[dict]:
    """Пагинация по _embedded[<key>] / _links.next. Возвращает все элементы.

    Останавливаемся, когда страница пуста ИЛИ в _links нет next. 404 на странице
    трактуем как «данных больше нет» — amoCRM так отвечает на пустой фильтр.
    """
    query = {"page": 1, "limit": PAGE_LIMIT}
    if params:
        query.update(params)

    items: list[dict] = []
    page = 1
    while True:
        query["page"] = page
        try:
            data = get(path, params=query)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                break
            raise

        chunk = (data.get("_embedded") or {}).get(embed_key) or []
        if not chunk:
            break
        items.extend(chunk)

        if "next" not in (data.get("_links") or {}):
            break
        page += 1

    logger.info("amoCRM %s: выгружено %d записей (%d стр.)", path, len(items), page)
    return items


# ── Мониторинг срока годности ключа ─────────────────────────────────────────

def token_expires_in_days(token: str | None = None) -> int | None:
    """Сколько дней осталось до протухания JWT. None — если срок не читается.

    Подпись НЕ проверяем: ключ наш собственный, задача — только прочитать `exp`,
    чтобы предупредить владельца заранее. Нечитаемый токен (не JWT, битая
    база64) — не ошибка ETL: возвращаем None и молчим.
    """
    raw = token if token is not None else commerce_settings.amocrm_token
    if not raw or raw.count(".") != 2:
        return None
    payload_b64 = raw.split(".")[1]
    payload_b64 += "=" * (-len(payload_b64) % 4)   # base64url без выравнивания
    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None
    exp = payload.get("exp")
    if not exp:
        return None
    return (datetime.fromtimestamp(int(exp), UTC) - datetime.now(UTC)).days
