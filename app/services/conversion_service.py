"""Orchestration service for image-to-SVG conversion in the image toolkit."""

import re
import time
from pathlib import PurePosixPath

from app.schemas.convert import QualityPreset, SvgConversionResponse, get_preset_config
from app.services.imaging.preprocessor import preprocess_image
from app.services.imaging.vectorizer import count_svg_paths, vectorize_to_svg
from app.validator.image_validator import validate_image_payload

_NON_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")


def sanitize_filename_stem(filename: str | None) -> str:
    """Strip directory paths and unsafe characters from an uploaded filename stem."""
    if not filename:
        return "converted"

    # Normalize Windows separators before extracting the basename.
    basename = PurePosixPath(filename.replace("\\", "/")).name
    stem = PurePosixPath(basename).stem
    sanitized = _NON_SAFE_STEM_RE.sub("_", stem).strip("_-")
    return sanitized or "converted"


def convert_image_to_svg(
    payload: bytes,
    *,
    filename: str | None,
    preset: QualityPreset,
    max_upload_bytes: int,
    max_image_pixels: int,
    max_trace_dimension: int = 2048,
) -> SvgConversionResponse:
    """Validate, preprocess, and vectorize an uploaded image into an SVG response."""
    start_time = time.perf_counter()

    # Step 1: Validate payload size, magic bytes, pixel dimensions, and stream integrity.
    validate_image_payload(
        payload,
        max_upload_bytes=max_upload_bytes,
        max_image_pixels=max_image_pixels,
    )

    # Step 2: Normalize EXIF orientation, color space, and working trace resolution.
    preprocessed = preprocess_image(
        payload,
        max_trace_dimension=max_trace_dimension,
        preset=preset.value,
    )

    # Step 3: Resolve preset configuration, trace to SVG, and normalize for Illustrator.
    config = get_preset_config(preset)
    svg_content = vectorize_to_svg(
        preprocessed.png_bytes,
        config,
        width=preprocessed.width,
        height=preprocessed.height,
    )

    elapsed_ms = max(0, round((time.perf_counter() - start_time) * 1000))
    safe_stem = sanitize_filename_stem(filename)
    path_count = count_svg_paths(svg_content)

    return SvgConversionResponse(
        svg=svg_content,
        filename=f"{safe_stem}.svg",
        preset=preset,
        width=preprocessed.source_width,
        height=preprocessed.source_height,
        conversion_time_ms=elapsed_ms,
        path_count=path_count,
    )
