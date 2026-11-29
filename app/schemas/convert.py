"""Request, response, and quality preset schemas for SVG conversion."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class QualityPreset(StrEnum):
    """Supported vectorization quality presets."""

    ULTRA = "ultra"
    BALANCED = "balanced"
    PIXEL_EXACT = "pixel_exact"


class VectorizerConfig(BaseModel):
    """Typed parameter set passed to vtracer."""

    model_config = ConfigDict(frozen=True)

    colormode: Literal["color", "binary"] = "color"
    hierarchical: Literal["stacked", "cutout"] = "stacked"
    mode: Literal["spline", "polygon", "none"] = "spline"
    filter_speckle: int
    color_precision: int
    layer_difference: int
    corner_threshold: int
    length_threshold: float
    max_iterations: int
    splice_threshold: int
    path_precision: int


PRESET_CONFIGS: dict[QualityPreset, VectorizerConfig] = {
    QualityPreset.ULTRA: VectorizerConfig(
        colormode="color",
        hierarchical="stacked",
        mode="spline",
        filter_speckle=4,
        color_precision=8,
        layer_difference=6,
        corner_threshold=50,
        length_threshold=4.0,
        max_iterations=12,
        splice_threshold=45,
        path_precision=3,
    ),
    QualityPreset.BALANCED: VectorizerConfig(
        colormode="color",
        hierarchical="stacked",
        mode="spline",
        filter_speckle=8,
        color_precision=6,
        layer_difference=12,
        corner_threshold=60,
        length_threshold=4.5,
        max_iterations=10,
        splice_threshold=45,
        path_precision=2,
    ),
    QualityPreset.PIXEL_EXACT: VectorizerConfig(
        colormode="color",
        hierarchical="stacked",
        mode="polygon",
        filter_speckle=2,
        color_precision=8,
        layer_difference=4,
        corner_threshold=60,
        length_threshold=4.0,
        max_iterations=10,
        splice_threshold=45,
        path_precision=2,
    ),
}


def get_preset_config(preset: QualityPreset) -> VectorizerConfig:
    """Return the immutable vectorizer configuration for a given quality preset."""
    # Look up the preset parameters from the canonical preset table.
    return PRESET_CONFIGS[preset]


class SvgConversionResponse(BaseModel):
    """Canonical metadata and SVG payload returned by the conversion service."""

    svg: str
    filename: str
    preset: QualityPreset
    width: int
    height: int
    conversion_time_ms: int
    path_count: int = 0


class ErrorResponse(BaseModel):
    """Standardized JSON error payload returned on failed requests."""

    detail: str
    code: str


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: Literal["ok"] = "ok"
    engine: Literal["vtracer"] = "vtracer"
