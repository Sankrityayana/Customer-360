import uuid

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, current_user
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.schemas.case import CaseCreate, CasePage
from app.services import cases as service
from app.services import customers as customer_service

router = APIRouter(prefix="/cases", tags=["cases"])


def _out(case) -> dict:
    return {
        "id": str(case.id),
        "case_reference": case.case_reference,
        "case_type": case.case_type,
        "category": case.category,
        "status": case.status,
        "priority": case.priority,
        "description": case.description,
        "transaction_id": str(case.transaction_id) if case.transaction_id else None,
        "created_at": case.created_at.isoformat(),
    }


@router.post("", status_code=201, dependencies=[Depends(csrf_protect)])
def create_case(
    payload: CaseCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    body = payload.model_dump(mode="json")

    if idempotency_key:
        stored = service.replay(session, user, idempotency_key, body)
        if stored is not None:
            # A retry returns the original answer, not a second case.
            response.status_code = 200
            return stored

    customer_id = customer_service.customer_id_for(session, user)
    case = service.create(
        session,
        user,
        customer_id,
        case_type=payload.case_type,
        category=payload.category,
        description=payload.description,
        transaction_id=payload.transaction_id,
    )
    result = success(_out(case), "Case submitted")
    if idempotency_key:
        service.remember(session, user, idempotency_key, body, 201, result)
    return result


@router.get("")
def list_cases(
    status: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    customer_id = customer_service.customer_id_for(session, user)
    rows, total = service.list_for_customer(
        session, customer_id, status=status, limit=limit, offset=offset
    )
    page = CasePage(items=[_out(row) for row in rows], total=total, limit=limit, offset=offset)
    return success(page.model_dump())


@router.get("/{case_id}")
def get_case(
    case_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    customer_id = customer_service.customer_id_for(session, user)
    case = service.get_for_customer(session, customer_id, case_id)
    return success(_out(case))


@router.get("/{case_id}/history")
def get_history(
    case_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    customer_id = customer_service.customer_id_for(session, user)
    service.get_for_customer(session, customer_id, case_id)
    rows = service.history_for(session, case_id)
    return success(
        [
            {
                "action": row.action,
                "old_status": row.old_status,
                "new_status": row.new_status,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    )
