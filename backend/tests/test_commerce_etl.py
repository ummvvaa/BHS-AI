"""Тесты предохранителей ETL и «честных null» слоя метрик.

Проверяются два класса ошибок, которые дороже всего исправлять постфактум:
массовое удаление данных по сбойной выгрузке и выдуманные числа в отчётах.
Обе проверки — на чистых функциях, без БД и без сети.
"""
from __future__ import annotations

import base64
import json
import time

from app.modules.commerce.config import CommerceSettings
from app.modules.commerce.etl.http import token_expires_in_days
from app.modules.commerce.etl.raw_loaders import stale_lead_ids
from app.modules.commerce.service import _div, _pct, _verdict


def _settings(**overrides) -> CommerceSettings:
    """Настройки БЕЗ чтения .env: иначе тест зависел бы от машины разработчика.

    Именно так и поймали: реальный META_AD_ACCOUNTS из .env перебивал значение,
    переданное в тест, и проверка обратной совместимости «проходила» вхолостую.
    """
    return CommerceSettings(_env_file=None, **overrides)


# ── Предохранитель сверки ───────────────────────────────────────────────────

def test_stale_ids_found_when_few():
    """Пропавшие сделки в пределах порога — удаляем (это реальные удаления)."""
    raw_ids = set(range(1000))
    api_ids = raw_ids - {5, 7, 9}
    stale, reason = stale_lead_ids(raw_ids, api_ids)
    assert stale == {5, 7, 9}
    assert reason is None


def test_mass_deletion_is_refused():
    """Пропала половина сделок — это не удаление, а неполная выгрузка API."""
    raw_ids = set(range(1000))
    api_ids = set(range(500))
    stale, reason = stale_lead_ids(raw_ids, api_ids)
    assert stale == set()
    assert reason is not None and "неполная выгрузка" in reason


def test_floor_protects_small_datasets():
    """На маленькой базе 5% дали бы порог в пару строк — работает нижний предел 50."""
    raw_ids = set(range(100))
    api_ids = raw_ids - set(range(40))       # 40 пропавших: > 5%, но < 50
    stale, reason = stale_lead_ids(raw_ids, api_ids)
    assert reason is None
    assert len(stale) == 40


# ── Честные null в метриках ─────────────────────────────────────────────────

def test_div_returns_none_not_zero():
    """Нет расхода или нет продаж → CAC неизвестен. Ноль читался бы как «бесплатно»."""
    assert _div(None, 5) is None
    assert _div(1000.0, 0) is None
    assert _div(1000.0, 4) == 250.0


def test_pct_survives_zero_denominator():
    assert _pct(0, 0) == 0.0
    assert _pct(3, 12) == 25.0


def test_unknown_spend_is_no_data_not_free():
    """Неизвестный расход — 'no_data', ни в коем случае не 'free'."""
    assert _verdict(spend_kzt=None, cac=None, contracts=3) == "no_data"


def test_zero_spend_is_free():
    assert _verdict(spend_kzt=0.0, cac=None, contracts=0) == "free"


def test_spend_without_contracts_is_expensive():
    """Деньги потрачены, договоров нет — худший результат, а не «нет данных»."""
    assert _verdict(spend_kzt=350_000.0, cac=None, contracts=0) == "expensive"


def test_cheap_channel_is_effective():
    assert _verdict(spend_kzt=1000.0, cac=1.0, contracts=5) == "effective"


# ── Несколько рекламных кабинетов Meta ──────────────────────────────────────

def test_accounts_share_common_token():
    """Кабинеты одного БП живут на общем токене."""
    settings = _settings(meta_token="SHARED", meta_ad_accounts="act_111,act_222")
    assert settings.meta_accounts == [("111", "SHARED"), ("222", "SHARED")]


def test_account_can_carry_own_token():
    """Кабинет чужого БП — со своим токеном: общий туда не пустят."""
    settings = _settings(meta_token="SHARED", meta_ad_accounts="111,222:OWN")
    assert settings.meta_accounts == [("111", "SHARED"), ("222", "OWN")]


def test_account_token_can_reference_env_var(monkeypatch):
    """Токен второго БП лежит своей строкой в .env, а не внутри списка кабинетов."""
    monkeypatch.setenv("META_TOKEN_2", "TOKEN_BM2")
    settings = _settings(meta_token="BM1",
                                meta_ad_accounts="act_111,act_222:env:META_TOKEN_2")
    assert settings.meta_accounts == [("111", "BM1"), ("222", "TOKEN_BM2")]


def test_missing_env_reference_falls_back_to_common_token():
    """Ссылка на несуществующую переменную не должна давать пустой токен."""
    settings = _settings(meta_token="BM1",
                                meta_ad_accounts="act_333:env:NO_SUCH_VAR")
    assert settings.meta_accounts == [("333", "BM1")]


def test_account_id_normalised():
    """`act_123` и `123` — один кабинет: иначе он попал бы в raw дважды."""
    settings = _settings(meta_token="T", meta_ad_accounts="act_123")
    other = _settings(meta_token="T", meta_ad_accounts="123")
    assert settings.meta_accounts == other.meta_accounts


def test_single_account_setting_still_works():
    """Старый META_AD_ACCOUNT_ID не должен ломаться после перехода на список."""
    settings = _settings(meta_token="T", meta_ad_account_id="act_999")
    assert settings.meta_accounts == [("999", "T")]
    assert settings.meta_live


def test_no_token_means_not_live():
    """Кабинет без токена не считается подключённым — иначе синк пойдёт вслепую."""
    assert not _settings(meta_token="", meta_ad_accounts="act_111").meta_live


# ── Мониторинг срока JWT ────────────────────────────────────────────────────

def _fake_jwt(exp_ts: int) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": exp_ts}).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def test_token_expiry_is_read():
    assert token_expires_in_days(_fake_jwt(int(time.time()) + 30 * 86400)) in (29, 30)


def test_broken_token_is_not_an_error():
    """Нечитаемый ключ — не повод ронять синк: просто не предупреждаем о сроке."""
    assert token_expires_in_days("не-jwt-вовсе") is None
    assert token_expires_in_days("a.b.c") is None
    assert token_expires_in_days("") is None
