import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import issue_access_token, token_hash
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    # Tables come from the models, not the migrations: this test is about behaviour, and the
    # migration path is covered by its own test.
    created = make_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    Base.metadata.create_all(created)
    yield created
    created.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as active:
        for name, description in (
            ("CUSTOMER", "customer"),
            ("AGENT", "agent"),
            ("SUPERVISOR", "supervisor"),
            ("ADMIN", "admin"),
        ):
            active.add(Role(name=name, description=description))
        active.commit()
        yield active


@pytest.fixture
def client(engine, session):
    app = create_app(get_settings())

    def session_override():
        with Session(engine) as active:
            yield active

    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


def csrf(client):
    # Mirrors the browser: read the readable cookie and echo it in the header. The server
    # rotates the cookie on every session response, so a fixed literal goes stale.
    values = [cookie.value for cookie in client.cookies.jar if cookie.name == CSRF_COOKIE]
    if values:
        return {CSRF_HEADER: values[-1]}
    client.cookies.set(CSRF_COOKIE, "test-csrf-value")
    return {CSRF_HEADER: "test-csrf-value"}


def replay_with(client, refresh_token):
    # A clean jar with exactly the old token: per-request cookies collide with the ones the
    # session already set, and the conflict hides which cookie was actually sent.
    client.cookies.clear()
    client.cookies.set(CSRF_COOKIE, "replay-csrf")
    client.cookies.set("refresh_token", refresh_token, path="/api/v1/auth")
    return client.post("/api/v1/auth/refresh", headers={CSRF_HEADER: "replay-csrf"})


def register(client, email="a@example.com", password=PASSWORD):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
        headers=csrf(client),
    )


def login(client, email="a@example.com", password=PASSWORD):
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}, headers=csrf(client)
    )


def test_registration_creates_an_active_customer(client, session):
    response = register(client)

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["role"] == "CUSTOMER"
    assert body["is_active"] is True


def test_the_password_is_never_stored_in_plaintext(client, session):
    register(client)

    stored = session.query(User).one()
    assert stored.password_hash != PASSWORD
    assert stored.password_hash.startswith("$argon2")


def test_no_response_body_contains_the_hash(client):
    response = register(client)
    signed_in = login(client)

    assert "password" not in response.text.lower()
    assert "argon2" not in signed_in.text


def test_a_duplicate_email_is_refused(client):
    register(client)
    second = register(client)

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "EMAIL_TAKEN"


def test_login_sets_three_cookies(client):
    register(client)
    response = login(client)

    assert response.status_code == 200
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies
    assert CSRF_COOKIE in response.cookies


def _cookie_line(response, name):
    # The response carries three Set-Cookie lines; a substring search over the whole header
    # passes as long as any one of them is HttpOnly, which is not the claim being tested.
    lines = response.headers.get_list("set-cookie")
    return next(line for line in lines if line.startswith(f"{name}="))


def test_the_access_cookie_is_httponly(client):
    register(client)
    response = login(client)

    assert "HttpOnly" in _cookie_line(response, "access_token")


def test_the_refresh_cookie_is_httponly_and_scoped(client):
    register(client)
    response = login(client)
    line = _cookie_line(response, "refresh_token")

    assert "HttpOnly" in line
    assert "Path=/api/v1/auth" in line


def test_the_csrf_cookie_is_readable(client):
    # The opposite of the others on purpose: the frontend must read it to echo in the header.
    register(client)
    response = login(client)

    assert "HttpOnly" not in _cookie_line(response, "csrf_token")


def test_wrong_credentials_say_the_same_thing_as_an_unknown_email(client):
    register(client)
    wrong_password = login(client, password="not-the-password")
    unknown_email = login(client, email="nobody@example.com")

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_an_inactive_account_cannot_log_in(client, session):
    register(client)
    session.query(User).one().is_active = False
    session.commit()

    response = login(client)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_me_returns_the_signed_in_user(client):
    register(client)
    login(client)

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["data"]["email"] == "a@example.com"


def test_me_without_a_cookie_is_401(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_refresh_rotates_and_the_old_token_dies(client):
    register(client)
    login(client)
    first = client.cookies.get("refresh_token")

    rotated = client.post("/api/v1/auth/refresh", headers=csrf(client))
    assert rotated.status_code == 200
    assert client.cookies.get("refresh_token") != first

    # Replaying the original token must fail: that is what rotation buys.
    replay = replay_with(client, first)
    assert replay.status_code == 401


def test_logout_revokes_the_refresh_token(client):
    register(client)
    login(client)
    refresh_token = client.cookies.get("refresh_token")

    client.post("/api/v1/auth/logout", headers=csrf(client))

    assert replay_with(client, refresh_token).status_code == 401


def test_a_write_without_the_csrf_header_is_refused(client):
    response = client.post(
        "/api/v1/auth/register", json={"email": "b@example.com", "password": PASSWORD}
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_a_csrf_header_that_does_not_match_the_cookie_is_refused(client):
    client.cookies.set(CSRF_COOKIE, "cookie-value")

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "c@example.com", "password": PASSWORD},
        headers={CSRF_HEADER: "different-value"},
    )

    assert response.status_code == 403


