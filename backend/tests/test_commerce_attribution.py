"""Тесты тег-атрибуции коммерции — самой хрупкой части переноса.

Атрибуция определяет, какому каналу достанется лид, а значит и CAC/ROAS. При
этом она зависит от словаря, который правится БЕЗ деплоя — то есть меняется
чаще, чем код. Поэтому проверяем не реализацию, а бизнес-правила из
decisions.md §8: как разрешается канал, что органика уточняется со-тегом, что
служебные теги не превращаются в креативы.

Тесты идут в транзакции с откатом — база остаётся нетронутой.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core.db import engine


@pytest.fixture()
def conn():
    """Соединение с откатом в конце: тестовые сделки не остаются в базе."""
    connection = engine.connect()
    transaction = connection.begin()
    try:
        yield connection
    finally:
        transaction.rollback()
        connection.close()


def _make_lead(conn, lead_id: int, tags: list[tuple[int, str]], utm_content: str = ""):
    conn.execute(
        text("INSERT INTO stg.leads (lead_id, name, utm_content) "
             "VALUES (:id, :name, :utm)"),
        {"id": lead_id, "name": f"лид {lead_id}", "utm": utm_content},
    )
    for tag_id, tag_name in tags:
        conn.execute(
            text("INSERT INTO stg.lead_tags (lead_id, tag_id, tag_name) "
                 "VALUES (:lead, :tag_id, :tag_name)"),
            {"lead": lead_id, "tag_id": tag_id, "tag_name": tag_name},
        )


def _attribution(conn, lead_id: int) -> dict:
    row = conn.execute(
        text("SELECT channel, targetolog, goal, creative "
             "FROM commerce.lead_attribution WHERE lead_id = :id"),
        {"id": lead_id},
    ).mappings().first()
    return dict(row) if row else {}


def test_channel_from_tag(conn):
    _make_lead(conn, 900001, [(1, "tilda")])
    assert _attribution(conn, 900001)["channel"] == "target_landing"


def test_organic_without_cotag_is_referral(conn):
    """Органический номер без со-тега — это и есть определение сарафана."""
    _make_lead(conn, 900002, [(8, "WZ (77477778664)")])
    assert _attribution(conn, 900002)["channel"] == "referral"


def test_organic_with_cotag_is_refined(conn):
    """Со-тег УТОЧНЯЕТ органику, а не конкурирует с ней за канал."""
    _make_lead(conn, 900003, [(8, "WZ (77477778664)"), (9, "БИО инста")])
    assert _attribution(conn, 900003)["channel"] == "insta_bio"


def test_no_tags_is_untagged(conn):
    """Лид без тегов не исчезает: иначе Σ по каналам не сойдётся с числом лидов."""
    _make_lead(conn, 900004, [])
    assert _attribution(conn, 900004)["channel"] == "untagged"


def test_first_touch_wins_over_priority(conn):
    """Два канальных тега → побеждает появившийся раньше, а не более приоритетный."""
    _make_lead(conn, 900005, [(1, "tilda"), (11, "WZ (77064489431)")])
    conn.execute(text(
        "INSERT INTO stg.tag_events (lead_id, tag_name, added_at) VALUES "
        "(900005, 'WZ (77064489431)', '2026-07-05 10:00+05'), "
        "(900005, 'tilda',            '2026-07-06 10:00+05')"))
    assert _attribution(conn, 900005)["channel"] == "target_whatsapp"


def test_goal_matched_by_prefix(conn):
    """«ДОД<дата>» — семейство тегов: точный словарь ловил бы только известные."""
    _make_lead(conn, 900006, [(1, "tilda"), (5, "ДОД28.07")])
    assert _attribution(conn, 900006)["goal"] == "ДОД"


def test_service_tags_never_become_creatives(conn):
    """Стоп-лист: «Школа»/«merged» — служебные, креативом им становиться нельзя."""
    _make_lead(conn, 900007, [(11, "WZ (77064489431)"), (6, "Школа"), (12, "merged")])
    assert _attribution(conn, 900007)["creative"] is None


def test_unknown_tag_on_whatsapp_is_creative(conn):
    """На WhatsApp имя креатива приходит именно тегом вне словаря."""
    _make_lead(conn, 900008, [(11, "WZ (77064489431)"), (7, "Креатив Ватцап")])
    assert _attribution(conn, 900008)["creative"] == "Креатив Ватцап"


def test_creative_on_landing_comes_from_utm(conn):
    """На лендинге креатив — из utm_content, а не из случайного тега."""
    _make_lead(conn, 900009, [(1, "tilda"), (99, "случайный тег")],
               utm_content="кр-лендинг-01")
    assert _attribution(conn, 900009)["creative"] == "кр-лендинг-01"


def test_incomplete_won_flags_missing_fields(conn):
    """Успешка с пустым ФИО/классом/языком попадает в список к дозаполнению."""
    import datetime as dt

    from app.core.schemas import Period
    from app.modules.commerce.service import incomplete_won

    # Школьная успешка в воронке скоупа (Отдел продаж), класс/язык есть, ФИО нет.
    conn.execute(text(
        "INSERT INTO stg.leads (lead_id, name, pipeline_id, status_id, is_closed, is_won, "
        "price, closed_at, product_raw, class_raw, language_raw, student_name_raw) "
        "VALUES (900100, 'тест', 10838130, 142, true, true, 100000, "
        "'2026-07-10', 'Школа BHS', '9', 'Русский', '')"))
    result = incomplete_won(conn, Period(date_from=dt.date(2026, 7, 1),
                                         date_to=dt.date(2026, 7, 31)))
    row = next((d for d in result["incomplete_won"] if d["lead_id"] == 900100), None)
    assert row is not None
    assert row["missing"] == ["ФИО ученика"]
    assert "/leads/detail/900100" in (row["url"] or "")


def test_complete_won_not_flagged(conn):
    """Полностью заполненная успешка в список НЕ попадает."""
    import datetime as dt

    from app.core.schemas import Period
    from app.modules.commerce.service import incomplete_won

    conn.execute(text(
        "INSERT INTO stg.leads (lead_id, name, pipeline_id, status_id, is_closed, is_won, "
        "price, closed_at, product_raw, class_raw, language_raw, student_name_raw) "
        "VALUES (900101, 'тест', 10838130, 142, true, true, 100000, "
        "'2026-07-10', 'Школа BHS', '10', 'Казахский', 'Иванов Иван')"))
    result = incomplete_won(conn, Period(date_from=dt.date(2026, 7, 1),
                                         date_to=dt.date(2026, 7, 31)))
    assert all(d["lead_id"] != 900101 for d in result["incomplete_won"])


def test_targetolog_is_separate_dimension(conn):
    """Тег таргетолога не должен отбирать канал у канального тега."""
    _make_lead(conn, 900010, [(1, "tilda"), (20, "fb_lara")])
    result = _attribution(conn, 900010)
    assert result["channel"] == "target_landing"
    assert result["targetolog"] == "Лара"
