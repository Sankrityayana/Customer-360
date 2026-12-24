import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, current_user
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.schemas.customer import CustomerUpdate, TransactionPage
from app.schemas.message import MessageIn
from app.services import cases as case_service
from app.services import customers as customer_service
from app.services import transactions as transaction_service

router = APIRouter(prefix="/customers/me", tags=["customers"])


def _out(profile) -> dict:
    return {
        "id": str(profile.id),
        "full_name": profile.full_name,
        "phone": profile.phone,
        "email": "",
    }


def _transaction_out(row) -> dict:
    return {
        "id": str(row.id),
        "transaction_reference": row.transaction_reference,
        "merchant_name": row.merchant_name,
        "amount": f"{row.amount:.2f}",
        "currency": row.currency,
        "transaction_date": row.transaction_date.isoformat(),
        "status": row.status,
    }


@router.get("")
def get_me(user: User = Depends(current_user), session: Session = Depends(get_session)):
    profile = customer_service.me(session, user)
    body = _out(profile)
    body["email"] = user.email
    return success(body)


@router.patch("", dependencies=[Depends(csrf_protect)])
def update_me(
    payload: CustomerUpdate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    profile = customer_service.update(session, user, payload.full_name, payload.phone)
    body = _out(profile)
    body["email"] = user.email
    return success(body, "Profile updated")


@router.get("/transactions", response_model=None)
def list_transactions(
    status: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    customer_id = customer_service.customer_id_for(session, user)
    rows, total = transaction_service.list_for_customer(
        session,
        customer_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        search=search,
        limit=limit,
        offset=offset,
    )
    page = TransactionPage(
        items=[_transaction_out(row) for row in rows], total=total, limit=limit, offset=offset
    )
    return success(page.model_dump())


@router.get("/cases/{case_id}/messages")
def case_messages(
    case_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    from app.services import agent as agent_service

    customer_id = customer_service.customer_id_for(session, user)
    case_service.get_for_customer(session, customer_id, case_id)
    # The customer view filters internal notes at the query, so none can be returned by accident.
    rows = agent_service.visible_messages_for_customer(session, case_id)
    return success(
        [
            {
                "id": str(row.id),
                "body": row.body,
                "kind": row.kind,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    )


@router.get("/transactions/{transaction_id}")
def get_transaction(
    transaction_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    customer_id = customer_service.customer_id_for(session, user)
    row = transaction_service.get_for_customer(session, customer_id, transaction_id)
    return success(_transaction_out(row))


@router.post("/cases/{case_id}/messages", status_code=201, dependencies=[Depends(csrf_protect)])
def reply_on_case(
    case_id: uuid.UUID,
    payload: MessageIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    from app.services import agent as agent_service

    customer_id = customer_service.customer_id_for(session, user)
    case = case_service.get_for_customer(session, customer_id, case_id)
    message = agent_service.add_customer_message(session, case, user, payload.body)
    return success(
        {
            "id": str(message.id),
            "body": message.body,
            "kind": message.kind,
            "created_at": message.created_at.isoformat(),
        },
        "Message sent",
    )
