"""Загрузка сохранённого образца выгрузки amoCRM в raw — для прогона без кредов.

Своя интеграция с новым JWT ещё не заведена (решение блока 0 №6), а проверять
пайплайн надо уже сейчас. Здесь — загрузка РЕАЛЬНОГО среза выгрузки (не
придуманных фикстур) в raw.amocrm_leads, дальше всё идёт штатным путём:
перепроекция в stg, атрибуция, витрины, мост в core.

Образец лежит вне репозитория (в нём настоящие ФИО и телефоны — PII):
    ~/Desktop/Projects/amocrm-claude/amo_debug/out/leads_2026-06-15_2026-06-20.json

Это ТОЛЬКО инструмент разработки: в расписании синка не участвует и вызывается
явным флагом.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy.engine import Connection

from app.modules.commerce.etl import store

logger = logging.getLogger(__name__)


def _extract_leads(data) -> list[dict]:
    """Достать список сделок из любой формы дампа (сырой ответ API или список)."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        embedded = (data.get("_embedded") or {}).get("leads")
        if embedded is not None:
            return embedded
        if data.get("leads") is not None:
            return data["leads"]
    raise ValueError("в файле не найден список сделок (ни массив, ни _embedded.leads)")


def load_leads_file(conn: Connection, path: str | Path) -> int:
    """Загрузить сделки из JSON-файла в raw.amocrm_leads. Возвращает число строк."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    leads = _extract_leads(payload)
    rows = store.upsert_entities(conn, "leads", leads)
    logger.info("commerce/sample: загружено сделок в raw: %d (из %s)", rows, path)
    return rows
