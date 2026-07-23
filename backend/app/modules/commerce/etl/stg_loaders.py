"""Перепроекция raw.* → stg.*: типизация, даты, имена из словарей, теги, UTM.

Перенос etl/amocrm/stg_loaders.py боевой системы.

Каждый загрузчик — ПОЛНАЯ перепроекция (TRUNCATE + INSERT), а не инкремент: raw
держит все записи, поэтому stg всегда консистентен, а код прост. Двадцать с
лишним тысяч сделок проецируются за доли секунды.

ОТСТУПЛЕНИЕ ОТ ОРИГИНАЛА (сознательное). В боевой системе stg.leads собиралась
через shadow-swap: сборка в stg.leads_new → DROP боевой CASCADE → RENAME. Здесь
это TRUNCATE + INSERT в одной транзакции. Причина: в BHS на stg.leads висит
более глубокий граф зависимостей — вью commerce.lead_tags_matched и
commerce.lead_attribution, а на них уже матвью mart.*. DROP ... CASCADE снёс бы
их все, и своп потребовал бы проигрывать заново ДВА файла миграций (007 и 008)
на каждом прогоне ETL. Это меняет дешёвую операцию на хрупкий DDL-реплей ради
выигрыша в доли секунды блокировки. TRUNCATE+INSERT в транзакции так же
атомарен (это отмечено и в комментарии оригинала), просто держит
AccessExclusiveLock на время вставки. Вернуться к shadow-swap стоит, если
stg.leads вырастет настолько, что вставка станет заметной для пользователя.

Кастомные поля amoCRM (field_id) — АККАУНТ-СПЕЦИФИЧНЫ. Значения ниже взяты из
боевой системы; аккаунт amoCRM тот же (меняется только интеграция/ключ), поэтому
они действительны. Если поля переедут, UTM и квалификация молча станут пустыми —
для этого есть check_custom_fields().
"""
from __future__ import annotations

import logging

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_val

logger = logging.getLogger(__name__)

# Системные статусы amoCRM — одинаковы во всех воронках.
WON_STATUS_ID, LOST_STATUS_ID = 142, 143

# field_id кастомных полей сделки.
FIELD_UTM_SOURCE = 634093
FIELD_UTM_MEDIUM = 634089
FIELD_UTM_CAMPAIGN = 634091
FIELD_UTM_CONTENT = 634087      # имя креатива для канала «Таргет / Лендинг»
FIELD_UTM_TERM = 634095
FIELD_QUAL_STATUS = 827760      # radiobutton «Квал / не квал»
FIELD_REFERER = 829649          # «REFERER» (приоритет)
FIELD_UTM_REFERRER = 634097     # «utm_referrer» (fallback)
# Заполняются менеджером в карточке после квалификации — вход для occupancy.
FIELD_CLASS = 742681            # select «Класс» (1..12, «колледж»)
FIELD_LANGUAGE = 827716         # select «Язык обучения» (Казахский | Русский)
FIELD_PRODUCT = 827718          # select «Продукт» (Школа BHS | Лагерь …)
FIELD_STUDENT_NAME = 827726     # text «ФИО ученика» (обязательно у школьной успешки)
# Причину отказа на этом аккаунте ведут кастомным полем, а не штатным
# loss_reason_id: без него ВСЕ отказы читались бы как «не указано».
FIELD_LOSS_REASON = 826663      # select «Причина отказа»
# Ручная пометка менеджера. Запасной путь для сделок без тегов: закрывает
# больше половины из них.
FIELD_SOURCE = 829699           # select «Источник»

# Нормализация телефона в E.164 (KZ) — зеркало core/phone.py, но в SQL: тащить
# 20k контактов в Python ради строковой операции незачем. Логика та же:
# 11 цифр с ведущей 7/8 → +7 + 10 цифр; 10 цифр → +7 + 10; иначе не номер.
_PHONE_E164_SQL = """
    CASE
        WHEN length(d.digits) = 11 AND left(d.digits, 1) IN ('7', '8')
            THEN '+7' || right(d.digits, 10)
        WHEN length(d.digits) = 10
            THEN '+7' || d.digits
        ELSE ''
    END
"""

