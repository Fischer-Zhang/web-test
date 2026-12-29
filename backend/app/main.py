from __future__ import annotations

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.errors import register_error_handlers
from app.api.routes import admin_users as admin_users_routes
from app.api.routes import auth as auth_routes
from app.api.routes import health as health_routes
from app.core.config import get_settings
from app.features import features_router

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-requested-with"
CSRF_HEADER_VALUE = "web"


class SimpleCsrfMiddleware(BaseHTTPMiddleware):
    """Auth cookies are httpOnly + SameSite=Lax, which already blocks most
    CSRF. This adds a second, independent check: a real cross-site <form>
    POST (or a plain cross-origin fetch) cannot set this custom header
    without triggering a CORS preflight that this API doesn't allow (no CORS
    middleware is registered at all -- the frontend is always served
    same-origin, see deploy/Caddyfile and frontend/vite.config.ts), so any
    mutating request missing the header is rejected outright.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method in MUTATING_METHODS and request.url.path.startswith("/api"):
            if request.headers.get(CSRF_HEADER, "").lower() != CSRF_HEADER_VALUE:
                return Response(status_code=403, content="缺少必要的請求標頭", media_type="text/plain")
        return await call_next(request)


def create_app() -> FastAPI:
    # Fail at startup, loudly, rather than serve with a guessable JWT secret.
    get_settings().check_safe_to_serve()
    app = FastAPI(title="主數據管理系統 API", version="0.1.0")
    app.add_middleware(SimpleCsrfMiddleware)
    register_error_handlers(app)
    app.include_router(health_routes.router)
    app.include_router(auth_routes.router)
    app.include_router(admin_users_routes.router)
    app.include_router(features_router())
    return app


app = create_app()
