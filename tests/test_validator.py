"""Unit tests for upload validation."""

import pytest

from app.validator.image_validator import (
    PayloadTooLargeError,
    UnsupportedImageError,
    validate_image_payload,
)
from tests.conftest import make_crisp_vector_png, make_jpeg_bytes


def test_validate_valid_png() -> None:
    """Valid PNG payload passes validation and returns dimensions."""
    png_bytes = make_crisp_vector_png(64, 48)
    info = validate_image_payload(png_bytes)
    assert info.format == "PNG"
    assert info.width == 64
    assert info.height == 48


def test_validate_valid_jpeg() -> None:
    """Valid JPEG payload passes validation and returns dimensions."""
    jpeg_bytes = make_jpeg_bytes(80, 60)
    info = validate_image_payload(jpeg_bytes)
    assert info.format == "JPEG"
    assert info.width == 80
    assert info.height == 60


def test_reject_empty_payload() -> None:
    """Empty payload raises UnsupportedImageError."""
    with pytest.raises(UnsupportedImageError) as exc_info:
        validate_image_payload(b"")
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "empty_file"


def test_reject_oversized_bytes() -> None:
    """Payload exceeding max_upload_bytes raises PayloadTooLargeError."""
    png_bytes = make_crisp_vector_png(64, 64)
    with pytest.raises(PayloadTooLargeError) as exc_info:
        validate_image_payload(png_bytes, max_upload_bytes=10)
    assert exc_info.value.status_code == 413
    assert exc_info.value.code == "file_too_large"


def test_reject_invalid_magic_bytes() -> None:
    """Non-JPEG/PNG signature raises UnsupportedImageError."""
    with pytest.raises(UnsupportedImageError) as exc_info:
        validate_image_payload(b"GIF89a\x01\x00\x01\x00\x00\x00\x00;")
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "unsupported_media_type"


def test_reject_pixel_limit_exceeded() -> None:
    """Image exceeding max_image_pixels raises PayloadTooLargeError."""
    png_bytes = make_crisp_vector_png(100, 100)
    with pytest.raises(PayloadTooLargeError) as exc_info:
        validate_image_payload(png_bytes, max_image_pixels=5000)
    assert exc_info.value.status_code == 413
    assert exc_info.value.code == "image_too_large"


def test_reject_truncated_png() -> None:
    """Truncated PNG stream raises UnsupportedImageError."""
    png_bytes = make_crisp_vector_png(64, 64)
    truncated = png_bytes[: len(png_bytes) // 2]
    with pytest.raises(UnsupportedImageError) as exc_info:
        validate_image_payload(truncated)
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "corrupt_image"