# ── Словари (UPSERT, без TRUNCATE — на них ссылаются факты) ─────────────────

_DIM_USERS = """
INSERT INTO stg.users (user_id, name, email, active)
SELECT id,
       COALESCE(payload->>'name', ''),
       COALESCE(payload->>'email', ''),
       COALESCE((payload->'rights'->>'is_active')::boolean, true)
  FROM raw.amocrm_users
ON CONFLICT (user_id) DO UPDATE
   SET name = EXCLUDED.name, email = EXCLUDED.email, active = EXCLUDED.active
"""

_DIM_PIPELINES = """
INSERT INTO stg.pipelines (pipeline_id, name, is_main, is_archive, sort)
SELECT id,
       COALESCE(payload->>'name', ''),
       COALESCE((payload->>'is_main')::boolean, false),
       COALESCE((payload->>'is_archive')::boolean, false),
       COALESCE((payload->>'sort')::int, 0)
  FROM raw.amocrm_pipelines
ON CONFLICT (pipeline_id) DO UPDATE
   SET name = EXCLUDED.name, is_main = EXCLUDED.is_main,
       is_archive = EXCLUDED.is_archive, sort = EXCLUDED.sort
"""

_DIM_STATUSES = """
INSERT INTO stg.statuses (status_id, pipeline_id, name, sort, is_won, is_lost)
SELECT etl.to_bigint(s->>'id'),
       etl.to_bigint(s->>'pipeline_id'),
       COALESCE(s->>'name', ''),
       COALESCE((s->>'sort')::int, 0),
       etl.to_bigint(s->>'id') = :won,
       etl.to_bigint(s->>'id') = :lost
  FROM raw.amocrm_pipelines p,
       LATERAL jsonb_array_elements(
           CASE WHEN jsonb_typeof(p.payload->'_embedded'->'statuses') = 'array'
                THEN p.payload->'_embedded'->'statuses' ELSE '[]'::jsonb END) AS s
 WHERE (s->>'id') IS NOT NULL AND (s->>'pipeline_id') IS NOT NULL
ON CONFLICT (pipeline_id, status_id) DO UPDATE
   SET name = EXCLUDED.name, sort = EXCLUDED.sort,
       is_won = EXCLUDED.is_won, is_lost = EXCLUDED.is_lost
"""

_DIM_LOSS_REASONS = """
INSERT INTO stg.loss_reasons (loss_reason_id, name)
SELECT id, COALESCE(payload->>'name', '')
  FROM raw.amocrm_loss_reasons
ON CONFLICT (loss_reason_id) DO UPDATE SET name = EXCLUDED.name
"""

# ── Факты ───────────────────────────────────────────────────────────────────

