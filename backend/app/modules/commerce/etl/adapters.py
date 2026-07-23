"""Реестр источников amoCRM → raw: одна строка на сущность.

Перенос etl/amocrm/adapters.py боевой системы. Смысл реестра: вся cron-обвязка
(advisory-lock, водяные знаки, транзакция на сущность, журнал, exit-code, алёрт)
написана ОДИН раз в sync.py и переиспользуется всеми источниками.

──────────────────────────────────────────────────────────────────────────────
КАК ДОБАВИТЬ ИСТОЧНИК:
  1. EXTRACT   — обёртка в api.py:            def fetch_companies(since_ts=None): ...
  2. LOAD      — загрузчик в raw_loaders.py:  def load_companies(conn, since_ts): ...
  3. TRANSFORM — проекция raw→stg в stg_loaders.py
  4. РЕГИСТРАЦИЯ — одна строка ниже
  5. Схема — таблица raw.amocrm_companies в migrations/005_commerce_raw.sql
Лок, водяной знак, инкремент, алёрт и exit-code подхватятся сами.
──────────────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.modules.commerce.etl import raw_loaders

# SLA для etl.health: часовые сущности и суточные словари протухают по-разному.
SLA_HOURLY = 90        # минут
SLA_DAILY = 26 * 60    # минут


@dataclass(frozen=True)
class RawAdapter:
    """Описание источника: extract+load в raw делает loader."""
    name: str                    # == entity в etl.sync_state
    kind: str                    # 'fact' (инкремент) | 'dict' (целиком)
    loader: Callable             # (conn, since_ts) -> LoadResult
    incremental_by: str | None   # 'updated_at' | 'created_at'; None для словарей
    raw_table: str
    sla_minutes: int = SLA_HOURLY
    # Имя настройки, задающей нижнюю границу выгрузки. У большинства сущностей
    # это окно MVP, но событиям тегов нужен запас вглубь (см. ниже).
    since_setting: str = "amocrm_since"
    notes: str = ""


REGISTRY: list[RawAdapter] = [
    # ── Факты: инкремент по своему водяному знаку ──
    RawAdapter("leads", "fact", raw_loaders.load_leads,
               "updated_at", "raw.amocrm_leads"),
    RawAdapter("contacts", "fact", raw_loaders.load_contacts,
               "updated_at", "raw.amocrm_contacts"),
    RawAdapter("tasks", "fact", raw_loaders.load_tasks,
               "updated_at", "raw.amocrm_tasks"),
    RawAdapter("stage_changes", "fact", raw_loaders.load_status_events,
               "created_at", "raw.amocrm_stage_changes",
               notes="события неизменяемы → инкремент по created_at"),
    RawAdapter("tag_events", "fact", raw_loaders.load_tag_events,
               "created_at", "raw.amocrm_tag_events",
               since_setting="amocrm_tag_events_since",
               notes="entity_tag_added; тянется глубже окна MVP — тег на июльской "
                     "сделке мог быть навешен раньше, а first-touch смотрит именно "
                     "на самое раннее появление тега"),
    RawAdapter("lead_deletions", "fact", raw_loaders.load_deletions,
               "created_at", "raw.amocrm_leads",
               notes="lead_deleted → жёсткий DELETE; первый прогон вычищает "
                     "накопленные фантомы"),
    # ── Словари: заливаются целиком ──
    RawAdapter("users", "dict", raw_loaders.load_users,
               None, "raw.amocrm_users", sla_minutes=SLA_DAILY),
    RawAdapter("pipelines", "dict", raw_loaders.load_pipelines,
               None, "raw.amocrm_pipelines", sla_minutes=SLA_DAILY),
    RawAdapter("loss_reasons", "dict", raw_loaders.load_loss_reasons,
               None, "raw.amocrm_loss_reasons", sla_minutes=SLA_DAILY),
]


def facts() -> list[RawAdapter]:
    return [a for a in REGISTRY if a.kind == "fact"]


def dicts() -> list[RawAdapter]:
    return [a for a in REGISTRY if a.kind == "dict"]
