"""Разведка рекламных кабинетов Meta, доступных токену.

У школы кабинеты лежат в РАЗНЫХ бизнес-менеджерах и называются одинаково
(«Beta School Zhanat New» встречается больше одного раза), поэтому различить их
можно только по `account_id`. Этот скрипт печатает готовую строку для .env —
чтобы id не переписывать глазами.

Токен системного пользователя выдаётся в пределах своего БП: если кабинеты в
разных БП, токенов будет несколько, и тогда каждый указывается рядом со своим
кабинетом (`id:токен`).

Только чтение.

Второй режим — `--ads act_123`. Школа и лагерь крутятся из ОДНОГО кабинета и
различаются инстаграм-страницей (`bhs.edu.kz` против `bakhnur_ziyabekov`), а в
ad-level insights страницы нет: её надо брать из креатива объявления. Режим
показывает, какие инстаграм-поля аккаунт реально отдаёт, и как называются
страницы — по ним потом строится правило «этот расход школьный, тот нет».

Запуск (из каталога backend/):
    python -m scripts.discover_meta                 # по META_TOKEN из .env
    python -m scripts.discover_meta --token EAA...  # по конкретному токену
    python -m scripts.discover_meta --ads act_123   # чем различать школу и лагерь
"""
from __future__ import annotations

import argparse
import sys

import httpx

from app.modules.commerce import config
from app.modules.commerce.config import commerce_settings
from app.modules.commerce.etl import meta


def _show(token: str, label: str) -> list[str]:
    try:
        accounts = meta.list_ad_accounts(token)
    except httpx.HTTPStatusError as exc:
        body = exc.response.text[:300]
        print(f"✗ {label}: Meta отклонила запрос ({exc.response.status_code}) — {body}")
        return []
    except httpx.HTTPError as exc:
        print(f"✗ {label}: сеть — {exc.__class__.__name__}: {exc}")
        return []

    if not accounts:
        print(f"  {label}: кабинетов не видно (токен без прав на ads_read?)")
        return []

    print(f"\n── Кабинеты, доступные токену {label} ({len(accounts)}) " + "─" * 20)
    ids: list[str] = []
    by_business: dict[str, list[dict]] = {}
    for account in accounts:
        business = (account.get("business") or {}).get("name") or "(без бизнес-менеджера)"
        by_business.setdefault(business, []).append(account)

    for business, items in sorted(by_business.items()):
        print(f"\n  БП: {business}")
        for account in items:
            account_id = account.get("account_id") or ""
            # 1 = активен; остальные коды — приостановлен/закрыт, их видно сразу.
            status = account.get("account_status")
            mark = "активен" if status == 1 else f"статус {status}"
            print(f"    act_{account_id:<18} {account.get('name','')}  "
                  f"[{account.get('currency','?')}, {mark}]")
            ids.append(account_id)
    return ids


def _show_instagram_split(account_id: str, token: str) -> None:
    """Чем в кабинете отличается школьная реклама от лагерной.

    Сначала — какие инстаграм-аккаунты вообще привязаны к кабинету, затем срез
    по объявлениям: сколько их на каждую страницу. Отсюда берётся правило
    исключения лагерного расхода из школьного CAC.
    """
    account_id = account_id.removeprefix("act_")
    print(f"\n── Инстаграм-аккаунты кабинета act_{account_id} " + "─" * 20)
    try:
        accounts = meta._get(f"/act_{account_id}/instagram_accounts",
                             {"fields": "id,username", "limit": 100}, token)
        for item in accounts.get("data") or []:
            print(f"    {item.get('id'):<20} @{item.get('username')}")
        if not (accounts.get("data") or []):
            print("    (пусто — возможно, страницы привязаны через Page, а не напрямую)")
    except httpx.HTTPError as exc:
        print(f"    ✗ не отдал список: {exc}")

    print(f"\n── Объявления кабинета act_{account_id} по инстаграм-странице " + "─" * 8)
    # instagram_actor_id в v21 снят (возвращается пустым, а в связке с другими
    # полями кабинет отвечает 500). Рабочее поле — instagram_user_id;
    # object_story_spec оставлен как запасной путь для старых объявлений.
    fields = "id,name,creative{id,instagram_user_id,object_story_spec}"
    ads: list[dict] = []
    try:
        data = meta._get(f"/act_{account_id}/ads", {"fields": fields, "limit": 100}, token)
        ads.extend(data.get("data") or [])
        while (data.get("paging") or {}).get("next") and len(ads) < 1000:
            data = meta._get_url(data["paging"]["next"])
            ads.extend(data.get("data") or [])
    except httpx.HTTPError as exc:
        print(f"    ✗ не отдал объявления: {meta.redact(exc)}")
        return

    by_actor: dict[str, int] = {}
    sample: dict[str, str] = {}
    for ad in ads:
        creative = ad.get("creative") or {}
        story = creative.get("object_story_spec") or {}
        actor = (creative.get("instagram_user_id")
                 or story.get("instagram_user_id")
                 or story.get("instagram_actor_id")
                 or "(не указан)")
        by_actor[actor] = by_actor.get(actor, 0) + 1
        sample.setdefault(actor, ad.get("name", ""))

    print(f"    (всего объявлений просмотрено: {len(ads)})")
    for actor, count in sorted(by_actor.items(), key=lambda kv: -kv[1]):
        print(f"    {actor:<20} объявлений: {count:<5} напр. «{sample[actor][:44]}»")
    print("  → по этим id школьная страница отделяется от лагерной")


def main() -> int:
    parser = argparse.ArgumentParser(description="Разведка кабинетов Meta (только чтение)")
    parser.add_argument("--token", action="append", metavar="TOKEN",
                        help="токен (можно указать несколько раз, по одному на БП)")
    parser.add_argument("--ads", metavar="ACT_ID",
                        help="показать, чем в кабинете различаются школа и лагерь")
    args = parser.parse_args()

    # Токены берём из .env, а не из аргументов: значение, переданное в командной
    # строке, осело бы в истории терминала. META_TOKEN — первый БП, META_TOKEN_2,
    # META_TOKEN_3… — остальные.
    tokens = list(args.token or [])
    if not tokens:
        env_values = config._env_file_values()
        if commerce_settings.meta_token:
            tokens.append(commerce_settings.meta_token)
        for key in sorted(env_values):
            if key.startswith("META_TOKEN_") and env_values[key]:
                tokens.append(env_values[key])

    if not tokens:
        print("✗ Нет META_TOKEN в .env (и META_TOKEN_2 для второго БП).")
        return 1

    if args.ads:
        _show_instagram_split(args.ads, tokens[0])
        return 0

    all_ids: list[str] = []
    for index, token in enumerate(tokens, start=1):
        all_ids.extend(_show(token, f"#{index} ({token[:8]}…)"))

    if all_ids:
        print("\n── Строка для .env " + "─" * 44)
        print("META_AD_ACCOUNTS=" + ",".join(f"act_{i}" for i in sorted(set(all_ids))))
        if len(tokens) > 1:
            print("  ⚠ Токенов несколько → у кабинетов чужого БП допиши свой токен "
                  "через двоеточие: act_123:EAA<токен этого БП>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
