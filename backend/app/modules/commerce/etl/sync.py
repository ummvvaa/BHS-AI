"""Оркестрация синхронизации коммерции: amoCRM + Meta → raw → stg → mart → core.

Перенос etl/amocrm/sync.py боевой системы.

Порядок и его причины:
  1. факты amoCRM — каждый по своему водяному знаку, КАЖДЫЙ в своей транзакции
     (упавшая сущность не откатывает уже загруженные);
  2. словари — целиком;
  3. Meta (расход + курс) — отдельным шагом: её падение не должно валить amoCRM;
  4. перепроекция raw → stg (СНАЧАЛА словари: факты подставляют имена из них),
     затем витрины mart и мост в core.

Надёжность:
  • advisory-lock — второй параллельный прогон выходит без работы (не ошибка);
  • graceful degradation — упавший источник пропускаем, stg/mart всё равно
    пересобираются из того, что уже есть в raw;
  • НО это не «тихий успех»: любой сбой → exit≠0 + алёрт владельцу;
  • мониторинг срока JWT — предупреждение до того, как ключ протухнет.

Окно MVP: нижняя граница выгрузки — COMMERCE amocrm_since (по умолчанию
01.07.2026). Даже --full не тянет глубже: бэкфилл истории — отдельный шаг после
демо (решение блока 0 №7).

Запуск (из каталога backend/):
    python -m scripts.run_etl                 # инкремент
    python -m scripts.run_etl --full          # игнорировать водяные знаки
    python -m scripts.run_etl --snapshot      # + суточный снимок открытых сделок
    python -m scripts.run_etl --reconcile     # + суточная сверка удалений
"""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.db import engine
from app.core.sync import sync_run
from app.modules.commerce.config import commerce_settings
from app.modules.commerce.etl import (adapters, alerts, bridge, http, locks,
                                      mart, meta, raw_loaders, stg_loaders,
                                      store)

logger = logging.getLogger(__name__)

# Перекрытие прошлого прогона: запись, изменившаяся ровно в момент предыдущего
# запуска, иначе потерялась бы между водяным знаком и фильтром API.
OVERLAP_SECONDS = 600

# За сколько дней до протухания JWT начинать предупреждать.
TOKEN_WARN_DAYS = 14


class _SourceSyncFailed(RuntimeError):
    """Служебное: пометить запуск в raw.sync_run как неуспешный.

    Graceful degradation ловит ошибки источников внутри загрузчиков, поэтому до
    core.sync.sync_run исключение само по себе не долетает — и лента прогонов
    показывала бы 'success' при полностью упавшей выгрузке. Владелец в
    /api/sync/status увидел бы зелёный статус на мёртвом синке.
    """


@dataclass
class SyncReport:
    """Итог прогона — то, что печатается и уходит в алёрт."""
    entities: dict[str, Any] = field(default_factory=dict)
    stg_counts: dict[str, int] = field(default_factory=dict)
    meta_counts: dict[str, int] = field(default_factory=dict)
    bridge_counts: dict[str, int] = field(default_factory=dict)
    marts: int = 0
    warnings: list[str] = field(default_factory=list)
    transform_error: str | None = None
    meta_error: str | None = None
    skipped_locked: bool = False

    @property
    def rows_total(self) -> int:
        return sum(r.rows for r in self.entities.values() if r.ok)

    def problems(self) -> list[str]:
        """Всё, из-за чего прогон нельзя считать успешным."""
        issues = [f"{name}: {res.error}"
                  for name, res in self.entities.items() if not res.ok]
        if self.meta_error:
            issues.append(f"meta: {self.meta_error}")
        if self.transform_error:
            issues.append(f"stg/mart/core (перепроекция): {self.transform_error}")
        return issues


def _since_floor(setting_name: str = "amocrm_since") -> int:
    """Нижняя граница выгрузки в unix-секундах.

    У сущности своя настройка (adapters.RawAdapter.since_setting): окно MVP для
    большинства, более глубокое — для событий тегов.
    """
    day: dt.date = getattr(commerce_settings, setting_name)
    return int(dt.datetime.combine(day, dt.time.min).timestamp())


def _resolve_since(watermark: int | None, *, full: bool,
                   setting_name: str = "amocrm_since") -> int:
    """С какой отметки тянуть сущность.

    Знака нет или --full → от нижней границы. Иначе — от водяного знака минус
    перекрытие, но не глубже той же границы.
    """
    floor = _since_floor(setting_name)
    if full or watermark is None:
        return floor
    return max(floor, watermark - OVERLAP_SECONDS)


def _sync_amocrm_entities(report: SyncReport, *, full: bool, reconcile: bool) -> None:
    """Шаги 1–2: факты и словари amoCRM. Каждая сущность — своя транзакция."""
    for adapter in adapters.facts():
        with engine.begin() as conn:
            watermark = None if full else store.get_watermark(conn, adapter.name)
        since = _resolve_since(watermark, full=full,
                               setting_name=adapter.since_setting)

        with engine.begin() as conn:
            result = adapter.loader(conn, since)
            store.save_state(
                conn, adapter.name,
                status="success" if result.ok else "failed",
                watermark_ts=result.watermark,
                rows=result.rows,
                error=result.error,
                sla_minutes=adapter.sla_minutes,
            )
        report.entities[adapter.name] = result

    if reconcile:
        with engine.begin() as conn:
            result = raw_loaders.reconcile_leads(conn)
            store.save_state(conn, "lead_reconcile",
                             status="success" if result.ok else "failed",
                             rows=result.rows, error=result.error,
                             sla_minutes=adapters.SLA_DAILY)
        report.entities["lead_reconcile"] = result

    for adapter in adapters.dicts():
        with engine.begin() as conn:
            result = adapter.loader(conn, None)
            store.save_state(conn, adapter.name,
                             status="success" if result.ok else "failed",
                             rows=result.rows, error=result.error,
                             sla_minutes=adapter.sla_minutes)
        report.entities[adapter.name] = result


