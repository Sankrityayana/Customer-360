import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.customer import Customer
from app.models.user import User


def _profile(session: Session, user: User) -> Customer:
    profile = session.scalar(select(Customer).where(Customer.user_id == user.id))
    if profile is None:
        raise ApiError(404, "PROFILE_MISSING", "this account has no customer profile")
    return profile


def me(session: Session, user: User) -> Customer:
    return _profile(session, user)


def update(session: Session, user: User, full_name: str | None, phone: str | None) -> Customer:
    profile = _profile(session, user)
    # Field-by-field on purpose: a generic setattr loop is how mass assignment gets in.
    if full_name is not None:
        profile.full_name = full_name
    if phone is not None:
        profile.phone = phone
    session.commit()
    return profile


def customer_id_for(session: Session, user: User) -> uuid.UUID:
    # The only source of a customer id is the session; nothing accepts one from a request.
    return _profile(session, user).id
