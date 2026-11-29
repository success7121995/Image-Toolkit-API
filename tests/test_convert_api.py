"""End-to-end API and visual fidelity tests for POST /api/v1/convert."""

from io import BytesIO
from typing import Any

import cairosvg
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from skimage.metrics import structural_similarity as ssim

from app.config import Settings, get_settings
from app.main import app
from tests.conftest import (
    make_crisp_vector_png,
    make_gradient_png,
    make_jpeg_bytes,
)


def _rasterize_svg_to_rgb_array(svg_bytes: bytes, width: int, height: int) -> np.ndarray[Any, Any]:
    """Rasterize SVG XML bytes into an RGB numpy array at exact dimensions."""
    png_bytes = cairosvg.svg2png(bytestring=svg_bytes, output_width=width, output_height=height)
    with Image.open(BytesIO(png_bytes)) as img:
        return np.asarray(img.convert("RGB"))


def _png_bytes_to_rgb_array(png_bytes: bytes) -> np.ndarray[Any, Any]:
    """Decode PNG bytes into an RGB numpy array."""
    with Image.open(BytesIO(png_bytes)) as img:
        return np.asarray(img.convert("RGB"))


def test_convert_png_default_ultra_and_headers(client: TestClient) -> None:
    """POST /api/v1/convert converts PNG with default ultra preset and expected headers."""
    png_bytes = make_crisp_vector_png(120, 100)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("../../my bad@file!.png", png_bytes, "image/png")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/svg+xml; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="my_bad_file.svg"'
    assert int(response.headers["x-conversion-time-ms"]) >= 0
    assert response.headers["x-source-width"] == "120"
    assert response.headers["x-source-height"] == "100"
    assert int(response.headers["x-path-count"]) > 0
    assert "<svg" in response.text


def test_convert_jpeg_with_balanced_preset(client: TestClient) -> None:
    """POST /api/v1/convert accepts JPEG and explicit preset parameter."""
    jpeg_bytes = make_jpeg_bytes(80, 60)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("photo.jpeg", jpeg_bytes, "image/jpeg")},
        data={"preset": "balanced"},
    )
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="photo.svg"'
    assert response.headers["x-source-width"] == "80"
    assert response.headers["x-source-height"] == "60"


def test_convert_invalid_preset_returns_422(client: TestClient) -> None:
    """Invalid preset value returns 422 Unprocessable Entity."""
    png_bytes = make_crisp_vector_png(32, 32)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("test.png", png_bytes, "image/png")},
        data={"preset": "nonexistent"},
    )
    assert response.status_code == 422


def test_convert_missing_file_returns_422(client: TestClient) -> None:
    """Missing file field returns 422 Unprocessable Entity."""
    response = client.post("/api/v1/convert", data={"preset": "ultra"})
    assert response.status_code == 422


def test_convert_unsupported_signature_returns_400(client: TestClient) -> None:
    """Unsupported file signature returns 400 JSON ErrorResponse."""
    response = client.post(
        "/api/v1/convert",
        files={"file": ("doc.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "unsupported_media_type"
    assert "detail" in body


def test_convert_oversized_file_returns_413(client: TestClient) -> None:
    """Upload exceeding MAX_UPLOAD_BYTES returns 413 JSON ErrorResponse."""
    app.dependency_overrides[get_settings] = lambda: Settings(
        max_upload_bytes=32,
        max_image_pixels=25_000_000,
    )
    try:
        png_bytes = make_crisp_vector_png(64, 64)
        response = client.post(
            "/api/v1/convert",
            files={"file": ("big.png", png_bytes, "image/png")},
        )
        assert response.status_code == 413
        body = response.json()
        assert body["code"] == "file_too_large"
    finally:
        app.dependency_overrides.clear()


def test_convert_unexpected_error_returns_sanitized_500(
    client: TestClient,
    monkeypatch: Any,
) -> None:
    """Unexpected internal error returns sanitized 500 JSON ErrorResponse."""

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("sensitive internal detail")

    monkeypatch.setattr("app.routers.convert.convert_image_to_svg", _boom)
    png_bytes = make_crisp_vector_png(32, 32)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert response.status_code == 500
    body = response.json()
    assert body == {"detail": "Internal server error.", "code": "internal_error"}


def test_visual_fidelity_crisp_vector_ssim(client: TestClient) -> None:
    """Crisp multi-color vector fixture achieves SSIM >= 0.95 under ultra preset."""
    png_bytes = make_crisp_vector_png(160, 160)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("crisp.png", png_bytes, "image/png")},
        data={"preset": "ultra"},
    )
    assert response.status_code == 200

    src_arr = _png_bytes_to_rgb_array(png_bytes)
    out_arr = _rasterize_svg_to_rgb_array(response.content, 160, 160)
    score = float(ssim(src_arr, out_arr, channel_axis=2))
    assert score >= 0.95, f"Expected SSIM >= 0.95 on crisp fixture, got {score:.4f}"


def test_visual_fidelity_gradient_ssim(client: TestClient) -> None:
    """Smooth gradient fixture achieves SSIM >= 0.90 under ultra preset."""
    png_bytes = make_gradient_png(160, 160)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("gradient.png", png_bytes, "image/png")},
        data={"preset": "ultra"},
    )
    assert response.status_code == 200

    src_arr = _png_bytes_to_rgb_array(png_bytes)
    out_arr = _rasterize_svg_to_rgb_array(response.content, 160, 160)
    score = float(ssim(src_arr, out_arr, channel_axis=2))
    assert score >= 0.90, f"Expected SSIM >= 0.90 on gradient fixture, got {score:.4f}"


def test_convert_root_alias_route(client: TestClient) -> None:
    """POST /convert works alongside /api/v1/convert for reverse-proxy path stripping."""
    png_bytes = make_crisp_vector_png(64, 64)
    response = client.post(
        "/convert",
        files={"file": ("alias.png", png_bytes, "image/png")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/svg+xml; charset=utf-8"
    assert "<svg" in response.text
