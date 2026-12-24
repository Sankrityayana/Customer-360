from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    admin,
    agent,
    analytics,
    attachments,
    auth,
    cases,
    customers,
    health,
    notifications,
    supervisor,
)
from app.core.errors import install_error_handlers
from app.core.headers import SecurityHeadersMiddleware
from app.core.proxy import require_proxy_secret
from app.core.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(
        title="Customer 360",
        version="0.1.0",
        dependencies=[Depends(require_proxy_secret)],
    )

    if settings is not None and settings.cors_origins:
        # Cookies are first-party because the frontend proxies /api to this service, so the
        # browser sends them only to the origin that set them. No origins, no middleware.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
        )

    install_error_handlers(app)
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(customers.router, prefix="/api/v1")
    app.include_router(cases.router, prefix="/api/v1")
    app.include_router(agent.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(supervisor.router, prefix="/api/v1")
    app.include_router(notifications.router, prefix="/api/v1")
    app.include_router(attachments.router, prefix="/api/v1")
    return app


def app_factory() -> FastAPI:
    from app.core.settings import get_settings

    return create_app(get_settings())


try:
    app = app_factory()
except Exception:
    # Import must not fail in tests that build their own app; uvicorn calls app_factory.
    app = None
