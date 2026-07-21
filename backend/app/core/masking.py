"""Маскирование PII (решение №5). Нужно всем модулям сразу.

Правила:
* owner — видит полные ФИО и телефоны везде.
* остальные роли — маскировано ПО УМОЛЧАНИЮ.
* модуль раскрывает PII только для СВОИХ законных данных (finance → дебиторы,
  legal → ученики по договорам). Для этого модуль передаёт `reveal=True`.

Ядро само сырьё PII наружу не отдаёт (occupancy — агрегаты, alerts — счётчики),
поэтому эти примитивы предназначены прежде всего для модулей отделов.

Формы совпадают с моками контракта: «Ученик А.», «+7702•••••05».
"""
from __future__ import annotations

from app.core.schemas import Role

_BULLET = "•"


def mask_name(full_name: str | None) -> str | None:
    """«Иван Бекұлы» → «Иван Б.». None/пусто → None.

    Первое слово оставляем, каждое следующее сводим к инициалу с точкой.
    """
    if not full_name:
        return full_name
    parts = full_name.split()
    if not parts:
        return full_name
    if len(parts) == 1:
        return parts[0]
    initials = " ".join(f"{p[0]}." for p in parts[1:] if p)
    return f"{parts[0]} {initials}".strip()


def mask_phone(phone: str | None) -> str | None:
    """«+77025481105» → «+7702•••••05». Хвост из 2 цифр + префикс из 5 символов.

    Короткие/пустые значения маскируем целиком (не раскрываем длину полезного).
    """
    if not phone:
        return phone
    p = phone.strip()
    if len(p) <= 7:
        return _BULLET * len(p)
    prefix, suffix = p[:5], p[-2:]
    return f"{prefix}{_BULLET * (len(p) - 7)}{suffix}"


def should_reveal(role: Role | str, *, module_grants: bool = False) -> bool:
    """owner видит всё; остальные — только если модуль разрешил (module_grants)."""
    role_value = role.value if isinstance(role, Role) else role
    return role_value == Role.owner.value or module_grants


def apply_name(full_name: str | None, role: Role | str, *, reveal: bool = False) -> str | None:
    """Вернуть ФИО как есть, если роль/грант позволяют, иначе — маскированное."""
    return full_name if should_reveal(role, module_grants=reveal) else mask_name(full_name)


def apply_phone(phone: str | None, role: Role | str, *, reveal: bool = False) -> str | None:
    """Вернуть телефон как есть, если роль/грант позволяют, иначе — маскированный."""
    return phone if should_reveal(role, module_grants=reveal) else mask_phone(phone)