# jsonb_typeof(...) = 'array' везде, где разворачиваем массив: amoCRM на пустом
# значении отдаёт не [], а null или объект — jsonb_array_elements на этом падает
# и роняет перепроекцию целиком.
_LEADS = f"""
INSERT INTO stg.leads (
    lead_id, name, price, pipeline_id, status_id, status_name,
    responsible_user_id, manager_name, is_closed, is_won, is_lost,
    created_at, updated_at, closed_at, loss_reason_id, loss_reason,
    main_contact_id, qual_status,
    utm_source, utm_medium, utm_campaign, utm_content, utm_term, referrer,
    class_raw, language_raw, product_raw, source_raw, student_name_raw)
SELECT
    l.id,
    COALESCE(l.payload->>'name', ''),
    COALESCE(etl.to_numeric(l.payload->>'price'), 0),
    COALESCE(etl.to_bigint(l.payload->>'pipeline_id'), 0),
    COALESCE(etl.to_bigint(l.payload->>'status_id'), 0),
    COALESCE(s.name, ''),
    etl.to_bigint(l.payload->>'responsible_user_id'),
    COALESCE(u.name, ''),
    COALESCE(etl.to_bigint(l.payload->>'status_id') IN ({WON_STATUS_ID}, {LOST_STATUS_ID}), false),
    COALESCE(etl.to_bigint(l.payload->>'status_id') = {WON_STATUS_ID}, false),
    COALESCE(etl.to_bigint(l.payload->>'status_id') = {LOST_STATUS_ID}, false),
    etl.to_ts(etl.to_bigint(l.payload->>'created_at')),
    etl.to_ts(etl.to_bigint(l.payload->>'updated_at')),
    etl.to_ts(etl.to_bigint(l.payload->>'closed_at')),
    etl.to_bigint(l.payload->>'loss_reason_id'),
    -- Штатный справочник приоритетнее, но на этом аккаунте он почти всегда пуст:
    -- менеджеры заполняют кастомное поле «Причина отказа».
    COALESCE(NULLIF(lr.name, ''), cf.loss_reason_custom, ''),
    -- Основной контакт: помеченный is_main, иначе первый из привязанных.
    COALESCE(
      (SELECT etl.to_bigint(c->>'id')
         FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(l.payload->'_embedded'->'contacts') = 'array'
                     THEN l.payload->'_embedded'->'contacts' ELSE '[]'::jsonb END) c
        WHERE COALESCE((c->>'is_main')::boolean, false) LIMIT 1),
      (SELECT etl.to_bigint(c->>'id')
         FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(l.payload->'_embedded'->'contacts') = 'array'
                     THEN l.payload->'_embedded'->'contacts' ELSE '[]'::jsonb END) c
        LIMIT 1)
    ),
    COALESCE(cf.qual_status, ''),
    COALESCE(cf.utm_source, ''),
    COALESCE(cf.utm_medium, ''),
    COALESCE(cf.utm_campaign, ''),
    COALESCE(cf.utm_content, ''),
    COALESCE(cf.utm_term, ''),
    COALESCE(cf.referer, cf.utm_referrer, ''),
    COALESCE(cf.class_raw, ''),
    COALESCE(cf.language_raw, ''),
    COALESCE(cf.product_raw, ''),
    COALESCE(cf.source_raw, ''),
    COALESCE(cf.student_name_raw, '')
  FROM raw.amocrm_leads l
  LEFT JOIN stg.statuses s
         ON s.pipeline_id = etl.to_bigint(l.payload->>'pipeline_id')
        AND s.status_id   = etl.to_bigint(l.payload->>'status_id')
  LEFT JOIN stg.users u
         ON u.user_id = etl.to_bigint(l.payload->>'responsible_user_id')
  LEFT JOIN stg.loss_reasons lr
         ON lr.loss_reason_id = etl.to_bigint(l.payload->>'loss_reason_id')
  LEFT JOIN LATERAL (
      SELECT
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_SOURCE}   THEN cfv->'values'->0->>'value' END) AS utm_source,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_MEDIUM}   THEN cfv->'values'->0->>'value' END) AS utm_medium,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_CAMPAIGN} THEN cfv->'values'->0->>'value' END) AS utm_campaign,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_CONTENT}  THEN cfv->'values'->0->>'value' END) AS utm_content,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_TERM}     THEN cfv->'values'->0->>'value' END) AS utm_term,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_QUAL_STATUS}  THEN cfv->'values'->0->>'value' END) AS qual_status,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_REFERER}      THEN cfv->'values'->0->>'value' END) AS referer,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_UTM_REFERRER} THEN cfv->'values'->0->>'value' END) AS utm_referrer,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_CLASS}        THEN cfv->'values'->0->>'value' END) AS class_raw,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_LANGUAGE}     THEN cfv->'values'->0->>'value' END) AS language_raw,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_PRODUCT}      THEN cfv->'values'->0->>'value' END) AS product_raw,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_LOSS_REASON}  THEN cfv->'values'->0->>'value' END) AS loss_reason_custom,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_SOURCE}       THEN cfv->'values'->0->>'value' END) AS source_raw,
        max(CASE WHEN etl.to_bigint(cfv->>'field_id') = {FIELD_STUDENT_NAME} THEN cfv->'values'->0->>'value' END) AS student_name_raw
      FROM jsonb_array_elements(
             CASE WHEN jsonb_typeof(l.payload->'custom_fields_values') = 'array'
                  THEN l.payload->'custom_fields_values' ELSE '[]'::jsonb END) cfv
  ) cf ON true
"""

