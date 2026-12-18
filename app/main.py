"""FastAPI application entrypoint for Baripada Car Spa."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import BASE_DIR, get_settings
from app.database import SessionLocal, engine, ensure_schema_ready
from app.routers import admin_api, pages, public_api
from app.routers.pages import _common_ctx, templates
from app.seed import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("baripada_car_spa")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema, apply safe additive migrations, and seed baseline data."""
    ensure_schema_ready(engine)
    db = SessionLocal()
    try:
        seed_database(db)
        logger.info("Database schema verified and seeded for Baripada Car Spa.")
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(
    title="Baripada Car Spa",
    description="Online booking, home pickup & detailing platform for Baripada Car Spa",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan,
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.app_env != "production" else None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach baseline HTTP security headers to all responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/admin") or request.url.path.startswith("/api/admin"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "app" / "static")),
    name="static",
)

app.include_router(public_api.router)
app.include_router(admin_api.router)
app.include_router(pages.router)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    if exc.status_code == 404:
        db = SessionLocal()
        try:
            ctx = _common_ctx(
                request,
                db,
                "Page Not Found | Baripada Car Spa",
                "The requested page could not be found on Baripada Car Spa.",
            )
            ctx["active_nav"] = ""
            return templates.TemplateResponse(request, "pages/404.html", ctx, status_code=404)
        finally:
            db.close()
    return HTMLResponse(
        content=f"<h1>Error {exc.status_code}</h1><p>{exc.detail}</p>",
        status_code=exc.status_code,
    )
