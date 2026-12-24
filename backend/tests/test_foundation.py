import pytest
from app.core.envelope import error, success
from app.core.errors import ApiError
from app.core.settings import Settings, get_settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import ValidationError


def settings(**overrides):
    values = {
        "database_url": "postgresql+psycopg://user:pass@host:5432/db",
        "jwt_secret": "b" * 40,
        "cors_origins": ["http://localhost:3000"],
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def client():
    return TestClient(create_app(settings()))


def test_health_answers_in_the_envelope(client):
    body = client.get("/api/v1/health").json()

    assert body == {"success": True, "data": {"status": "ok"}, "message": ""}


def test_health_needs_no_settings(monkeypatch):
    # A health check that reads settings cannot report a broken configuration.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()

    assert TestClient(create_app()).get("/api/v1/health").status_code == 200


def test_a_missing_secret_refuses_to_start(monkeypatch):
    for name in ("DATABASE_URL", "JWT_SECRET", "CORS_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        get_settings()


def test_a_short_jwt_secret_is_rejected():
    with pytest.raises(ValidationError):
        settings(jwt_secret="tooshort")


def test_an_empty_cors_list_means_no_cross_origin_access():
    # The frontend proxies /api, so the browser never calls the API cross-origin. Requiring
    # origins forced the Vercel URL to exist before the API could start at all.
    assert settings(cors_origins=[]).cors_origins == []


def test_no_cors_middleware_is_added_without_origins():
    from app.main import create_app

    app = create_app(settings(cors_origins=[]))

    assert not any("CORSMiddleware" in str(m) for m in app.user_middleware)


def test_a_sqlite_url_is_rejected_outside_tests():
    # app_env is stated explicitly: the test environment sets it to "test" globally.
    with pytest.raises(ValidationError, match="must be a postgresql URL"):
        settings(database_url="sqlite:///./x.db", app_env="production")


def test_a_sqlite_url_is_allowed_in_tests():
    assert settings(database_url="sqlite:///./x.db", app_env="test").app_env == "test"


def test_migrations_prefer_the_direct_connection():
    configured = settings(
        database_url="postgresql+psycopg://pooler",
        database_url_direct="postgresql+psycopg://direct",
    )

    assert configured.migration_url == "postgresql+psycopg://direct"


def test_migrations_fall_back_to_the_app_url():
    assert settings().migration_url == settings().database_url


def test_an_api_error_renders_the_contract(client):
    app = create_app(settings())

    @app.get("/boom")
    def boom():
        raise ApiError(409, "CONFLICT", "already exists", "case_reference")

    response = TestClient(app).get("/boom")

    assert response.status_code == 409
    assert response.json() == {
        "success": False,
        "error": {"code": "CONFLICT", "message": "already exists", "field": "case_reference"},
    }


def test_a_validation_error_renders_the_contract(client):
    app = create_app(settings())

    @app.get("/needs-int")
    def needs_int(value: int):
        return success({"value": value})

    response = TestClient(app).get("/needs-int", params={"value": "not-an-int"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["field"] == "query.value"


def test_an_unexpected_error_leaks_no_traceback(client):
    app = create_app(settings())

    @app.get("/kaboom")
    def kaboom():
        raise RuntimeError("secret detail that must not reach a client")

    response = TestClient(app, raise_server_exceptions=False).get("/kaboom")

    assert response.status_code == 500
    assert "secret detail" not in response.text
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_the_envelope_helpers_are_symmetric():
    assert success({"a": 1})["success"] is True
    assert error("CODE", "message")["error"]["code"] == "CODE"


def test_cors_allows_the_configured_origin_only(client):
    allowed = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    blocked = client.options(
        "/api/v1/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )

    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in blocked.headers


def test_the_session_pool_is_small_enough_for_a_free_tier():
    from app.database.session import make_engine

    engine = make_engine("postgresql+psycopg://user:pass@localhost:5432/db")

    assert engine.pool.size() == 5
    assert engine.pool._max_overflow == 2
    engine.dispose()


def test_cors_allows_credentials_so_the_cookie_can_travel(client):
    # Without allow_credentials the browser stores the cookie but never sends it back, and
    # every authenticated request would silently look anonymous.
    response = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )

    assert response.headers.get("access-control-allow-credentials") == "true"


def test_local_storage_is_refused_in_production():
    # A deployed instance has no durable disk: uploads would be accepted and then lost.
    with pytest.raises(ValidationError, match="storage_backend must not be local"):
        settings(
            app_env="production",
            database_url="postgresql+psycopg://u:p@localhost:5432/db",
            storage_backend="local",
        )


def test_supabase_storage_needs_a_url_and_a_key():
    with pytest.raises(ValidationError, match="supabase storage needs"):
        settings(
            app_env="production",
            database_url="postgresql+psycopg://u:p@x:5432/db",
            storage_backend="supabase",
        )


def test_supabase_storage_is_accepted_with_both_values():
    configured = settings(
        app_env="production",
        database_url="postgresql+psycopg://u:p@x:5432/db",
        storage_backend="supabase",
        supabase_url="https://example.supabase.co",
        supabase_service_key="service-key",
    )

    assert configured.storage_backend == "supabase"
