from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    csrf_protect,
    current_user,
)
from app.core.envelope import success
from app.core.errors import ApiError
from app.core.security import opaque_token
from app.core.settings import get_settings
from app.database.deps import get_session
from app.models.user import User
from app.schemas.auth import LoginIn, RegisterIn, ResetConfirmIn, ResetRequestIn
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session(response: Response, tokens: dict, csrf: str) -> None:
    settings = get_settings()
    secure = settings.app_env != "test"
    # SameSite=Lax plus the /api rewrite keeps the cookie first-party; httpOnly keeps it out of
    # reach of any script.
    # max_age, not a bare session cookie: without it every cookie dies when the browser closes
    # and the 14-day refresh token never gets a chance to be used.
    response.set_cookie(
        ACCESS_COOKIE,
        tokens["access_token"],
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
        max_age=settings.access_token_minutes * 60,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens["refresh_token"],
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/api/v1/auth",
        max_age=settings.refresh_token_days * 24 * 60 * 60,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        samesite="lax",
        secure=secure,
        path="/",
        max_age=settings.refresh_token_days * 24 * 60 * 60,
    )


def _user_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "role": user.role.name,
        "is_active": user.is_active,
    }


@router.get("/csrf")
def issue_csrf(response: Response):
    # A first-time visitor has no CSRF cookie, so register and login would both be refused.
    # This hands one out before the first write.
    settings = get_settings()
    csrf = opaque_token()
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        samesite="lax",
        secure=settings.app_env != "test",
        path="/",
        max_age=settings.refresh_token_days * 24 * 60 * 60,
    )
    return success({"csrf_token": csrf})


@router.post("/register", status_code=201, dependencies=[Depends(csrf_protect)])
def register(payload: RegisterIn, session: Session = Depends(get_session)):
    user = service.register(session, payload.email, payload.password)
    return success(_user_out(user), "Account created")


@router.post("/login", dependencies=[Depends(csrf_protect)])
def login(payload: LoginIn, response: Response, session: Session = Depends(get_session)):
    settings = get_settings()
    user = service.authenticate(session, payload.email, payload.password)
    tokens = service.issue_session(
        session,
        user,
        settings.jwt_secret,
        settings.access_token_minutes,
        settings.refresh_token_days,
    )
    csrf = opaque_token()
    _set_session(response, tokens, csrf)
    return success({**_user_out(user), "csrf_token": csrf}, "Signed in")


@router.post("/refresh", dependencies=[Depends(csrf_protect)])
def refresh(request: Request, response: Response, session: Session = Depends(get_session)):
    settings = get_settings()
    presented = request.cookies.get(REFRESH_COOKIE)
    if not presented:
        raise ApiError(401, "NO_REFRESH", "no refresh token")
    tokens = service.rotate(
        session,
        presented,
        settings.jwt_secret,
        settings.access_token_minutes,
        settings.refresh_token_days,
    )
    csrf = opaque_token()
    _set_session(response, tokens, csrf)
    return success({"csrf_token": csrf}, "Session refreshed")


@router.post("/logout", dependencies=[Depends(csrf_protect)])
def logout(request: Request, response: Response, session: Session = Depends(get_session)):
    presented = request.cookies.get(REFRESH_COOKIE)
    if presented:
        service.revoke(session, presented)
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return success(None, "Signed out")


@router.post("/password-reset/request", dependencies=[Depends(csrf_protect)])
def reset_request(payload: ResetRequestIn, session: Session = Depends(get_session)):
    settings = get_settings()
    token = service.request_reset(session, payload.email)
    body: dict = {"sent": True}
    # No mail provider yet, so the token is returned only outside production. Documented in
    # docs/security.md rather than silently pretending an email was sent.
    if token and settings.app_env != "production":
        body["reset_token"] = token
    return success(body, "If that address exists, a reset link has been sent")


@router.post("/password-reset/confirm", dependencies=[Depends(csrf_protect)])
def reset_confirm(payload: ResetConfirmIn, session: Session = Depends(get_session)):
    service.confirm_reset(session, payload.token, payload.password)
    return success(None, "Password updated")


@router.get("/me")
def me(user: User = Depends(current_user)):
    return success(_user_out(user))
