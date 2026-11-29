"""Image conversion API router for the toolkit."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.schemas.convert import ErrorResponse, QualityPreset
from app.services.conversion_service import convert_image_to_svg

router = APIRouter(prefix="/api/v1", tags=["convert"])


@router.post(
    "/convert",
    response_class=Response,
    responses={
        200: {
            "content": {"image/svg+xml": {}},
            "description": "Vectorized UTF-8 SVG image.",
        },
        400: {"model": ErrorResponse, "description": "Unsupported or corrupt image."},
        413: {
            "model": ErrorResponse,
            "description": "Image exceeds size or pixel limits.",
        },
        500: {"model": ErrorResponse, "description": "Unexpected vectorization error."},
    },
)
async def convert_image(
    file: Annotated[UploadFile, File(...)],
    preset: Annotated[QualityPreset, Form()] = QualityPreset.ULTRA,
    settings: Annotated[Settings, Depends(get_settings)] = ...,  # type: ignore[assignment]
) -> Response:
    """Accept a JPEG/PNG upload, offload vectorization, and return raw SVG XML."""
    # Read uploaded bytes into memory; no temporary files are written to disk.
    payload = await file.read()

    # Offload CPU-bound validation, preprocessing, and vtracer execution to a threadpool.
    result = await run_in_threadpool(
        convert_image_to_svg,
        payload,
        filename=file.filename,
        preset=preset,
        max_upload_bytes=settings.max_upload_bytes,
        max_image_pixels=settings.max_image_pixels,
        max_trace_dimension=settings.max_trace_dimension,
    )

    headers = {
        "Content-Disposition": f'attachment; filename="{result.filename}"',
        "X-Conversion-Time-Ms": str(result.conversion_time_ms),
        "X-Source-Width": str(result.width),
        "X-Source-Height": str(result.height),
        "X-Path-Count": str(result.path_count),
    }
    return Response(
        content=result.svg.encode("utf-8"),
        media_type="image/svg+xml; charset=utf-8",
        headers=headers,
    )
