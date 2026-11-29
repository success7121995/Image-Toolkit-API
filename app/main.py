"""FastAPI application entrypoint and exception handler registration."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import convert, health
from app.schemas.convert import ErrorResponse
from app.services.imaging.vectorizer import VectorizationError
from app.validator.image_validator import ImageValidationError


async def _handle_validation_error(_request: Request, exc: ImageValidationError) -> JSONResponse:
    """Convert domain validation errors into standardized ErrorResponse JSON."""
    body = ErrorResponse(detail=exc.message, code=exc.code)
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


async def _handle_vectorization_error(_request: Request, _exc: VectorizationError) -> JSONResponse:
    """Return a sanitized 500 error when vtracer fails."""
    body = ErrorResponse(
        detail="Vectorization failed due to an internal error.",
        code="vectorization_error",
    )
    return JSONResponse(status_code=500, content=body.model_dump())


async def _handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    """Return a sanitized 500 error for any unhandled exception."""
    body = ErrorResponse(detail="Internal server error.", code="internal_error")
    return JSONResponse(status_code=500, content=body.model_dump())


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    origins = [origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()]

    application = FastAPI(
        title="Image Toolkit API",
        version="0.1.0",
        description="Stateless, offline image processing toolkit with raster-to-SVG conversion.",
    )

    # Expose custom conversion metadata headers to browser clients.
    # Disable allow_credentials when wildcard origin is configured per CORS spec.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials="*" not in origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "Content-Disposition",
            "X-Conversion-Time-Ms",
            "X-Source-Width",
            "X-Source-Height",
            "X-Path-Count",
        ],
    )

    # Register domain and fallback exception handlers without leaking stack traces.
    application.add_exception_handler(ImageValidationError, _handle_validation_error)  # type: ignore[arg-type]
    application.add_exception_handler(VectorizationError, _handle_vectorization_error)  # type: ignore[arg-type]
    application.add_exception_handler(Exception, _handle_unexpected_error)

    # Register thin API routers (expose /convert for proxy prefix stripping and /api/v1/convert).
    application.include_router(health.router)
    application.include_router(convert.router)
    application.include_router(convert.router, prefix="/api/v1")

    return application


app = create_app()