def test_an_expired_access_token_is_rejected(client, session):
    register(client)
    user = session.query(User).one()
    expired = issue_access_token(str(user.id), "CUSTOMER", get_settings().jwt_secret, minutes=-1)

    response = client.get("/api/v1/auth/me", cookies={"access_token": expired})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_a_token_signed_with_another_secret_is_rejected(client, session):
    register(client)
    user = session.query(User).one()
    forged = issue_access_token(str(user.id), "ADMIN", "z" * 40, 15)

    response = client.get("/api/v1/auth/me", cookies={"access_token": forged})

    assert response.status_code == 401


def test_a_customer_cannot_reach_an_agent_route(client):
    # The route does not exist yet; the role gate is exercised directly so the rule is pinned
    # before phase 5 depends on it.
    from app.api.deps import require_roles
    from app.core.errors import ApiError

    register(client)
    login(client)
    user = client.get("/api/v1/auth/me")
    assert user.status_code == 200

    guard = require_roles("AGENT", "SUPERVISOR", "ADMIN")

    class Customer:
        role = type("R", (), {"name": "CUSTOMER"})()

    with pytest.raises(ApiError) as caught:
        guard(Customer())
    assert caught.value.status == 403


def test_a_reset_token_works_once(client):
    register(client)
    requested = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "a@example.com"},
        headers=csrf(client),
    )
    token = requested.json()["data"]["reset_token"]

    first = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "password": "a-brand-new-password"},
        headers=csrf(client),
    )
    second = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "password": "another-new-password"},
        headers=csrf(client),
    )

    assert first.status_code == 200
    assert second.status_code == 400


def test_a_reset_request_for_an_unknown_email_leaks_nothing(client):
    response = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "nobody@example.com"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert "reset_token" not in response.json()["data"]


def test_a_password_change_revokes_existing_sessions(client, session):
    register(client)
    login(client)
    refresh_token = client.cookies.get("refresh_token")
    requested = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "a@example.com"},
        headers=csrf(client),
    )
    token = requested.json()["data"]["reset_token"]

    client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "password": "a-brand-new-password"},
        headers=csrf(client),
    )

    assert replay_with(client, refresh_token).status_code == 401


def test_a_short_password_is_rejected_by_validation(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "d@example.com", "password": "short"},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["field"].endswith("password")


def test_an_invalid_email_is_rejected_by_validation(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": PASSWORD},
        headers=csrf(client),
    )

    assert response.status_code == 422


def test_tokens_are_stored_hashed_not_raw(client, session):
    register(client)
    login(client)
    raw = client.cookies.get("refresh_token")

    from app.models.refresh import RefreshToken

    stored = session.query(RefreshToken).one()
    assert stored.token_hash != raw
    assert stored.token_hash == token_hash(raw)


def test_a_reset_actually_changes_the_password(client):
    # The token being consumed is not the point; the new password has to work and the old one
    # has to stop working.
    register(client)
    token = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "a@example.com"},
        headers=csrf(client),
    ).json()["data"]["reset_token"]

    client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "password": "the-new-password-123"},
        headers=csrf(client),
    )

    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password="the-new-password-123").status_code == 200


def test_a_first_time_visitor_can_obtain_a_csrf_token(client):
    # Without this endpoint nothing sets the cookie, so registration from a fresh browser
    # would be refused with CSRF_FAILED and look like a broken app.
    response = client.get("/api/v1/auth/csrf")

    assert response.status_code == 200
    assert response.json()["data"]["csrf_token"]
    assert CSRF_COOKIE in response.cookies


def test_registering_with_the_token_from_csrf_succeeds(client):
    issued = client.get("/api/v1/auth/csrf").json()["data"]["csrf_token"]

    response = client.post(
        "/api/v1/auth/register",
        json={"email": "fresh@example.com", "password": PASSWORD},
        headers={CSRF_HEADER: issued},
    )

    assert response.status_code == 201, response.text


def test_the_session_cookies_outlive_the_browser_session(client):
    # Without Max-Age every cookie is a session cookie: close the browser and the 14-day
    # refresh token is discarded with it.
    register(client)
    response = login(client)

    for name in ("access_token", "refresh_token", "csrf_token"):
        line = _cookie_line(response, name)
        assert "Max-Age=" in line, f"{name} has no Max-Age and dies with the browser"


def test_repeated_failed_logins_are_rate_limited(client):
    # A password must not be guessable at network speed.
    from app.core.ratelimit import limiter

    limiter.reset()
    register(client)

    responses = [login(client, password="wrong-password") for _ in range(6)]

    assert [r.status_code for r in responses[:5]] == [401] * 5
    assert responses[5].status_code == 429
    assert responses[5].json()["error"]["code"] == "RATE_LIMITED"
    limiter.reset()


