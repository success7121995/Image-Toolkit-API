"""Unit tests for vtracer vectorization and preset configurations."""

from types import SimpleNamespace

import pytest

from app.schemas.convert import QualityPreset, get_preset_config
from app.services.imaging import vectorizer
from app.services.imaging.vectorizer import (
    VectorizationError,
    _normalize_svg_for_illustrator,
    vectorize_to_svg,
)
from tests.conftest import make_crisp_vector_png


@pytest.mark.parametrize("preset", list(QualityPreset))
def test_vectorize_all_presets_produce_svg(preset: QualityPreset) -> None:
    """Every QualityPreset produces a valid SVG document."""
    png_bytes = make_crisp_vector_png(64, 64)
    config = get_preset_config(preset)
    svg = vectorize_to_svg(png_bytes, config)
    assert "<svg" in svg
    assert "</svg>" in svg


def test_ultra_preset_matches_specification() -> None:
    """Ultra preset matches the canonical Illustrator-tuned fidelity parameters."""
    cfg = get_preset_config(QualityPreset.ULTRA)
    assert cfg.colormode == "color"
    assert cfg.hierarchical == "stacked"
    assert cfg.mode == "spline"
    assert cfg.filter_speckle == 4
    assert cfg.color_precision == 8
    assert cfg.layer_difference == 6
    assert cfg.corner_threshold == 50
    assert cfg.length_threshold == 4.0
    assert cfg.max_iterations == 12
    assert cfg.splice_threshold == 45
    assert cfg.path_precision == 3


def test_vectorize_invalid_bytes_raises_vectorization_error() -> None:
    """Corrupt input to vtracer raises VectorizationError."""
    cfg = get_preset_config(QualityPreset.ULTRA)
    with pytest.raises(VectorizationError):
        vectorize_to_svg(b"not-a-png", cfg)


def test_vectorize_resolves_converter_from_vtracer_module(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve the converter dynamically for vtracer distributions without typed attributes."""
    monkeypatch.setattr(
        vectorizer,
        "vtracer",
        SimpleNamespace(convert_raw_image_to_svg=lambda *args, **kwargs: "<svg></svg>"),
    )
    cfg = get_preset_config(QualityPreset.ULTRA)

    svg = vectorize_to_svg(b"png-bytes", cfg)

    assert svg == "<svg></svg>"


def test_normalize_svg_sets_dimensions_and_strips_whitespace() -> None:
    """SVG normalization sets width, height, viewBox and removes inter-tag whitespace."""
    raw_svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1">\n'
        '  <path d="M0 0 L10 10 Z" fill="#000000" />\n'
        "</svg>\n"
    )
    normalized = _normalize_svg_for_illustrator(raw_svg, width=100, height=80)
    assert 'width="100"' in normalized
    assert 'height="80"' in normalized
    assert 'viewBox="0 0 100 80"' in normalized
    assert ">\n" not in normalized
    assert normalized.startswith("<svg ")
    assert normalized.endswith("</svg>")


def test_normalize_svg_malformed_raises_vectorization_error() -> None:
    """Malformed SVG input raises VectorizationError."""
    with pytest.raises(VectorizationError):
        _normalize_svg_for_illustrator("not an svg", width=10, height=10)
