import pytest
from app.core.settings import get_settings
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def guarded(monkeypatch):
    """The app with a proxy secret set, as in production."""
    monkeypatch.setenv("PROXY_SECRET", "a-shared-secret-value")
    get_settings.cache_clear()
    app = create_app(get_settings())
    yield TestClient(app)
    get_settings.cache_clear()


def test_a_direct_caller_without_the_secret_is_refused(guarded):
    # Otherwise anyone who finds the Render URL forges X-Forwarded-For and gets a fresh budget.
    response = guarded.get("/api/v1/auth/me")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PROXY_REQUIRED"


def test_the_frontend_header_is_accepted(guarded):
    response = guarded.get("/api/v1/auth/me", headers={"X-Proxy-Secret": "a-shared-secret-value"})

    assert response.status_code == 401, "authenticated-but-not-signed-in, not blocked"


def test_a_wrong_secret_is_refused(guarded):
    response = guarded.get("/api/v1/auth/me", headers={"X-Proxy-Secret": "not-the-secret"})

    assert response.status_code == 403


def test_health_still_answers_without_the_secret(guarded):
    # Uptime checks cannot know it.
    assert guarded.get("/api/v1/health").status_code == 200


def test_the_check_is_off_when_no_secret_is_set(monkeypatch):
    # Local development needs no configuration.
    monkeypatch.delenv("PROXY_SECRET", raising=False)
    get_settings.cache_clear()
    client = TestClient(create_app(get_settings()))

    assert client.get("/api/v1/auth/me").status_code == 401
    get_settings.cache_clear()
