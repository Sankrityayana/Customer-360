import hmac

from fastapi import Request

from app.core.errors import ApiError
from app.core.settings import get_settings

PROXY_HEADER = "X-Proxy-Secret"

# Uptime checks hit the API directly and cannot know the secret.
EXEMPT_PATHS = {"/api/v1/health"}


async def require_proxy_secret(request: Request) -> None:
    """Refuse callers that did not come through the frontend.

    The address limits key on X-Forwarded-For, which anyone who can reach this service directly
    can forge. With the secret set, only the Next rewrite — which adds the header — can call it.
    Unset, the check is off, so local development needs no configuration.
    """
    # Check the path first: health must answer before any setting exists.
    if request.url.path in EXEMPT_PATHS:
        return
    expected = get_settings().proxy_secret
    if not expected:
        return
    presented = request.headers.get(PROXY_HEADER, "")
    if not hmac.compare_digest(presented, expected):
        raise ApiError(403, "PROXY_REQUIRED", "this API is only reachable through the frontend")
