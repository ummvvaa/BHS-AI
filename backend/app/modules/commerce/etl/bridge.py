"""Мост коммерция → core: контакты (E.164) и ученики из выигранных сделок.

Единственное место, где модуль пишет в core. Смысл: core — кросс-доменный слой,
через него коммерция стыкуется с финансами (по контакту/ученику) и кормит
occupancy, который считает ядро (decisions.md §3).

Ключ связывания систем — нормализованный телефон E.164 (см. core/phone.py и
комментарий к core.dim_contact в 001_init).

Класс ученика менеджер заполняет в карточке после квалификации: поля «Класс»
(742681) и «Язык обучения» (827716), найдены разведкой на живом аккаунте и
спроецированы в stg.leads (миграция 010). Отсюда class_id → occupancy.

Ученик остаётся БЕЗ класса, если в карточке класс вне 8–11 (5/6/7, «колледж»)
или не заполнен язык: приписать его в чужую параллель нельзя — occupancy
главная метрика школы. Сколько таких — видно в счётчике without_class.
"""
from __future__ import annotations

import logging

from sqlalchemy.engine import Connection

from app.core.db import execute, fetch_val

logger = logging.getLogger(__name__)


# ── Контакты ────────────────────────────────────────────────────────────────

_UPSERT_CONTACTS = """
INSERT INTO core.dim_contact (phone_normalized, full_name, updated_at)
SELECT c.phone_e164, max(c.name), now()
  FROM stg.contacts c
 WHERE c.phone_e164 <> ''
 GROUP BY c.phone_e164
ON CONFLICT (phone_normalized) DO UPDATE
   SET full_name = COALESCE(NULLIF(EXCLUDED.full_name, ''), core.dim_contact.full_name),
       updated_at = now()
"""

# Маппинг «контакт amoCRM → человек в core». Нужен, чтобы связать сделку с
# контактом, не таская телефон по всем запросам.
_UPSERT_EXTERNAL_IDS = """
INSERT INTO core.contact_external_id (source, external_id, contact_id)
SELECT 'amocrm', c.contact_id::text, dc.id
  FROM stg.contacts c
  JOIN core.dim_contact dc ON dc.phone_normalized = c.phone_e164
 WHERE c.phone_e164 <> ''
ON CONFLICT (source, external_id) DO UPDATE
   SET contact_id = EXCLUDED.contact_id
"""


def sync_contacts(conn: Connection) -> int:
    """Контакты amoCRM → core.dim_contact + маппинг внешних id."""
    execute(conn, _UPSERT_CONTACTS)
    execute(conn, _UPSERT_EXTERNAL_IDS)
    return int(fetch_val(conn, "SELECT count(*) FROM core.dim_contact") or 0)


# ── Ученики ─────────────────────────────────────────────────────────────────

# Кто считается поступившим — определено ОДНОЙ вью commerce.school_won_leads
# (миграция 011: воронки школы + правило по «Продукту»). И заведение ученика, и
# снятие статуса смотрят в неё: иначе ужесточение правила оставило бы в core
# «зависших» enrolled, которых уже никто не пересчитывает.
SCHOOL_LEADS = "commerce.school_won_leads"

# Класс ученика: менеджер заполняет «Класс» и «Язык обучения» в карточке.
# core.dim_class знает только 8–11 (CHECK в 001_init) — набор идёт в эти
# параллели. Класс вне диапазона (5, 6, 7, «колледж») или незаполненный язык →
# class_id остаётся NULL: лучше честно не привязать, чем приписать не туда.
_CLASS_JOIN = """
  LEFT JOIN LATERAL (
      SELECT c.id
        FROM core.dim_class c
       WHERE c.grade = CASE WHEN l.class_raw ~ '^[0-9]+$'
                            THEN l.class_raw::int END
         AND c.stream = CASE lower(btrim(l.language_raw))
                             WHEN 'казахский' THEN 'kaz'
                             WHEN 'русский'   THEN 'rus'
                        END
       ORDER BY c.academic_year DESC     -- текущий набор, а не прошлые годы
       LIMIT 1
  ) cls ON true
"""

# Выигранная сделка → ученик со статусом enrolled. Родитель — контакт сделки.
# Имя ученика: поле «ФИО ученика» в карточке, иначе название сделки.
_UPSERT_STUDENTS = f"""
INSERT INTO core.dim_student (full_name, parent_contact_id, class_id, academic_year,
                              status, enrolled_at, amocrm_lead_id)
SELECT COALESCE(NULLIF(l.student_name_raw, ''), l.name),
       cei.contact_id,
       cls.id,
       (SELECT c.academic_year FROM core.dim_class c WHERE c.id = cls.id),
       'enrolled',
       (l.closed_at AT TIME ZONE 'Asia/Almaty')::date,
       l.lead_id
  FROM {SCHOOL_LEADS} l
  LEFT JOIN core.contact_external_id cei
         ON cei.source = 'amocrm'
        AND cei.external_id = l.main_contact_id::text
  {_CLASS_JOIN}
ON CONFLICT (amocrm_lead_id) WHERE amocrm_lead_id IS NOT NULL DO UPDATE
   SET full_name         = EXCLUDED.full_name,
       parent_contact_id = COALESCE(EXCLUDED.parent_contact_id,
                                    core.dim_student.parent_contact_id),
       class_id          = EXCLUDED.class_id,
       academic_year     = EXCLUDED.academic_year,
       enrolled_at       = EXCLUDED.enrolled_at,
       status            = 'enrolled'
"""

# Сделка перестала быть школьной выигранной (переоткрыли, сменили продукт на
# лагерь, воронку вывели из скоупа) → ученик уходит из enrolled, иначе
# occupancy завышается навсегда.
_DEMOTE_STUDENTS = f"""
UPDATE core.dim_student s
   SET status = 'left'
 WHERE s.amocrm_lead_id IS NOT NULL
   AND s.status = 'enrolled'
   AND NOT EXISTS (SELECT 1 FROM {SCHOOL_LEADS} l
                    WHERE l.lead_id = s.amocrm_lead_id)
"""


def sync_students(conn: Connection) -> dict[str, int]:
    """Выигранные сделки → core.dim_student (enrolled). Идемпотентно.

    Возвращает счётчики, включая число учеников без класса — это прямой индикатор
    того, что occupancy показывает меньше реального.
    """
    execute(conn, _UPSERT_STUDENTS)
    execute(conn, _DEMOTE_STUDENTS)

    enrolled = int(fetch_val(
        conn,
        "SELECT count(*) FROM core.dim_student WHERE status = 'enrolled'") or 0)
    without_class = int(fetch_val(
        conn,
        """
        SELECT count(*) FROM core.dim_student
         WHERE status = 'enrolled' AND class_id IS NULL
        """) or 0)

    if without_class:
        logger.warning(
            "commerce/bridge: %d учеников без класса — occupancy их не увидит. "
            "Причина: в карточке класс вне диапазона 8–11 (5/6/7/«колледж») либо "
            "не заполнен язык обучения. Разбор: SELECT class_raw, language_raw, "
            "count(*) FROM stg.leads WHERE is_won GROUP BY 1,2;", without_class)

    return {"enrolled": enrolled, "without_class": without_class}


def sync_all(conn: Connection) -> dict[str, int]:
    """Полный мост. Порядок важен: ученик ссылается на контакт."""
    contacts = sync_contacts(conn)
    students = sync_students(conn)
    return {"contacts": contacts, **students}
