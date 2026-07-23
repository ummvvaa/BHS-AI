"""ETL коммерции: перенос боевого пайплайна amoCRM + Meta в BHS DWH.

Слои и модули:
    http.py / api.py     EXTRACT: троттлинг, ретраи, пагинация, фильтры инкремента
    adapters.py          реестр источников (одна строка на сущность)
    raw_loaders.py       LOAD в raw + удаления + суточная сверка
    store.py             батч-UPSERT и водяные знаки (etl.sync_state)
    stg_loaders.py       TRANSFORM raw → stg (типизация, теги, UTM, кастомные поля)
    meta.py / fx.py      Meta Ads (расход по кабинету и по объявлениям) + курс НБ РК
    mart.py              пересчёт витрин
    bridge.py            мост в core: dim_contact, dim_student → occupancy
    locks.py / alerts.py advisory-lock и уведомления о сбоях
    sync.py              оркестрация всего перечисленного
    sample.py            загрузка реального образца выгрузки (только для разработки)

Точка входа — `run()`; CLI-обёртка в scripts/run_etl.py.

Wazzup здесь больше нет: по решению блока 0 №8 переписки подключаются вебхуком
после MVP. Прежний загрузчик (работавший на фикстурах) остался в истории git —
коммит 7e94ae0; восстанавливать его смысла нет, вебхук устроен иначе.
"""
from __future__ import annotations

from app.modules.commerce.etl.sync import SyncReport, format_report, run

__all__ = ["SyncReport", "format_report", "run"]
