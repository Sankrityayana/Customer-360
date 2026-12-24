import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.refresh import RefreshToken
from app.models.role import Role
from app.models.user import User
from app.services import audit

ROLES = ("ADMIN", "AGENT", "SUPERVISOR", "CUSTOMER")


def list_users(
    session: Session, limit: int, offset: int, search: str = ""
) -> tuple[list[User], int]:
    conditions = []
    if search:
        conditions.append(User.email.ilike(f"%{search}%"))
    total = session.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    rows = list(
        session.scalars(
            select(User)
            .where(*conditions)
            .order_by(User.created_at, User.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


def change_role(session: Session, actor: User, user_id: uuid.UUID, role_name: str) -> User:
    if role_name not in ROLES:
        raise ApiError(422, "UNKNOWN_ROLE", f"role must be one of {', '.join(ROLES)}", "role")
    target = _get(session, user_id)
    if target.id == actor.id:
        # Locking the last admin out has no recovery path in this application.
        raise ApiError(409, "SELF_CHANGE", "you cannot change your own role")

    role = session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        raise ApiError(422, "UNKNOWN_ROLE", "that role does not exist", "role")

    previous = target.role.name
    if previous == role_name:
        raise ApiError(409, "NO_CHANGE", f"{target.email} is already {role_name}")

    # Assign the relationship, not just the foreign key: the session keeps loaded objects
    # after commit, so a bare role_id leaves target.role pointing at the old role.
    target.role = role
    audit.record(session, actor.id, "ROLE_CHANGED", target.id, f"{previous} -> {role_name}", "USER")
    session.commit()
    return target


def set_active(session: Session, actor: User, user_id: uuid.UUID, active: bool) -> User:
    target = _get(session, user_id)
    if target.id == actor.id and not active:
        raise ApiError(409, "SELF_CHANGE", "you cannot deactivate your own account")
    if target.is_active == active:
        raise ApiError(
            409, "NO_CHANGE", f"{target.email} is already {'active' if active else 'inactive'}"
        )

    target.is_active = active
    if not active:
        # Otherwise a signed-in session outlives the deactivation until its token expires.
        for token in session.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False)
            )
        ):
            token.revoked = True
    audit.record(
        session, actor.id, "USER_ACTIVATED" if active else "USER_DEACTIVATED", target.id, "", "USER"
    )
    session.commit()
    return target


def _get(session: Session, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise ApiError(404, "USER_NOT_FOUND", "no such user")
    return user