# Телефон контакта берём по field_code = 'PHONE', а не по field_id: код поля
# системный и не зависит от аккаунта, в отличие от id.
_CONTACTS = f"""
INSERT INTO stg.contacts (contact_id, name, phone_e164, responsible_user_id,
                          created_at, updated_at)
SELECT c.id,
       COALESCE(c.payload->>'name', ''),
       {_PHONE_E164_SQL},
       etl.to_bigint(c.payload->>'responsible_user_id'),
       etl.to_ts(etl.to_bigint(c.payload->>'created_at')),
       etl.to_ts(etl.to_bigint(c.payload->>'updated_at'))
  FROM raw.amocrm_contacts c
  LEFT JOIN LATERAL (
      SELECT regexp_replace(
               COALESCE(
                 (SELECT cfv->'values'->0->>'value'
                    FROM jsonb_array_elements(
                           CASE WHEN jsonb_typeof(c.payload->'custom_fields_values') = 'array'
                                THEN c.payload->'custom_fields_values' ELSE '[]'::jsonb END) cfv
                   WHERE cfv->>'field_code' = 'PHONE'
                   LIMIT 1), ''),
               '\\D', '', 'g') AS digits
  ) d ON true
"""

_TASKS = """
INSERT INTO stg.tasks (task_id, text, entity_type, entity_id, responsible_user_id,
                       manager_name, complete_till, is_completed, is_overdue,
                       created_at, updated_at)
SELECT t.id,
       COALESCE(t.payload->>'text', ''),
       COALESCE(t.payload->>'entity_type', ''),
       etl.to_bigint(t.payload->>'entity_id'),
       etl.to_bigint(t.payload->>'responsible_user_id'),
       COALESCE(u.name, ''),
       etl.to_ts(etl.to_bigint(t.payload->>'complete_till')),
       COALESCE((t.payload->>'is_completed')::boolean, false),
       COALESCE(
           NOT COALESCE((t.payload->>'is_completed')::boolean, false)
           AND etl.to_ts(etl.to_bigint(t.payload->>'complete_till')) < now(),
           false),
       etl.to_ts(etl.to_bigint(t.payload->>'created_at')),
       etl.to_ts(etl.to_bigint(t.payload->>'updated_at'))
  FROM raw.amocrm_tasks t
  LEFT JOIN stg.users u ON u.user_id = etl.to_bigint(t.payload->>'responsible_user_id')
"""

# value_before/value_after у lead_status_changed:
#   [{"lead_status": {"id": <status>, "pipeline_id": <pipeline>}}]
_STAGE_CHANGES = """
INSERT INTO stg.stage_changes (event_id, lead_id, pipeline_id, status_before,
                               status_after, changed_at, changed_by)
SELECT sc.event_id,
       sc.lead_id,
       etl.to_bigint(sc.payload->'value_after'->0->'lead_status'->>'pipeline_id'),
       etl.to_bigint(sc.payload->'value_before'->0->'lead_status'->>'id'),
       etl.to_bigint(sc.payload->'value_after'->0->'lead_status'->>'id'),
       etl.to_ts(sc.changed_at),
       etl.to_bigint(sc.payload->>'created_by')
  FROM raw.amocrm_stage_changes sc
 WHERE sc.lead_id IS NOT NULL
"""

_LEAD_TAGS = """
INSERT INTO stg.lead_tags (lead_id, tag_id, tag_name)
SELECT l.id, etl.to_bigint(t->>'id'), COALESCE(t->>'name', '')
  FROM raw.amocrm_leads l,
       jsonb_array_elements(
           CASE WHEN jsonb_typeof(l.payload->'_embedded'->'tags') = 'array'
                THEN l.payload->'_embedded'->'tags' ELSE '[]'::jsonb END) t
 WHERE (t->>'id') IS NOT NULL
ON CONFLICT (lead_id, tag_id) DO NOTHING
"""

# First-touch: на пару (сделка, тег) берём САМОЕ РАННЕЕ событие добавления.
_TAG_EVENTS = """
INSERT INTO stg.tag_events (lead_id, tag_name, added_at)
SELECT lead_id, tag_name, etl.to_ts(min(added_at))
  FROM raw.amocrm_tag_events
 WHERE lead_id IS NOT NULL AND tag_name IS NOT NULL
 GROUP BY lead_id, tag_name
"""


