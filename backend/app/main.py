"""FastAPI application factory.

Wires middleware (request-id correlation, error mapping), CORS, rate limiting and
routers, and builds the schema index on startup. ``create_app`` accepts an
optional pre-built container so tests can inject the offline (fake) graph.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from structlog.contextvars import bind_contextvars, clear_contextvars

from app import __version__
from app.api.routes import meta_router, router
from app.config import Settings, get_settings
from app.container import Container
from app.errors import AppError
from app.logging import configure_logging, get_logger
from app.ratelimit import limiter

logger = get_logger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    container: Container | None = None,
    index_on_startup: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        built = container or Container.build(settings)
        app.state.container = built
        if index_on_startup:
            try:
                results = built.build_index()
                logger.info(
                    "startup_index_complete",
                    databases=[r.database for r in results],
                )
            except Exception as exc:
                logger.error("startup_index_failed", error=str(exc))
        yield

    app = FastAPI(
        title="rag-ai NL-to-SQL",
        version=__version__,
        description="Natural-language-to-SQL over your databases, powered by schema-retrieval RAG.",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    _register_middleware(app)
    _register_exception_handlers(app)

    app.include_router(meta_router)
    app.include_router(router, prefix="/api/v1")
    return app


def _register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        clear_contextvars()
        bind_contextvars(request_id=request_id, path=request.url.path)
        try:
            response = await call_next(request)
        finally:
            clear_contextvars()
        response.headers["x-request-id"] = request_id
        return response


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.warning("app_error", code=exc.code, detail=exc.message, status=exc.status_code)
        return JSONResponse(status_code=exc.status_code, content=exc.to_problem())

    @app.exception_handler(RateLimitExceeded)
    async def handle_rate_limit(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={
                "type": "about:blank#rate_limited",
                "title": "rate_limited",
                "status": 429,
                "detail": "Too many requests; please slow down.",
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_error", error=str(exc), error_type=type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "type": "about:blank#internal_error",
                "title": "internal_error",
                "status": 500,
                "detail": "An unexpected error occurred.",
            },
        )


# Module-level app for ``uvicorn app.main:app``.
app = create_app()
