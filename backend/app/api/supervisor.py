import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, require_roles
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.schemas.supervisor import AssignIn, EscalateIn, ResolutionIn
from app.services import supervisor as service

router = APIRouter(
    prefix="/supervisor",
    tags=["supervisor"],
    dependencies=[Depends(require_roles("SUPERVISOR", "ADMIN"))],
)

SUPERVISOR = Depends(require_roles("SUPERVISOR", "ADMIN"))


def _case(row, emails: dict | None = None) -> dict:
    return {
        "id": str(row.id),
        "case_reference": row.case_reference,
        "case_type": row.case_type,
        "category": row.category,
        "status": row.status,
        "priority": row.priority,
        "assigned_agent_id": str(row.assigned_agent_id) if row.assigned_agent_id else None,
        "assigned_agent_email": (emails or {}).get(row.assigned_agent_id),
        "created_at": row.created_at.isoformat(),
    }


@router.get("/cases")
def team_cases(
    status: str | None = Query(None, max_length=24),
    unassigned: bool = Query(False),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _supervisor: User = SUPERVISOR,
    session: Session = Depends(get_session),
):
    rows, total = service.team_cases(session, status, unassigned, limit, offset)
    emails = service.assignee_emails(session, rows)
    return success(
        {
            "items": [_case(row, emails) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/agents")
def agents(_supervisor: User = SUPERVISOR, session: Session = Depends(get_session)):
    return success(
        [
            {"id": str(user.id), "email": user.email, "role": user.role.name}
            for user in service.assignable_agents(session)
        ]
    )


@router.post("/cases/{case_id}/assign", dependencies=[Depends(csrf_protect)])
def assign(
    case_id: uuid.UUID,
    payload: AssignIn,
    supervisor: User = SUPERVISOR,
    session: Session = Depends(get_session),
):
    case = service.assign(session, supervisor, case_id, payload.agent_id)
    emails = service.assignee_emails(session, [case])
    return success(_case(case, emails), "Case assigned")


@router.post("/cases/{case_id}/escalate", dependencies=[Depends(csrf_protect)])
def escalate(
    case_id: uuid.UUID,
    payload: EscalateIn,
    supervisor: User = SUPERVISOR,
    session: Session = Depends(get_session),
):
    case = service.escalate(session, supervisor, case_id, payload.reason)
    return success(_case(case), "Case escalated")


@router.post("/cases/{case_id}/resolution", dependencies=[Depends(csrf_protect)])
def resolution(
    case_id: uuid.UUID,
    payload: ResolutionIn,
    supervisor: User = SUPERVISOR,
    session: Session = Depends(get_session),
):
    case = service.decide_resolution(session, supervisor, case_id, payload.approve)
    message = "Resolution approved" if payload.approve else "Resolution sent back"
    return success(_case(case), message)
