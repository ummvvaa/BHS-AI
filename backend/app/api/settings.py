"""Настройки — кросс-сквозные ручки ядра (роли: owner).

GET /api/settings/integrations, GET /api/settings/roles.
Ядро держит /api/settings/* за собой — отдельного модуля `settings` нет
(decisions.md, конвенция модулей).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Connection

from app.core.db import fetch_all, get_conn
from app.core.schemas import Role, User, iso_z
from app.core.security import require_role
from app.core.sync import KNOWN_SOURCES

router = APIRouter(tags=["settings"])

# Матрица ролей для MVP — статический конфиг (форма из api-contract.md).
# Единый источник правды по тому, какие РАЗДЕЛЫ видит роль (это про модули
# UI, не про блоки дашборда — те живут в core/dashboard.py).
ROLE_MODULES: dict[str, list[str]] = {
    Role.owner.value:      ["dashboard", "commerce", "finance", "legal", "settings"],
    Role.commercial.value: ["dashboard", "commerce"],
    Role.finance.value:    ["dashboard", "finance"],
    Role.legal.value:      ["dashboard", "legal"],
}


@router.get("/settings/integrations", dependencies=[Depends(require_role(Role.owner))])
def integrations(conn: Connection = Depends(get_conn)) -> dict[str, Any]:
    """Статус интеграций. Выводится из ленты raw.sync_run:

    источник, по которому был хоть один запуск → `connected` + last_sync
    (finished_at последнего запуска); иначе → `not_configured` + null.
    Канонический список источников — KNOWN_SOURCES (решение №4).
    """
    rows = fetch_all(
        conn,
        """
        SELECT source, max(finished_at) AS last_sync
        FROM raw.sync_run
        WHERE finished_at IS NOT NULL
        GROUP BY source
        """,
    )
    last_by_source = {r["source"]: r["last_sync"] for r in rows}

    result = []
    for source in KNOWN_SOURCES:
        last_sync = last_by_source.get(source)
        result.append(
            {
                "source": source,
                "status": "connected" if last_sync is not None else "not_configured",
                "last_sync": iso_z(last_sync),
            }
        )
    return {"integrations": result}


@router.get("/settings/roles", dependencies=[Depends(require_role(Role.owner))])
def roles() -> dict[str, Any]:
    return {
        "roles": [
            {"role": role, "modules": modules}
            for role, modules in ROLE_MODULES.items()
        ]
    }
