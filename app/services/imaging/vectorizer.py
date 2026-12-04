"""Local deterministic raster-to-SVG vectorization powered by vtracer."""

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import cast

import vtracer

from app.schemas.convert import VectorizerConfig

_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_PATH_OR_RECT_RE = re.compile(r"<(?:path|rect)\b")
_SVG_OPEN_TAG_RE = re.compile(r"<svg\b[^>]*>")
_INTER_TAG_WHITESPACE_RE = re.compile(r">\s+<")

ET.register_namespace("", _SVG_NAMESPACE)


class VectorizationError(Exception):
    """Raised when vtracer fails to produce valid SVG output."""


def count_svg_paths(svg_content: str) -> int:
    """Return the number of vector <path> and <rect> elements in an SVG string."""
    # Count path and rect tags directly to report vector complexity in response headers.
    return len(_PATH_OR_RECT_RE.findall(svg_content))


def _normalize_svg_for_illustrator(
    svg_output: str,
    *,
    width: int | None,
    height: int | None,
) -> str:
    """Normalize root SVG attributes for Adobe Illustrator and strip inter-element whitespace."""
    match = _SVG_OPEN_TAG_RE.search(svg_output)
    closing_idx = svg_output.rfind("</svg>")
    if match is None or closing_idx == -1 or closing_idx < match.end():
        raise VectorizationError("Vectorization engine returned malformed SVG XML.")

    # Parse only the root <svg ...> tag to avoid building a full DOM for large SVGs.
    open_tag = match.group(0)
    try:
        root = ET.fromstring(f"{open_tag}</svg>")
    except ET.ParseError as exc:
        raise VectorizationError(
            "Vectorization engine returned malformed SVG XML."
        ) from exc

    # Resolve trace dimensions from explicit arguments or existing SVG attributes.
    resolved_width = str(width) if width is not None else root.get("width", "")
    resolved_height = str(height) if height is not None else root.get("height", "")

    if resolved_width and resolved_height:
        root.set("width", resolved_width)
        root.set("height", resolved_height)
        root.set("viewBox", f"0 0 {resolved_width} {resolved_height}")

    normalized_shell = ET.tostring(root, encoding="unicode", short_empty_elements=False)
    normalized_open_tag = normalized_shell[: normalized_shell.index(">") + 1]
    body = _INTER_TAG_WHITESPACE_RE.sub("><", svg_output[match.end() : closing_idx].strip())
    return f"{normalized_open_tag}{body}</svg>"


def vectorize_to_svg(
    png_bytes: bytes,
    config: VectorizerConfig,
    *,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Convert lossless PNG bytes into a compact, Illustrator-ready UTF-8 SVG string."""
    try:
        # Invoke vtracer strictly in memory using the resolved preset parameters.
        converter_attribute = "convert_raw_image_to_svg"
        convert_raw_image_to_svg = cast(
            Callable[..., str], getattr(vtracer, converter_attribute)
        )
        svg_output = convert_raw_image_to_svg(
            png_bytes,
            img_format="png",
            colormode=config.colormode,
            hierarchical=config.hierarchical,
            mode=config.mode,
            filter_speckle=config.filter_speckle,
            color_precision=config.color_precision,
            layer_difference=config.layer_difference,
            corner_threshold=config.corner_threshold,
            length_threshold=config.length_threshold,
            max_iterations=config.max_iterations,
            splice_threshold=config.splice_threshold,
            path_precision=config.path_precision,
        )
    except Exception as exc:
        raise VectorizationError("Vectorization engine failed.") from exc

    # Ensure the engine returned a non-empty SVG document.
    if not svg_output or "<svg" not in svg_output:
        raise VectorizationError("Vectorization engine returned invalid SVG output.")

    return _normalize_svg_for_illustrator(svg_output, width=width, height=height)
