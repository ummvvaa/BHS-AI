# Расписание синхронизации коммерции (systemd)

Перенос расписания боевой системы amoCRM+Meta. Три независимых таймера — так
задумано: сбой одного не блокирует остальные.

| Таймер | Когда | Что делает |
|---|---|---|
| `bhs-commerce-etl` | ежечасно в `:05` | инкремент по водяным знакам: amoCRM (сделки, контакты, задачи, события статусов и тегов, удаления) + Meta (расход, курс) → `raw` → `stg` → `mart` → `core` |
| `bhs-commerce-snapshot` | `23:55` | снимок открытых сделок в `stg.deals_snapshot` |
| `bhs-commerce-reconcile` | `03:30` | сверка id сделок с API — подметает удаления, потерянные событиями |

## Установка

```bash
sudo cp deploy/systemd/*.service deploy/systemd/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bhs-commerce-etl.timer \
                           bhs-commerce-snapshot.timer \
                           bhs-commerce-reconcile.timer
systemctl list-timers 'bhs-commerce-*'
```

Пути в юнитах (`/opt/bhs-ai`, пользователь `bhs`) правятся под сервер.

## Надёжность — что уже заложено в сам ETL

* **Advisory-lock Postgres.** Второй прогон, стартовавший поверх идущего, выходит
  без работы и с кодом 0 — это не ошибка, следующий тик подхватит.
* **Graceful degradation.** Упавший источник (нет сети, 5xx, протух ключ) не роняет
  остальные: `stg`/`mart` всё равно пересобираются из того, что уже лежит в `raw`.
* **Но это не «тихий успех».** Любой сбой → ненулевой код возврата + алёрт. Тихо
  деградировавший ETL опаснее упавшего: дашборд продолжает показывать вчерашние
  числа как сегодняшние.
* **Мониторинг ключа.** За 14 дней до истечения JWT amoCRM прогон начинает
  предупреждать (`AMOCRM_TOKEN`).

## Куда смотреть при разборе

```bash
journalctl -u bhs-commerce-etl.service -n 100 --no-pager   # логи прогона
```

```sql
SELECT * FROM etl.health;                    -- SLA по каждой сущности: OK / STALE / FAILED
SELECT * FROM raw.sync_run ORDER BY id DESC LIMIT 20;   -- лента прогонов (её же отдаёт /api/sync/status)
SELECT * FROM commerce.unknown_tags;         -- теги, которых нет в словаре атрибуции
```

`etl.health` показывает `STALE`, когда сущность не обновлялась дольше своего
`sla_minutes` (часовые — 90 мин, суточные словари — 26 ч).

## Алёрты

Канал доставки пока не подключён: уведомления владельцу пойдут через WhatsApp
(Wazzup), а он заводится вебхуком после MVP. До тех пор алёрт — запись уровня
ERROR в журнал (`app.modules.commerce.etl.alerts`) плюс строка в `raw.sync_run`.
