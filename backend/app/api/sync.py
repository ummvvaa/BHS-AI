"""Синхронизация — лента запусков ETL (роль: owner — эксплуатация, не данные отдела).

GET /api/sync/status — читает raw.sync_run.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.engine import Connection

from app.core.db import fetch_all, get_conn
from app.core.schemas import Role, iso_z
from app.core.security import require_role

router = APIRouter(tags=["sync"])


@router.get("/sync/status", dependencies=[Depends(require_role(Role.owner))])
def status(
    conn: Connection = Depends(get_conn),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    rows = fetch_all(
        conn,
        """
        SELECT source, status, finished_at, rows_read
        FROM raw.sync_run
        ORDER BY started_at DESC
        LIMIT :limit
        """,
        {"limit": limit},
    )
    runs = [
        {
            "source": r["source"],
            "status": r["status"],
            "finished_at": iso_z(r["finished_at"]),
            "rows_read": r["rows_read"],
        }
        for r in rows
    ]
    return {"runs": runs}