def _sync_meta(report: SyncReport, *, full: bool = False) -> None:
    """Шаг 3: Meta Ads. Падение здесь не должно ронять синк amoCRM.

    Окно: обычно перезапрашиваем короткий хвост (Meta доуточняет статистику
    задним числом). Но при --full — от границы окна MVP: иначе на чистой базе в
    raw осядет лишь последняя неделя, и расход за начало периода пропадёт (raw
    Meta накапливается только между инкрементами, при полном прогоне копить
    нечего). Именно так на первом чистом rebuild терялся расход за начало июля.
    """
    until = dt.date.today()
    if full:
        since = commerce_settings.amocrm_since
    else:
        since = max(commerce_settings.amocrm_since,
                    until - dt.timedelta(days=commerce_settings.meta_lookback_days))
    try:
        with engine.begin() as conn:
            report.meta_counts = meta.sync_window(conn, since, until)
            store.save_state(conn, "meta_ads", status="success",
                             rows=report.meta_counts.get("account_days", 0))
    except Exception as exc:  # noqa: BLE001 — graceful degradation
        report.meta_error = f"{exc.__class__.__name__}: {exc}"
        logger.warning("commerce/meta: %s", report.meta_error)
        with engine.begin() as conn:
            store.save_state(conn, "meta_ads", status="failed",
                             error=report.meta_error)


def _transform(report: SyncReport, *, snapshot: bool) -> None:
    """Шаг 4: raw → stg → mart → core. Одна транзакция: витрины и мост должны
    быть согласованы с тем срезом stg, из которого посчитаны."""
    try:
        with engine.begin() as conn:
            report.stg_counts = stg_loaders.load_dictionaries(conn)
            report.stg_counts.update(stg_loaders.load_facts(conn))

            warning = stg_loaders.check_custom_fields(conn)
            if warning:
                report.warnings.append(warning)

            report.marts = mart.refresh_all(conn)
            report.bridge_counts = bridge.sync_all(conn)

            if snapshot:
                report.stg_counts["deals_snapshot"] = stg_loaders.take_deals_snapshot(conn)
    except Exception as exc:  # noqa: BLE001 — фиксируем, но не глотаем молча
        report.transform_error = f"{exc.__class__.__name__}: {exc}"
        logger.exception("commerce: перепроекция stg/mart/core упала")


def _check_token(report: SyncReport) -> None:
    days = http.token_expires_in_days()
    if days is not None and days <= TOKEN_WARN_DAYS:
        report.warnings.append(
            f"JWT amoCRM истекает через {days} дн. — обновите AMOCRM_TOKEN")


def run(*, full: bool = False, snapshot: bool = False,
        reconcile: bool = False) -> SyncReport:
    """Полный прогон. Возвращает отчёт; исключения наружу не выпускает.

    Обёрнут в core.sync.sync_run: лента прогонов (raw.sync_run) — общая для всей
    платформы, её читает GET /api/sync/status по контракту.
    """
    report = SyncReport()

    with engine.connect() as lock_conn, locks.advisory_lock(lock_conn) as acquired:
        if not acquired:
            report.skipped_locked = True
            logger.info("commerce: уже идёт другой прогон ETL — выходим")
            return report

        try:
            with sync_run("amocrm") as run_handle:
                _sync_amocrm_entities(report, full=full, reconcile=reconcile)
                run_handle.add_rows(report.rows_total)
                failed = [f"{name}: {res.error}"
                          for name, res in report.entities.items() if not res.ok]
                if failed:
                    raise _SourceSyncFailed("; ".join(failed))
        except _SourceSyncFailed:
            pass   # уже записано в отчёт и в ленту; прогон продолжается

        _sync_meta(report, full=full)
        _transform(report, snapshot=snapshot)

    _check_token(report)

    problems = report.problems()
    if problems or report.warnings:
        alerts.send_alert("\n".join(["Синхронизация коммерции:",
                                     *(f"  • {p}" for p in problems),
                                     *(f"  ⚠ {w}" for w in report.warnings)]))
    return report


def format_report(report: SyncReport) -> str:
    """Человекочитаемая сводка для CLI."""
    if report.skipped_locked:
        return "Прогон пропущен: advisory-lock занят (идёт другой синк)."

    lines = ["Загрузка из API (raw):"]
    for name, result in report.entities.items():
        mark = f"+{result.rows}" if result.ok else f"⚠ {result.error}"
        lines.append(f"    {name:16} {mark}")

    if report.meta_error:
        lines.append(f"Meta: ⚠ {report.meta_error}")
    elif report.meta_counts:
        lines.append("Meta: " + ", ".join(f"{k}={v}" for k, v in report.meta_counts.items()))

    if report.transform_error:
        lines.append(f"Проекция raw → stg: ПРОПУЩЕНА ({report.transform_error})")
    else:
        lines.append("Проекция raw → stg:")
        for name, count in report.stg_counts.items():
            lines.append(f"    {name:16} {count}")
        lines.append(f"Витрины mart.*      обновлены ({report.marts})")
        lines.append("Мост в core:        " + ", ".join(
            f"{k}={v}" for k, v in report.bridge_counts.items()))

    for warning in report.warnings:
        lines.append(f"⚠ {warning}")
    return "\n".join(lines)
