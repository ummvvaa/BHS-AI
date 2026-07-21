"""SQL-запросы модуля commerce (только чтение из core). Параметры: :date_from/:date_to
(границы периода), :hours (порог холодного лида). Форма результатов — в service.py."""
from __future__ import annotations

# Воронка: сколько РАЗНЫХ сделок (созданных в периоде) вошло в каждую стадию.
FUNNEL_REACHED = """
SELECT s.id, s.name, s.sort_order, s.is_won, s.is_lost,
       count(DISTINCT sc.deal_id) FILTER (
           WHERE d.created_at::date BETWEEN :date_from AND :date_to
       ) AS reached
FROM core.dim_stage s
LEFT JOIN core.fct_stage_change sc ON sc.to_stage_id = s.id
LEFT JOIN core.fct_deal d ON d.id = sc.deal_id
GROUP BY s.id, s.name, s.sort_order, s.is_won, s.is_lost
ORDER BY s.sort_order
"""

# Среднее время в стадии (дни): от входа в стадию до следующего перехода.
FUNNEL_AVG_DAYS = """
WITH sc AS (
    SELECT sc.to_stage_id, sc.changed_at,
           lead(sc.changed_at) OVER (PARTITION BY sc.deal_id ORDER BY sc.changed_at) AS next_at
    FROM core.fct_stage_change sc
    JOIN core.fct_deal d ON d.id = sc.deal_id
    WHERE d.created_at::date BETWEEN :date_from AND :date_to
)
SELECT to_stage_id,
       avg(EXTRACT(EPOCH FROM (next_at - changed_at)) / 86400.0) AS avg_days
FROM sc
WHERE next_at IS NOT NULL
GROUP BY to_stage_id
"""

# Каналы: лиды/договоры по сделкам периода.
CHANNELS_DEALS = """
SELECT ch.id, ch.code, ch.title, ch.is_paid,
       count(d.id) FILTER (WHERE d.created_at::date BETWEEN :date_from AND :date_to) AS leads,
       count(d.id) FILTER (WHERE d.status = 'won'
                             AND d.created_at::date BETWEEN :date_from AND :date_to) AS contracts
FROM core.dim_channel ch
LEFT JOIN core.fct_deal d ON d.channel_id = ch.id
GROUP BY ch.id, ch.code, ch.title, ch.is_paid
ORDER BY leads DESC, ch.code
"""

# Расход по каналам (через кампании) за период.
CHANNELS_SPEND = """
SELECT ca.channel_id, sum(a.spend) AS spend
FROM core.fct_ad_spend a
JOIN core.dim_campaign ca ON ca.id = a.campaign_id
WHERE a.date_day BETWEEN :date_from AND :date_to
GROUP BY ca.channel_id
"""

# Причины проигрыша.
LOSS_REASONS = """
SELECT loss_reason AS reason, count(*) AS count
FROM core.fct_deal
WHERE status = 'lost' AND loss_reason IS NOT NULL
  AND created_at::date BETWEEN :date_from AND :date_to
GROUP BY loss_reason
ORDER BY count DESC
"""

# Менеджеры: сделки/выигрыши за период.
MANAGERS_DEALS = """
SELECT m.id, m.full_name,
       count(d.id) FILTER (WHERE d.created_at::date BETWEEN :date_from AND :date_to) AS deals,
       count(d.id) FILTER (WHERE d.status = 'won'
                             AND d.created_at::date BETWEEN :date_from AND :date_to) AS won
FROM core.dim_manager m
LEFT JOIN core.fct_deal d ON d.manager_id = m.id
GROUP BY m.id, m.full_name
ORDER BY deals DESC, m.full_name
"""

# Скорость первого ответа: на первое входящее — первое исходящее после него.
FIRST_RESPONSE = """
WITH first_in AS (
    SELECT contact_id, min(sent_at) AS first_in_at
    FROM core.fct_message
    WHERE direction = 'in' AND sent_at::date BETWEEN :date_from AND :date_to
    GROUP BY contact_id
),
first_out AS (
    SELECT fi.contact_id, fi.first_in_at, min(m.sent_at) AS first_out_at
    FROM first_in fi
    JOIN core.fct_message m
      ON m.contact_id = fi.contact_id AND m.direction = 'out' AND m.sent_at >= fi.first_in_at
    GROUP BY fi.contact_id, fi.first_in_at
)
SELECT fo.contact_id,
       c.phone_normalized AS phone,
       EXTRACT(EPOCH FROM (fo.first_out_at - fo.first_in_at)) / 60.0 AS minutes,
       (SELECT m2.manager_id FROM core.fct_message m2
         WHERE m2.contact_id = fo.contact_id AND m2.direction = 'out'
           AND m2.sent_at = fo.first_out_at
         ORDER BY m2.id LIMIT 1) AS manager_id
FROM first_out fo
JOIN core.dim_contact c ON c.id = fo.contact_id
ORDER BY minutes DESC
"""

# Имена менеджеров (для by_manager avg).
MANAGER_NAMES = "SELECT id, full_name FROM core.dim_manager"

# Кол-во сделок в произвольном диапазоне (для new_leads + delta).
DEALS_COUNT_RANGE = """
SELECT count(*) FROM core.fct_deal
WHERE created_at::date BETWEEN :date_from AND :date_to
"""

# Конверсия лид→договор за период.
CONVERSION = """
SELECT count(*) AS leads,
       count(*) FILTER (WHERE status = 'won') AS won
FROM core.fct_deal
WHERE created_at::date BETWEEN :date_from AND :date_to
"""

# Рекламный расход и число договоров с платных каналов за период (для CAC).
AD_SPEND_TOTAL = """
SELECT
  (SELECT COALESCE(sum(spend), 0) FROM core.fct_ad_spend
     WHERE date_day BETWEEN :date_from AND :date_to) AS spend,
  (SELECT count(*) FROM core.fct_deal d
     JOIN core.dim_channel ch ON ch.id = d.channel_id
    WHERE d.status = 'won' AND ch.is_paid
      AND d.created_at::date BETWEEN :date_from AND :date_to) AS paid_contracts
"""

# Холодные лиды: открытые сделки, чьё первое входящее не отвечено за :hours и старше :hours.
COLD_LEADS_COUNT = """
WITH first_in AS (
    SELECT contact_id, min(sent_at) AS first_in_at
    FROM core.fct_message WHERE direction = 'in'
    GROUP BY contact_id
),
answered AS (
    SELECT fi.contact_id, fi.first_in_at,
           EXISTS (
               SELECT 1 FROM core.fct_message m
               WHERE m.contact_id = fi.contact_id AND m.direction = 'out'
                 AND m.sent_at >= fi.first_in_at
                 AND m.sent_at <= fi.first_in_at + :hours * interval '1 hour'
           ) AS is_answered
    FROM first_in fi
)
SELECT count(DISTINCT a.contact_id) AS cold
FROM answered a
JOIN core.fct_deal d ON d.contact_id = a.contact_id AND d.status = 'open'
WHERE a.is_answered = false
  AND a.first_in_at < now() - :hours * interval '1 hour'
"""
