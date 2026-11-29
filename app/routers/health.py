"""Health check API router."""

from fastapi import APIRouter

from app.schemas.convert import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health status and active vectorization engine."""
    # Report readiness without touching imaging or filesystem state.
    return HealthResponse(status="ok", engine="vtracer")