def _reproject(conn: Connection, table: str, sql: str,
               params: dict | None = None) -> int:
    """TRUNCATE + INSERT одной таблицы stg. Вызывается внутри транзакции."""
    execute(conn, f"TRUNCATE {table}")
    execute(conn, sql, params or {})
    return int(fetch_val(conn, f"SELECT count(*) FROM {table}") or 0)


def load_dictionaries(conn: Connection) -> dict[str, int]:
    """Словари raw → stg. Строго ДО фактов: факты подставляют имена из них."""
    execute(conn, _DIM_USERS)
    execute(conn, _DIM_PIPELINES)
    execute(conn, _DIM_STATUSES, {"won": WON_STATUS_ID, "lost": LOST_STATUS_ID})
    execute(conn, _DIM_LOSS_REASONS)
    return {
        "users": int(fetch_val(conn, "SELECT count(*) FROM stg.users") or 0),
        "pipelines": int(fetch_val(conn, "SELECT count(*) FROM stg.pipelines") or 0),
        "statuses": int(fetch_val(conn, "SELECT count(*) FROM stg.statuses") or 0),
        "loss_reasons": int(fetch_val(conn, "SELECT count(*) FROM stg.loss_reasons") or 0),
    }


def load_facts(conn: Connection) -> dict[str, int]:
    """Факты raw → stg (после словарей)."""
    return {
        "leads": _reproject(conn, "stg.leads", _LEADS),
        "contacts": _reproject(conn, "stg.contacts", _CONTACTS),
        "tasks": _reproject(conn, "stg.tasks", _TASKS),
        "stage_changes": _reproject(conn, "stg.stage_changes", _STAGE_CHANGES),
        "lead_tags": _reproject(conn, "stg.lead_tags", _LEAD_TAGS),
        "tag_events": _reproject(conn, "stg.tag_events", _TAG_EVENTS),
    }


def take_deals_snapshot(conn: Connection) -> int:
    """Снимок ОТКРЫТЫХ сделок на сегодня. Идемпотентен в пределах дня.

    Нужен, чтобы ретро-правка бюджета в amoCRM не переписывала историю задним
    числом. Вызывается после перепроекции (флаг --snapshot).
    """
    execute(
        conn,
        """
        INSERT INTO stg.deals_snapshot
            (snapshot_date, lead_id, price, pipeline_id, status_id, responsible_user_id)
        SELECT current_date, lead_id, price, pipeline_id, status_id, responsible_user_id
          FROM stg.leads
         WHERE NOT is_closed
        ON CONFLICT (snapshot_date, lead_id) DO UPDATE
           SET price = EXCLUDED.price,
               pipeline_id = EXCLUDED.pipeline_id,
               status_id = EXCLUDED.status_id,
               responsible_user_id = EXCLUDED.responsible_user_id,
               snapshot_at = now()
        """,
    )
    return int(fetch_val(
        conn,
        "SELECT count(*) FROM stg.deals_snapshot WHERE snapshot_date = current_date",
    ) or 0)


def check_custom_fields(conn: Connection) -> str | None:
    """Проверка, что field_id кастомных полей ещё живы.

    Отдельная проверка нужна потому, что переезд поля в amoCRM не вызывает
    ошибки: UTM и квалификация просто становятся пустыми во ВСЕХ сделках, и
    дашборд молча показывает нули. Возвращает текст предупреждения или None.
    """
    total = int(fetch_val(conn, "SELECT count(*) FROM stg.leads") or 0)
    if total == 0:
        return None
    filled = int(fetch_val(
        conn,
        """
        SELECT count(*) FROM stg.leads
         WHERE utm_content <> '' OR utm_source <> '' OR qual_status <> ''
        """,
    ) or 0)
    if filled == 0:
        return (f"ни у одной из {total} сделок не заполнены UTM/квалификация — "
                f"вероятно, изменились field_id кастомных полей amoCRM "
                f"(ожидались {FIELD_UTM_SOURCE}, {FIELD_UTM_CONTENT}, {FIELD_QUAL_STATUS})")
    return None
