"""Illustrator compatibility, file-size regression, and high-res fidelity tests."""

import xml.etree.ElementTree as ET
from io import BytesIO
from typing import Any

import cairosvg
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from skimage.metrics import structural_similarity as ssim


def _make_highres_noisy_gradient_png(width: int = 2400, height: int = 1800) -> bytes:
    """Generate a synthetic 2400x1800 multi-band gradient with shapes and subtle noise."""
    rng = np.random.default_rng(seed=42)
    x = np.linspace(0, 255, width, dtype=np.float32)
    y = np.linspace(0, 255, height, dtype=np.float32)
    xv, yv = np.meshgrid(x, y)
    # Quantize gradient into smooth 16-level perceptual bands so vtracer layers them cleanly.
    r = np.round(xv / 16.0) * 16.0
    g = np.round(yv / 16.0) * 16.0
    b = np.round((0.5 * xv + 0.5 * (255.0 - yv)) / 16.0) * 16.0
    base = np.stack([r, g, b], axis=-1)
    noise = rng.normal(loc=0.0, scale=0.5, size=(height, width, 3))
    noisy = np.clip(base + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(noisy, mode="RGB")
    draw = ImageDraw.Draw(img)
    draw.rectangle([200, 200, 900, 800], fill=(220, 45, 55))
    draw.ellipse([1100, 250, 1900, 1050], fill=(35, 115, 225))
    draw.polygon([(400, 1100), (950, 1600), (200, 1600)], fill=(30, 175, 85))
    draw.rounded_rectangle([1200, 1150, 2150, 1650], radius=60, fill=(245, 195, 25))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _rasterize_svg(svg_bytes: bytes, width: int, height: int) -> np.ndarray[Any, Any]:
    """Rasterize SVG bytes to an RGB numpy array at target dimensions."""
    png_bytes = cairosvg.svg2png(bytestring=svg_bytes, output_width=width, output_height=height)
    with Image.open(BytesIO(png_bytes)) as img:
        return np.asarray(img.convert("RGB"))


def test_highres_noisy_gradient_illustrator_size_and_ssim(client: TestClient) -> None:
    """2400x1800 noisy gradient under ultra stays < 2.5 MB, Illustrator-valid, SSIM >= 0.92."""
    png_bytes = _make_highres_noisy_gradient_png(2400, 1800)
    response = client.post(
        "/api/v1/convert",
        files={"file": ("highres_gradient.png", png_bytes, "image/png")},
        data={"preset": "ultra"},
    )
    assert response.status_code == 200
    assert response.headers["x-source-width"] == "2400"
    assert response.headers["x-source-height"] == "1800"
    assert int(response.headers["x-path-count"]) > 0

    svg_bytes = response.content
    assert len(svg_bytes) < 2_500_000, f"SVG too large: {len(svg_bytes)} bytes"

    # Verify Illustrator-compatible root <svg> attributes and compact inter-element XML.
    root = ET.fromstring(svg_bytes)
    assert root.get("width") == "2048"
    assert root.get("height") == "1536"
    assert root.get("viewBox") == "0 0 2048 1536"
    assert "\n<path" not in response.text

    with Image.open(BytesIO(png_bytes)) as src_img:
        src_arr = np.asarray(src_img.convert("RGB"))
    out_arr = _rasterize_svg(svg_bytes, 2400, 1800)
    score = float(ssim(src_arr, out_arr, channel_axis=2))
    assert score >= 0.92, f"Expected SSIM >= 0.92 on 2400x1800 fixture, got {score:.4f}"
