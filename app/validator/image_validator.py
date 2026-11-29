"""Upload acceptance and image integrity validation."""

from dataclasses import dataclass
from io import BytesIO
from typing import Literal

from PIL import Image, ImageFile, UnidentifiedImageError

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class ImageValidationError(Exception):
    """Base exception for rejected image uploads."""

    def __init__(self, message: str, *, status_code: int, code: str) -> None:
        """Initialize the validation error with HTTP status and machine-readable code."""
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class UnsupportedImageError(ImageValidationError):
    """Raised when an upload has an invalid signature or corrupt image stream."""

    def __init__(self, message: str, *, code: str = "invalid_image") -> None:
        """Initialize a 400 Bad Request validation error."""
        super().__init__(message, status_code=400, code=code)


class PayloadTooLargeError(ImageValidationError):
    """Raised when an upload exceeds byte-size or pixel-dimension limits."""

    def __init__(self, message: str, *, code: str = "payload_too_large") -> None:
        """Initialize a 413 Content Too Large validation error."""
        super().__init__(message, status_code=413, code=code)


@dataclass(frozen=True, slots=True)
class ValidatedImageInfo:
    """Metadata extracted from a validated JPEG or PNG upload."""

    format: Literal["JPEG", "PNG"]
    width: int
    height: int


def _has_supported_magic_bytes(payload: bytes) -> bool:
    """Return True if payload starts with a JPEG or PNG magic signature."""
    # Check magic bytes before invoking Pillow to reject non-image payloads early.
    return payload.startswith(_JPEG_MAGIC) or payload.startswith(_PNG_MAGIC)


def validate_image_payload(
    payload: bytes,
    *,
    max_upload_bytes: int = 15_728_640,
    max_image_pixels: int = 25_000_000,
) -> ValidatedImageInfo:
    """Validate upload byte size, magic bytes, pixel dimensions, and stream integrity."""
    # Reject empty uploads immediately.
    if not payload:
        raise UnsupportedImageError("Uploaded file is empty.", code="empty_file")

    # Enforce maximum raw byte size before decoding.
    if len(payload) > max_upload_bytes:
        raise PayloadTooLargeError(
            f"Uploaded file exceeds maximum size of {max_upload_bytes} bytes.",
            code="file_too_large",
        )

    # Verify JPEG or PNG magic bytes.
    if not _has_supported_magic_bytes(payload):
        raise UnsupportedImageError(
            "Unsupported file signature. Only JPEG and PNG images are accepted.",
            code="unsupported_media_type",
        )

    # Explicitly enforce Pillow's decompression bomb guard before decoding pixels.
    Image.MAX_IMAGE_PIXELS = max_image_pixels
    ImageFile.LOAD_TRUNCATED_IMAGES = False

    try:
        with Image.open(BytesIO(payload)) as img:
            image_format = img.format
            width, height = img.size

            # Confirm Pillow identified the stream as JPEG or PNG.
            if image_format not in {"JPEG", "PNG"}:
                raise UnsupportedImageError(
                    "Unsupported image format. Only JPEG and PNG images are accepted.",
                    code="unsupported_media_type",
                )

            # Reject degenerate dimensions and pixel counts exceeding the configured cap.
            if width <= 0 or height <= 0:
                raise UnsupportedImageError(
                    "Image dimensions must be positive.",
                    code="invalid_dimensions",
                )
            if width * height > max_image_pixels:
                raise PayloadTooLargeError(
                    f"Image pixel count ({width * height}) exceeds limit of {max_image_pixels}.",
                    code="image_too_large",
                )

            # Verify container structure and checksums.
            img.verify()

        # Reopen and decode pixel data to catch truncated scanlines or corrupt streams.
        with Image.open(BytesIO(payload)) as decode_img:
            decode_img.load()
    except ImageValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise PayloadTooLargeError(
            f"Image exceeds maximum allowed pixel count of {max_image_pixels}.",
            code="image_too_large",
        ) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise UnsupportedImageError(
            "Image stream is corrupt or truncated.",
            code="corrupt_image",
        ) from exc

    validated_format: Literal["JPEG", "PNG"] = "JPEG" if image_format == "JPEG" else "PNG"
    return ValidatedImageInfo(format=validated_format, width=width, height=height)
