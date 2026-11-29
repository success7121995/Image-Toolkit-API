"""Unit tests for Pillow preprocessing."""

from io import BytesIO

from PIL import Image

from app.services.imaging.preprocessor import preprocess_image
from tests.conftest import make_jpeg_bytes, make_rgba_png


def test_preprocess_applies_exif_orientation() -> None:
    """EXIF orientation tag 6 swaps width and height during preprocessing."""
    img = Image.new("RGB", (100, 50), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # Rotate 90 degrees CW
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif)

    result = preprocess_image(buf.getvalue())
    assert result.width == 50
    assert result.height == 100

    with Image.open(BytesIO(result.png_bytes)) as out_img:
        assert out_img.format == "PNG"
        assert out_img.mode == "RGB"
        assert out_img.size == (50, 100)


def test_preprocess_converts_cmyk_to_rgb() -> None:
    """CMYK JPEG is normalized to RGB sRGB PNG."""
    cmyk_bytes = make_jpeg_bytes(40, 30, mode="CMYK")
    result = preprocess_image(cmyk_bytes)
    with Image.open(BytesIO(result.png_bytes)) as out_img:
        assert out_img.mode == "RGB"
        assert out_img.size == (40, 30)


def test_preprocess_preserves_rgba_alpha() -> None:
    """RGBA PNG retains alpha channel after preprocessing."""
    rgba_bytes = make_rgba_png(80, 80)
    result = preprocess_image(rgba_bytes)
    with Image.open(BytesIO(result.png_bytes)) as out_img:
        assert out_img.mode == "RGBA"
        assert out_img.size == (80, 80)


def test_preprocess_caps_resolution_and_skips_lossless_grid() -> None:
    """Images exceeding max_trace_dimension are downscaled unless preset is lossless_grid."""
    img = Image.new("RGB", (3000, 1500), (20, 120, 220))
    buf = BytesIO()
    img.save(buf, format="PNG")
    payload = buf.getvalue()

    capped = preprocess_image(payload, max_trace_dimension=2048, preset="ultra")
    assert capped.source_width == 3000
    assert capped.source_height == 1500
    assert capped.width == 2048
    assert capped.height == 1024

    uncapped = preprocess_image(payload, max_trace_dimension=2048, preset="lossless_grid")
    assert uncapped.width == 3000
    assert uncapped.height == 1500
