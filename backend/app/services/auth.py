import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import (
    decode_access_token,
    hash_password,
    issue_access_token,
    opaque_token,
    token_hash,
    verify_password,
)
from app.models.customer import Customer
from app.models.refresh import RefreshToken
from app.models.reset import PasswordResetToken
from app.models.role import Role
from app.models.user import User

RESET_MINUTES = 30


def _role_by_name(session: Session, name: str) -> Role:
    role = session.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise ApiError(500, "ROLE_MISSING", f"role {name} is not seeded")
    return role


def register(session: Session, email: str, password: str) -> User:
    existing = session.scalar(select(User).where(User.email == email.lower()))
    if existing is not None:
        raise ApiError(409, "EMAIL_TAKEN", "an account with this email already exists", "email")

    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        role_id=_role_by_name(session, "CUSTOMER").id,
    )
    session.add(user)
    session.flush()

    # A customer without a profile is a broken account: every /customers/me route 404s and the
    # first thing a new user sees is an error. The name is a placeholder they can edit.
    session.add(
        Customer(
            user_id=user.id,
            full_name=email.split("@")[0].replace(".", " ").replace("_", " ").title(),
        )
    )
    session.commit()
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email.lower()))
    # The same message for an unknown email and a wrong password: telling them apart hands an
    # attacker a list of valid accounts.
    if user is None or not verify_password(password, user.password_hash):
        raise ApiError(401, "INVALID_CREDENTIALS", "email or password is incorrect")
    if not user.is_active:
        raise ApiError(403, "ACCOUNT_INACTIVE", "this account is deactivated")
    return user


def issue_session(session: Session, user: User, secret: str, minutes: int, days: int) -> dict:
    access = issue_access_token(str(user.id), user.role.name, secret, minutes)
    refresh = opaque_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash(refresh),
            expires_at=datetime.now(UTC) + timedelta(days=days),
        )
    )
    session.commit()
    return {"access_token": access, "refresh_token": refresh}


def rotate(session: Session, refresh_token: str, secret: str, minutes: int, days: int) -> dict:
    stored = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(refresh_token))
    )
    if stored is None or stored.revoked:
        raise ApiError(401, "INVALID_REFRESH", "refresh token is not valid")
    if stored.expires_at.replace(tzinfo=UTC) < datetime.now(UTC):
        raise ApiError(401, "INVALID_REFRESH", "refresh token has expired")

    user = session.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise ApiError(403, "ACCOUNT_INACTIVE", "this account is deactivated")

    # Rotation: the presented token dies here, so a replay of a stolen copy fails.
    stored.revoked = True
    session.commit()
    return issue_session(session, user, secret, minutes, days)


def revoke(session: Session, refresh_token: str) -> None:
    stored = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash(refresh_token))
    )
    if stored is None:
        return
    stored.revoked = True
    session.commit()


def user_from_access(session: Session, token: str, secret: str) -> User:
    import jwt as pyjwt

    try:
        payload = decode_access_token(token, secret)
    except pyjwt.ExpiredSignatureError as exc:
        raise ApiError(401, "TOKEN_EXPIRED", "access token has expired") from exc
    except pyjwt.InvalidTokenError as exc:
        raise ApiError(401, "INVALID_TOKEN", "access token is not valid") from exc

    user = session.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active:
        raise ApiError(403, "ACCOUNT_INACTIVE", "this account is deactivated")
    return user


def request_reset(session: Session, email: str) -> str | None:
    user = session.scalar(select(User).where(User.email == email.lower()))
    # No error for an unknown email: that would confirm which addresses exist.
    if user is None:
        return None
    token = opaque_token()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=datetime.now(UTC) + timedelta(minutes=RESET_MINUTES),
        )
    )
    session.commit()
    return token


def confirm_reset(session: Session, token: str, password: str) -> None:
    stored = session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash(token))
    )
    if stored is None or stored.used:
        raise ApiError(400, "INVALID_RESET", "this reset link is no longer valid")
    if stored.expires_at.replace(tzinfo=UTC) < datetime.now(UTC):
        raise ApiError(400, "INVALID_RESET", "this reset link has expired")

    user = session.get(User, stored.user_id)
    if user is None:
        raise ApiError(400, "INVALID_RESET", "this reset link is no longer valid")

    user.password_hash = hash_password(password)
    stored.used = True
    # Every existing session dies with a password change; that is the point of a reset.
    for session_token in session.scalars(
        select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))
    ):
        session_token.revoked = True
    session.commit()
