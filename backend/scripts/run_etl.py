"""Ручной триггер ETL коммерции (планировщика в ядре пока нет).

Каждый прогон логируется в raw.sync_run (core/sync.py), водяные знаки — в
etl.sync_state, SLA-статус виден во вью etl.health.

Запуск (из каталога backend/):
    python -m scripts.run_etl                    # инкремент по водяным знакам
    python -m scripts.run_etl --full             # игнорировать знаки (в пределах окна MVP)
    python -m scripts.run_etl --snapshot         # + суточный снимок открытых сделок
    python -m scripts.run_etl --reconcile        # + суточная сверка удалений
    python -m scripts.run_etl --sample FILE.json # прогон на реальном образце выгрузки,
                                                 # без обращения к API (для разработки)

Код возврата НЕНУЛЕВОЙ при любом сбое — планировщик обязан это заметить.
"""
from __future__ import annotations

import argparse
import logging
import sys

from app.core.db import engine
from app.modules.commerce.etl import bridge, format_report, mart, run
from app.modules.commerce.etl import sample as sample_loader
from app.modules.commerce.etl import stg_loaders


def _run_sample(path: str) -> int:
    """Прогон на сохранённом образце: raw → stg → mart → core, без обращения к API."""
    with engine.begin() as conn:
        rows = sample_loader.load_leads_file(conn, path)
        counts = stg_loaders.load_dictionaries(conn)
        counts.update(stg_loaders.load_facts(conn))
        marts = mart.refresh_all(conn)
        bridged = bridge.sync_all(conn)
        warning = stg_loaders.check_custom_fields(conn)

    print(f"Образец: загружено сделок в raw: {rows}")
    print("Проекция raw → stg:")
    for name, count in counts.items():
        print(f"    {name:16} {count}")
    print(f"Витрины mart.*      обновлены ({marts})")
    print("Мост в core:        " + ", ".join(f"{k}={v}" for k, v in bridged.items()))
    if warning:
        print(f"⚠ {warning}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ETL коммерции (amoCRM + Meta → DWH)")
    parser.add_argument("--full", action="store_true",
                        help="игнорировать водяные знаки (в пределах окна MVP)")
    parser.add_argument("--snapshot", action="store_true",
                        help="сделать суточный снимок открытых сделок")
    parser.add_argument("--reconcile", action="store_true",
                        help="суточная сверка id сделок с API (бэкстоп к удалениям)")
    parser.add_argument("--sample", metavar="FILE",
                        help="прогон на сохранённом образце выгрузки вместо API")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.sample:
        return _run_sample(args.sample)

    report = run(full=args.full, snapshot=args.snapshot, reconcile=args.reconcile)
    print(format_report(report))

    problems = report.problems()
    if problems:
        print("\nСбои:")
        for problem in problems:
            print(f"  • {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
