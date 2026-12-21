import os

import pytest

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("API_TOKEN", "test-token-long-enough")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-long-enough-for-hs256")
os.environ.setdefault("CORS_ORIGINS", '["http://localhost:3000"]')


@pytest.fixture(autouse=True)
def clear_settings_cache():
    from app.core.settings import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
