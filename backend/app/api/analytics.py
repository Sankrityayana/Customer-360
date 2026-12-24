from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.envelope import success
from app.database.deps import get_session
from app.services import analytics as service

router = APIRouter(prefix="/analytics", tags=["analytics"])

# Agents see their own queue; the whole board is a supervisor's view.
VIEWER = require_roles("SUPERVISOR", "ADMIN")


@router.get("/summary")
def summary(_viewer=Depends(VIEWER), session: Session = Depends(get_session)):
    return success(service.summary(session))
