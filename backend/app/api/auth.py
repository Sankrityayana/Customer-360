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
from app.core.ratelimit import client_address, enforce, limiter, record
from app.core.security import opaque_token
from app.core.settings import get_settings
from app.database.deps import get_session
from app.models.user import User
from app.schemas.auth import LoginIn, RegisterIn, ResetConfirmIn, ResetRequestIn
from app.services import audit
from app.services import auth as service

router = APIRouter(prefix="/auth", tags=["auth"])

REGISTER_WINDOW = 3600
REGISTER_LIMIT = 10
LOGIN_WINDOW = 300
LOGIN_LIMIT = 5
# Per address as well as per account: five tries on one email is fine, but the same five on a
# thousand emails is credential stuffing and nothing else stops it.
LOGIN_IP_LIMIT = 20
RESET_WINDOW = 3600
RESET_LIMIT = 5
RESET_IP_LIMIT = 20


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
def register(
    payload: RegisterIn,
    request: Request,
    session: Session = Depends(get_session),
):
    settings = get_settings()
    address = client_address(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
        settings.trusted_proxy_hops,
    )
    key = f"register:{address}"
    # Every call runs an Argon2 hash, which is memory-hard on purpose: an unmetered register
    # endpoint is a cheap way to exhaust the instance.
    enforce(key, REGISTER_LIMIT, REGISTER_WINDOW, "too many sign-ups from this address")
    record(key, REGISTER_WINDOW)
    user = service.register(session, payload.email, payload.password)
    return success(_user_out(user), "Account created")


@router.post("/login", dependencies=[Depends(csrf_protect)])
def login(
    payload: LoginIn,
    response: Response,
    request: Request,
    session: Session = Depends(get_session),
):
    settings = get_settings()
    key = f"login:{payload.email.lower()}"
    address = client_address(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
        settings.trusted_proxy_hops,
    )
    address_key = f"login-ip:{address}"
    enforce(key, LOGIN_LIMIT, LOGIN_WINDOW, "too many sign-in attempts, try again later")
    enforce(address_key, LOGIN_IP_LIMIT, LOGIN_WINDOW, "too many sign-in attempts, try again later")
    try:
        user = service.authenticate(session, payload.email, payload.password)
    except ApiError:
        # Only failures count, and a success clears the budget, so a typo costs one attempt
        # rather than locking a legitimate user out for five minutes.
        record(key, LOGIN_WINDOW)
        # Not cleared on success: a shared address would otherwise reset its own budget.
        record(address_key, LOGIN_WINDOW)
        raise
    limiter.clear(key)
    tokens = service.issue_session(
        session,
        user,
        settings.jwt_secret,
        settings.access_token_minutes,
        settings.refresh_token_days,
    )
    csrf = opaque_token()
    _set_session(response, tokens, csrf)
    audit.record(session, user.id, "LOGIN", user.id, "", "USER")
    session.commit()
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
def reset_request(
    payload: ResetRequestIn,
    request: Request,
    session: Session = Depends(get_session),
):
    settings = get_settings()
    key = f"reset:{payload.email.lower()}"
    address = client_address(
        request.headers.get("x-forwarded-for"),
        request.client.host if request.client else None,
        settings.trusted_proxy_hops,
    )
    address_key = f"reset-ip:{address}"
    enforce(key, RESET_LIMIT, RESET_WINDOW, "too many reset requests, try again later")
    enforce(address_key, RESET_IP_LIMIT, RESET_WINDOW, "too many reset requests, try again later")
    record(key, RESET_WINDOW)
    record(address_key, RESET_WINDOW)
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
