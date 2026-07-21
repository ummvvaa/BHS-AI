"""Ручной триггер ETL коммерции (планировщика в ядре пока нет).

Каждый прогон логируется в raw.sync_run (см. core/sync.py). Нет кред источника
в .env → джоб работает на сохранённых образцах payload (fixtures).

Запуск (из каталога backend/):
    python -m scripts.run_etl            # все джобы: meta → amocrm → wazzup
    python -m scripts.run_etl amocrm     # только один источник
    python -m scripts.run_etl wazzup
    python -m scripts.run_etl meta
"""
from __future__ import annotations

import argparse
import sys

from app.modules.commerce.etl import run_amocrm, run_all, run_meta, run_wazzup

JOBS = {"amocrm": run_amocrm, "wazzup": run_wazzup, "meta": run_meta}


def main() -> int:
    parser = argparse.ArgumentParser(description="ETL коммерции (raw → core)")
    parser.add_argument("job", nargs="?", choices=["all", *JOBS], default="all",
                        help="какой источник прогнать (по умолчанию — все)")
    args = parser.parse_args()

    result = run_all() if args.job == "all" else {args.job: JOBS[args.job]()}

    print("ETL коммерции:")
    for src, n in result.items():
        print(f"  ✓ {src}: {n} строк обработано")
    return 0


if __name__ == "__main__":
    sys.exit(main())
