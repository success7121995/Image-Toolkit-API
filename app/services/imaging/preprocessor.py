"""Local Pillow preprocessing for EXIF orientation, sRGB, and resolution capping."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageCms, ImageOps


@dataclass(frozen=True, slots=True)
class PreprocessedImage:
    """Normalized lossless PNG buffer, trace dimensions, and source dimensions."""

    png_bytes: bytes
    width: int
    height: int
    source_width: int
    source_height: int


def _has_alpha_channel(image: Image.Image) -> bool:
    """Return True if the image mode or palette carries alpha transparency."""
    # Check both explicit alpha modes and paletted PNGs with a transparency chunk.
    if image.mode in {"RGBA", "LA", "PA", "RGBa"}:
        return True
    return image.mode == "P" and "transparency" in image.info


def _convert_to_srgb(image: Image.Image, *, target_mode: str) -> Image.Image:
    """Convert an image to sRGB RGB or RGBA, applying any embedded ICC profile."""
    icc_profile = image.info.get("icc_profile")
    # Convert to target mode first if the source is paletted, grayscale, or CMYK.
    working = image.convert(target_mode) if image.mode != target_mode else image

    if isinstance(icc_profile, bytes) and icc_profile:
        try:
            src_profile = ImageCms.ImageCmsProfile(BytesIO(icc_profile))
            dst_profile = ImageCms.createProfile("sRGB")
            converted = ImageCms.profileToProfile(
                working,
                src_profile,
                dst_profile,
                outputMode=target_mode,
            )
            if converted is not None:
                return converted
        except Exception:
            # Fall back to the direct mode conversion if ICC transformation fails.
            return working

    return working


def preprocess_image(
    payload: bytes,
    *,
    max_trace_dimension: int = 2048,
    preset: str | None = None,
) -> PreprocessedImage:
    """Normalize EXIF orientation, sRGB color space, and working trace resolution."""
    with Image.open(BytesIO(payload)) as raw_image:
        # Apply EXIF orientation tags so pixel data matches visual orientation.
        transposed = ImageOps.exif_transpose(raw_image)
        target_mode = "RGBA" if _has_alpha_channel(transposed) else "RGB"
        normalized = _convert_to_srgb(transposed, target_mode=target_mode)

        source_width, source_height = normalized.size
        longest_side = max(source_width, source_height)

        # Proportionally cap working resolution for curve tracing to avoid bloated SVGs.
        if preset != "lossless_grid" and longest_side > max_trace_dimension:
            scale = max_trace_dimension / longest_side
            trace_width = max(1, round(source_width * scale))
            trace_height = max(1, round(source_height * scale))
            normalized = normalized.resize((trace_width, trace_height), Image.Resampling.LANCZOS)

        # Encode as lossless PNG in memory for deterministic vtracer input.
        output_buffer = BytesIO()
        normalized.save(output_buffer, format="PNG")
        return PreprocessedImage(
            png_bytes=output_buffer.getvalue(),
            width=normalized.width,
            height=normalized.height,
            source_width=source_width,
            source_height=source_height,
        )
