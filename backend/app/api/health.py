from fastapi import APIRouter

from app.core.envelope import success

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    # No settings and no database: a health check that needs them cannot report a broken app.
    return success({"status": "ok"})
