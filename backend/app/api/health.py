"""Health-check. Монтируется в корень (/health), не под /api."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.db import ping

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, object]:
    db_ok = False
    try:
        db_ok = ping()
    except Exception:  # noqa: BLE001 — health не должен падать 500
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "db": db_ok}
