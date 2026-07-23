"""Разведка структуры amoCRM: кастомные поля, воронки, статусы, теги.

Зачем отдельный скрипт. field_id кастомных полей аккаунт-специфичны, и ошибка в
них не вызывает исключения — UTM, квалификация и класс ученика просто молча
становятся пустыми во всех сделках. Поэтому перед первым боевым прогоном мы
СМОТРИМ, что аккаунт реально отдаёт, и сверяем с константами в stg_loaders.py.

Отдельная задача — найти поле «класс», которое менеджер заполняет в карточке
после квалификации: без него occupancy не увидит поступивших (см. «Ещё открыто»
в decisions.md).

Только чтение, ни одного изменяющего запроса.

Запуск (из каталога backend/):
    python -m scripts.discover_fields              # поля сделок + воронки
    python -m scripts.discover_fields --contacts   # + поля контактов
    python -m scripts.discover_fields --tags 200   # + теги из последних N сделок
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter

from app.modules.commerce.config import commerce_settings
from app.modules.commerce.etl import stg_loaders
from app.modules.commerce.etl.http import fetch_all_pages, get, token_expires_in_days

# Константы, которые проверяем: имя → значение в stg_loaders.
KNOWN_FIELDS = {
    "utm_source": stg_loaders.FIELD_UTM_SOURCE,
    "utm_medium": stg_loaders.FIELD_UTM_MEDIUM,
    "utm_campaign": stg_loaders.FIELD_UTM_CAMPAIGN,
    "utm_content": stg_loaders.FIELD_UTM_CONTENT,
    "utm_term": stg_loaders.FIELD_UTM_TERM,
    "qual_status": stg_loaders.FIELD_QUAL_STATUS,
    "referer": stg_loaders.FIELD_REFERER,
    "utm_referrer": stg_loaders.FIELD_UTM_REFERRER,
}

# По этим словам ищем поле класса/языка обучения среди всех кастомных полей.
CLASS_HINTS = ("класс", "grade", "параллел", "язык", "поток", "отделен", "смена")


def _check_token() -> bool:
    if not commerce_settings.amocrm_live:
        print("✗ Нет AMOCRM_BASE_URL или AMOCRM_TOKEN в .env (корень репозитория).")
        return False
    account = get("/api/v4/account")
    days = token_expires_in_days()
    print(f"✓ Аккаунт: {account.get('name')} (id {account.get('id')})")
    print(f"  Ключ: {'истекает через ' + str(days) + ' дн.' if days is not None else 'срок не читается (не JWT?)'}")
    return True


def _print_fields(entity: str) -> list[dict]:
    fields = fetch_all_pages(f"/api/v4/{entity}/custom_fields", "custom_fields")
    print(f"\n── Кастомные поля: {entity} ({len(fields)}) " + "─" * 30)
    known_by_id = {v: k for k, v in KNOWN_FIELDS.items()}
    for field in sorted(fields, key=lambda f: f.get("id", 0)):
        fid, name = field.get("id"), field.get("name", "")
        mark = f"  ← {known_by_id[fid]}" if fid in known_by_id else ""
        enums = field.get("enums") or []
        values = ("  значения: "
                  + ", ".join(str(e.get("value")) for e in enums[:8])
                  + ("…" if len(enums) > 8 else "")) if enums else ""
        print(f"  {fid:>8}  {field.get('type','?'):<14} {name}{mark}")
        if values:
            print(f"           {values}")
    return fields


def _check_known(fields: list[dict]) -> None:
    """Сверить захардкоженные field_id с тем, что реально есть в аккаунте."""
    present = {f.get("id") for f in fields}
    print("\n── Сверка констант stg_loaders.py " + "─" * 30)
    broken = False
    for name, field_id in KNOWN_FIELDS.items():
        ok = field_id in present
        broken |= not ok
        print(f"  {'✓' if ok else '✗'} {name:<14} {field_id}")
    if broken:
        print("  ⚠ Поля, помеченные ✗, в аккаунте не найдены — UTM/квалификация "
              "будут пустыми. Поправить константы в etl/stg_loaders.py.")


def _suggest_class_field(fields: list[dict]) -> None:
    """Показать кандидатов на поле класса/языка — по ним заполним occupancy."""
    print("\n── Кандидаты на «класс» и «язык обучения» " + "─" * 20)
    found = False
    for field in fields:
        name = (field.get("name") or "").lower()
        if any(hint in name for hint in CLASS_HINTS):
            found = True
            enums = field.get("enums") or []
            print(f"  id={field.get('id')}  «{field.get('name')}»  тип={field.get('type')}")
            if enums:
                print("     значения: " + ", ".join(str(e.get("value")) for e in enums))
    if not found:
        print("  Ничего похожего не нашлось — посмотри полный список выше глазами.")
    else:
        print("  → подходящие id вписать в .env: COMMERCE_FIELD_GRADE / COMMERCE_FIELD_STREAM")


def _print_pipelines() -> None:
    pipelines = fetch_all_pages("/api/v4/leads/pipelines", "pipelines")
    print(f"\n── Воронки ({len(pipelines)}) " + "─" * 40)
    for pipeline in pipelines:
        main = " [основная]" if pipeline.get("is_main") else ""
        print(f"  {pipeline.get('id')}  {pipeline.get('name')}{main}")
        statuses = ((pipeline.get("_embedded") or {}).get("statuses")) or []
        for status in sorted(statuses, key=lambda s: s.get("sort", 0)):
            print(f"      {status.get('id'):>10}  {status.get('name')}")


def _print_tags(limit_leads: int) -> None:
    """Реальный инвентарь тегов — сверить словарь атрибуции с боевой разметкой."""
    leads = fetch_all_pages("/api/v4/leads", "leads",
                            {"with": "contacts", "order[created_at]": "desc"})[:limit_leads]
    counter: Counter[str] = Counter()
    for lead in leads:
        for tag in ((lead.get("_embedded") or {}).get("tags")) or []:
            counter[tag.get("name")] += 1
    print(f"\n── Теги в последних {len(leads)} сделках " + "─" * 30)
    for name, count in counter.most_common(60):
        print(f"  {count:>5}  {name}")
    print("  → сверить со словарём: SELECT * FROM commerce.unknown_tags;")


def main() -> int:
    parser = argparse.ArgumentParser(description="Разведка структуры amoCRM (только чтение)")
    parser.add_argument("--contacts", action="store_true", help="показать поля контактов")
    parser.add_argument("--tags", type=int, metavar="N", default=0,
                        help="показать теги из последних N сделок")
    args = parser.parse_args()

    if not _check_token():
        return 1

    lead_fields = _print_fields("leads")
    _check_known(lead_fields)
    _suggest_class_field(lead_fields)
    _print_pipelines()

    if args.contacts:
        _print_fields("contacts")
    if args.tags:
        _print_tags(args.tags)
    return 0


if __name__ == "__main__":
    sys.exit(main())
