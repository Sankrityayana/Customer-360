import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, require_roles
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.schemas.agent import MessageIn, StatusIn
from app.services import agent as service

# One gate for the whole module: no agent route can be added without a role check.
router = APIRouter(
    prefix="/agent",
    tags=["agent"],
    dependencies=[Depends(require_roles("AGENT", "SUPERVISOR", "ADMIN"))],
)

AGENT = Depends(require_roles("AGENT", "SUPERVISOR", "ADMIN"))


def _case(row, agent: User) -> dict:
    return {
        "id": str(row.id),
        "case_reference": row.case_reference,
        "case_type": row.case_type,
        "category": row.category,
        "status": row.status,
        "priority": row.priority,
        "assigned_to_me": row.assigned_agent_id == agent.id,
        "created_at": row.created_at.isoformat(),
    }


def _message(row) -> dict:
    return {
        "id": str(row.id),
        "body": row.body,
        "is_internal": row.is_internal,
        "kind": row.kind,
        "created_at": row.created_at.isoformat(),
    }


@router.get("/queue")
def get_queue(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    rows, total = service.queue(session, limit=limit, offset=offset)
    return success(
        {
            "items": [_case(row, agent) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/cases")
def my_cases(
    status: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    rows, total = service.assigned_to(session, agent, status=status, limit=limit, offset=offset)
    return success(
        {
            "items": [_case(row, agent) for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@router.post("/cases/{case_id}/claim", dependencies=[Depends(csrf_protect)])
def claim_case(
    case_id: uuid.UUID,
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    case = service.claim(session, case_id, agent)
    return success(_case(case, agent), "Case claimed")


@router.get("/cases/{case_id}")
def case_detail(
    case_id: uuid.UUID,
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    detail = service.detail_for_agent(session, case_id, agent)
    return success(
        {
            "case": _case(detail["case"], agent),
            "history": [
                {
                    "action": row.action,
                    "old_status": row.old_status,
                    "new_status": row.new_status,
                    "created_at": row.created_at.isoformat(),
                }
                for row in detail["history"]
            ],
            "messages": [_message(row) for row in detail["messages"]],
        }
    )


@router.patch("/cases/{case_id}/status", dependencies=[Depends(csrf_protect)])
def change_status(
    case_id: uuid.UUID,
    payload: StatusIn,
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    case = service.move(session, case_id, payload.status, agent)
    return success(_case(case, agent), "Status updated")


@router.post("/cases/{case_id}/messages", status_code=201, dependencies=[Depends(csrf_protect)])
def add_message(
    case_id: uuid.UUID,
    payload: MessageIn,
    agent: User = AGENT,
    session: Session = Depends(get_session),
):
    message = service.add_message(session, case_id, agent, payload.body, payload.is_internal)
    return success(_message(message), "Note added")
