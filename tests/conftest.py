"""Shared pytest fixtures and synthetic image generators."""

from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient bound to the application."""
    return TestClient(app, raise_server_exceptions=False)


def make_crisp_vector_png(width: int = 160, height: int = 160) -> bytes:
    """Generate a crisp multi-color geometric PNG fixture."""
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, 76, 76], fill=(220, 40, 40))
    draw.ellipse([84, 16, 144, 76], fill=(30, 110, 220))
    draw.polygon([(46, 90), (16, 144), (76, 144)], fill=(30, 170, 80))
    draw.rectangle([88, 92, 140, 140], fill=(240, 190, 20))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_gradient_png(width: int = 160, height: int = 160) -> bytes:
    """Generate a smooth RGB gradient PNG fixture."""
    x = np.linspace(0, 255, width, dtype=np.uint8)
    y = np.linspace(0, 255, height, dtype=np.uint8)
    xv, yv = np.meshgrid(x, y)
    b = ((xv.astype(np.uint16) + yv.astype(np.uint16)) // 2).astype(np.uint8)
    rgb = np.stack([xv, yv, b], axis=-1)
    img = Image.fromarray(rgb, mode="RGB")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_rgba_png(width: int = 80, height: int = 80) -> bytes:
    """Generate an RGBA PNG with transparent background and opaque shapes."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 70, 70], fill=(10, 150, 230, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg_bytes(width: int = 80, height: int = 60, *, mode: str = "RGB") -> bytes:
    """Generate a valid JPEG image in the specified color mode."""
    img = Image.new(mode, (width, height), (200, 100, 50) if mode == "RGB" else (20, 100, 180, 10))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()
