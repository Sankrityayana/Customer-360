import secrets

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.settings import get_settings
from app.database.deps import get_session
from app.models.user import User
from app.services.auth import user_from_access

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def current_user(request: Request, session: Session = Depends(get_session)) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise ApiError(401, "NOT_AUTHENTICATED", "sign in to continue")
    return user_from_access(session, token, get_settings().jwt_secret)


def require_roles(*roles: str):
    def guard(user: User = Depends(current_user)) -> User:
        if user.role.name not in roles:
            # 403, not 404: the caller is authenticated, just not permitted.
            raise ApiError(403, "FORBIDDEN", "your role does not permit this action")
        return user

    return guard


def csrf_protect(request: Request) -> None:
    # Cookies travel automatically, so a form on another site can trigger a write. The header
    # is the proof that the request came from our own JavaScript.
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise ApiError(403, "CSRF_FAILED", "missing or invalid CSRF token")
