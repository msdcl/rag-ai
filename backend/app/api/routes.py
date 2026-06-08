"""API routes (versioned under ``/api/v1``).

Handlers are thin: validate input, delegate to the container's services, and
shape the response. The container is resolved from ``request.app.state``.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.container import Container
from app.errors import ValidationError
from app.models import (
    DatabaseInfo,
    HealthResponse,
    IndexResponse,
    QueryRequest,
    QueryResponse,
)
from app.ratelimit import limiter

router = APIRouter()
meta_router = APIRouter()


def _container(request: Request) -> Container:
    return request.app.state.container  # type: ignore[no-any-return]


@meta_router.get("/health", response_model=HealthResponse, tags=["meta"])
def health(request: Request) -> HealthResponse:
    """Liveness probe."""
    return HealthResponse(
        status="ok", version=__version__, index_ready=_container(request).index_ready
    )


@meta_router.get("/ready", response_model=HealthResponse, tags=["meta"])
def ready(request: Request) -> HealthResponse:
    """Readiness probe: ok only once the schema index is built."""
    container = _container(request)
    status = "ok" if container.index_ready else "indexing"
    return HealthResponse(status=status, version=__version__, index_ready=container.index_ready)


@meta_router.get("/metrics", tags=["meta"])
def metrics(request: Request) -> dict[str, float | int]:
    """Process-lifetime usage/cost counters."""
    return _container(request).metrics.snapshot()


@router.get("/databases", response_model=list[DatabaseInfo], tags=["databases"])
def list_databases(request: Request) -> list[DatabaseInfo]:
    """List databases available in the dropdown."""
    container = _container(request)
    infos: list[DatabaseInfo] = []
    for spec in container.registry.all():
        engine = container.engine_for(spec)
        infos.append(
            DatabaseInfo(
                name=spec.name,
                description=spec.description,
                table_count=len(engine.list_tables()),
            )
        )
    return infos


@router.post("/index", response_model=list[IndexResponse], tags=["databases"])
@limiter.limit("6/minute")
def reindex(request: Request, force: bool = False) -> list[IndexResponse]:
    """Rebuild the schema vector index for all databases."""
    results = _container(request).build_index(force=force)
    return [
        IndexResponse(
            database=r.database,
            indexed_tables=r.indexed_tables,
            skipped_unchanged=r.skipped_unchanged,
            index_version=r.index_version,
        )
        for r in results
    ]


@router.post("/query", response_model=QueryResponse, tags=["query"])
@limiter.limit("20/minute")
def run_query(request: Request, payload: QueryRequest) -> QueryResponse:
    """Convert a natural-language question to SQL, execute it, and return results."""
    container = _container(request)
    if len(payload.question) > container.settings.max_question_chars:
        raise ValidationError(
            "Question is too long.",
            details={"max_chars": container.settings.max_question_chars},
        )
    return container.query_service.run(payload)