def test_a_successful_login_clears_the_failure_budget(client):
    # Four typos then the right password must not lock a real user out.
    from app.core.ratelimit import limiter

    limiter.reset()
    register(client)
    for _ in range(4):
        login(client, password="wrong-password")

    assert login(client).status_code == 200
    # Two failures after the success: with a cleared budget both are 401, without one the
    # second would be the sixth failure and hit the limit.
    assert login(client, password="wrong-password").status_code == 401
    assert login(client, password="wrong-password").status_code == 401
    limiter.reset()


def test_the_limit_is_per_account_not_global(client):
    from app.core.ratelimit import limiter

    limiter.reset()
    register(client, email="a@example.com")
    register(client, email="b@example.com")
    for _ in range(5):
        login(client, email="a@example.com", password="wrong-password")

    assert login(client, email="a@example.com", password="wrong-password").status_code == 429
    assert login(client, email="b@example.com", password="wrong-password").status_code == 401
    limiter.reset()


def test_reset_requests_are_rate_limited(client):
    from app.core.ratelimit import limiter

    limiter.reset()
    register(client)

    statuses = [
        client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "a@example.com"},
            headers=csrf(client),
        ).status_code
        for _ in range(6)
    ]

    assert statuses[:5] == [200] * 5
    assert statuses[5] == 429
    limiter.reset()


def test_failures_spread_across_accounts_still_hit_an_address_limit(client):
    # Per-account limits do nothing against one password tried on many emails.
    from app.core.ratelimit import limiter

    limiter.reset()
    for index in range(5):
        register(client, email=f"target{index}@example.com")

    for index in range(4):
        for _ in range(5):
            login(client, email=f"target{index}@example.com", password="wrong-password")

    # 20 failures from one address; a fresh account is now refused before the password is read.
    response = login(client, email="target4@example.com", password="wrong-password")
    assert response.status_code == 429
    limiter.reset()


def test_the_address_limit_uses_the_forwarded_header_not_the_peer(client):
    # Behind a proxy every caller shares the peer address; keying on it would let one attacker
    # lock everybody out. Nothing else asserted which address the limit is keyed on.
    from app.core.ratelimit import limiter

    limiter.reset()
    for index in range(5):
        register(client, email=f"spray{index}@example.com")

    attacker = {"X-Forwarded-For": "1.2.3.4"}
    for index in range(4):
        for _ in range(5):
            client.post(
                "/api/v1/auth/login",
                json={"email": f"spray{index}@example.com", "password": "wrong-password"},
                headers={**csrf(client), **attacker},
            )

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "spray4@example.com", "password": "wrong-password"},
        headers={**csrf(client), **attacker},
    )
    assert blocked.status_code == 429

    other = client.post(
        "/api/v1/auth/login",
        json={"email": "spray4@example.com", "password": "wrong-password"},
        headers={**csrf(client), "X-Forwarded-For": "9.9.9.9"},
    )
    assert other.status_code == 401, "a different address must have its own budget"
    limiter.reset()


def test_reset_requests_from_one_address_are_capped_across_accounts(client):
    # Keyed by email alone, one address could send five per email to any number of emails.
    limiter_reset = __import__("app.core.ratelimit", fromlist=["limiter"]).limiter
    limiter_reset.reset()
    for index in range(5):
        register(client, email=f"reset{index}@example.com")

    headers = {"X-Forwarded-For": "1.2.3.4"}
    for index in range(4):
        for _ in range(5):
            client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": f"reset{index}@example.com"},
                headers={**csrf(client), **headers},
            )

    blocked = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "reset4@example.com"},
        headers={**csrf(client), **headers},
    )
    assert blocked.status_code == 429

    other = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "reset4@example.com"},
        headers={**csrf(client), "X-Forwarded-For": "9.9.9.9"},
    )
    assert other.status_code == 200, "another address must have its own budget"


def test_registration_is_rate_limited_per_address(client):
    # Argon2 is memory-hard by design, so an unmetered register endpoint exhausts the instance.
    from app.core.ratelimit import limiter

    limiter.reset()
    headers = {"X-Forwarded-For": "1.2.3.4"}

    statuses = [
        client.post(
            "/api/v1/auth/register",
            json={"email": f"signup{index}@example.com", "password": "a-long-password-1"},
            headers={**csrf(client), **headers},
        ).status_code
        for index in range(11)
    ]

    assert statuses[:10] == [201] * 10
    assert statuses[10] == 429

    other = client.post(
        "/api/v1/auth/register",
        json={"email": "another@example.com", "password": "a-long-password-1"},
        headers={**csrf(client), "X-Forwarded-For": "9.9.9.9"},
    )
    assert other.status_code == 201, "another address must have its own budget"
    limiter.reset()
