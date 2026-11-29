# Image Toolkit API — Architecture Summary

## 1. System Overview

A stateless, offline FastAPI image toolkit that converts raster images (`.jpg`, `.jpeg`, `.png`) into high-fidelity, full-color `.svg` vector graphics. It is structured for additional image operations as independent routers and services.

### Dual-Tier Fidelity Strategy

True curve-based raster-to-vector conversion cannot achieve mathematical 0% loss on continuous-tone photographs because discrete square pixels must be fitted into continuous Bézier splines and color layers. Conversely, 1-to-1 pixel-to-rectangle mapping achieves 100% mathematical exactness but creates oversized DOM-heavy SVGs on large images.

To satisfy both requirements cleanly, the service provides two deterministic vectorization modes:

1. **Perceptual Curve/Polygon Tracing (`vtracer` — Default `ultra`, `balanced`, `pixel_exact`):**
    - Normalizes EXIF rotation and converts color spaces to sRGB (`RGB`/`RGBA` with alpha preserved) via Pillow.
    - Caps working trace resolution at `MAX_TRACE_DIMENSION` (default `2048` px on the longest side) using `Image.Resampling.LANCZOS` so vector curves stay compact and Adobe Illustrator-ready without tracing redundant micro-pixels.
    - Traces shapes using 24-bit color precision (`color_precision=8`), tuned gradient layering (`layer_difference=6`), light speckle filtering (`filter_speckle=4`), `path_precision=3`, and `hierarchical="stacked"` layering to eliminate anti-aliased hairline gaps while keeping SVGs compact and smooth in Adobe Illustrator.
2. **100% Mathematically Lossless Pixel Grid (`lossless_grid`):**
    - Converts horizontal runs of identical `RGB`/`RGBA` pixels into run-length-encoded SVG `<rect>` elements via NumPy/Pillow.
    - Guarantees bit-for-bit color and spatial preservation (`SSIM == 1.0`) for icons, sprites, QR/barcodes, and pixel art, bounded by `MAX_LOSSLESS_GRID_PIXELS` (default `65536` / 256×256 px) to prevent multi-megabyte XML payloads.
3. **Strict No-Raster-Wrapper Rule:**
    - Embedding base64-encoded PNG/JPEG data inside an SVG `<image>` tag is prohibited; every output must consist purely of vector elements (`<path>` or `<rect>`).

---

## 2. End-to-End Request Pipeline

```text
Client (multipart/form-data)
  │
  ▼
app/routers/convert.py              # Thin HTTP adapter; offloads CPU work via run_in_threadpool
  │
  ▼
app/services/conversion_service.py  # Orchestrates pipeline & measures conversion latency
  ├──► app/validator/image_validator.py         # Byte-size cap, magic bytes, pixel limit, preset bounds
  ├──► app/services/imaging/preprocessor.py     # EXIF transpose, RGB/RGBA sRGB, MAX_TRACE_DIMENSION LANCZOS cap
  └──► Engine dispatch by QualityPreset:
         ├──► ultra | balanced | pixel_exact ──► app/services/imaging/vectorizer.py (vtracer + Illustrator XML normalization)
         └──► lossless_grid                  ──► app/services/imaging/grid_vectorizer.py (RLE <rect>)
  │
  ▼
HTTP 200 Response (image/svg+xml + X-Conversion-Time-Ms, X-Source-Width, X-Source-Height, X-Path-Count)
```

All processing occurs strictly in memory (`bytes` / `BytesIO` / `numpy.ndarray`). No temporary files are written to disk.

---

## 3. Module Responsibilities

| Module                                    | Responsibility                                                                                                                                                                                | Forbidden                                                |
| :---------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------- |
| `app/main.py`                             | Instantiates FastAPI app, configures `CORSMiddleware` (exposing `X-*` headers), registers global exception handlers (`ErrorResponse`), and mounts `health` and `convert` routers. | Endpoint logic or image processing imports.              |
| `app/config.py`                           | Loads environment settings via `pydantic-settings` (`PORT`, `ALLOWED_ORIGINS`, `MAX_UPLOAD_BYTES`, `MAX_IMAGE_PIXELS`, `MAX_TRACE_DIMENSION`).                                 | Request handling or business logic.                      |
| `app/routers/health.py`                   | Exposes `GET /health` for Docker health checks and load balancers.                                                                                                                            | Business logic or engine imports.                        |
| `app/routers/convert.py`                  | Parses `UploadFile` and `QualityPreset`, calls `run_in_threadpool`, builds `Response`.                                                                                                        | Direct Pillow/`vtracer`/NumPy calls or validation logic. |
| `app/schemas/convert.py`                  | Defines `QualityPreset` enum, `VectorizerConfig`, `SvgConversionResponse`, and `ErrorResponse`.                                                                                               | I/O operations or transformation functions.              |
| `app/validator/image_validator.py`        | Validates payload size (`MAX_UPLOAD_BYTES`), magic bytes (`JPEG`/`PNG`), global pixel cap (`MAX_IMAGE_PIXELS`), `lossless_grid` pixel cap (`MAX_LOSSLESS_GRID_PIXELS`), and stream integrity. | Mutating image pixels or running vectorizers.            |
| `app/services/conversion_service.py`      | Coordinates validator -> preprocessor -> engine dispatch and computes metadata headers.                                                                                                       | Raw FastAPI `Request`/`Response` objects.                |
| `app/services/imaging/preprocessor.py`    | Runs `ImageOps.exif_transpose`, normalizes image mode to `RGB` or `RGBA`, and caps longest side to `MAX_TRACE_DIMENSION` via `LANCZOS` (skipped for `lossless_grid`).                        | HTTP exceptions or file-size validation.                 |
| `app/services/imaging/vectorizer.py`      | Executes `vtracer.convert_raw_image_to_svg` and normalizes root `<svg>` (`width`, `height`, `viewBox`) + strips inter-path whitespace for Adobe Illustrator compatibility.                    | Upload validation or Pillow preprocessing.               |
| `app/services/imaging/grid_vectorizer.py` | Emits run-length-encoded `<rect>` SVG XML from normalized `RGB`/`RGBA` pixel arrays for `lossless_grid`.                                                                                      | Upload validation or external network/file I/O.          |

---

## 4. Quality Presets (`app/schemas/convert.py`)

`preset` defaults to `"ultra"`.

### Curve & Polygon Presets (`vtracer`)

| `vtracer` Parameter | `ultra` (Default) | `balanced`  | `pixel_exact` | Purpose                                                    |
| :------------------ | :---------------- | :---------- | :------------ | :--------------------------------------------------------- |
| `colormode`         | `"color"`         | `"color"`   | `"color"`     | Full-color RGB/RGBA tracing                                |
| `hierarchical`      | `"stacked"`       | `"stacked"` | `"stacked"`   | Layers shapes to prevent hairline gaps                     |
| `mode`              | `"spline"`        | `"spline"`  | `"polygon"`   | Smooth Bézier curves vs. sharp polygon edges               |
| `filter_speckle`    | `4`               | `8`         | `2`           | Suppresses micro-noise paths while preserving detail       |
| `color_precision`   | `8`               | `6`         | `8`           | Significant bits per RGB channel (`8` = full 24-bit color) |
| `layer_difference`  | `6`               | `12`        | `4`           | Minimum color delta between stacked gradient layers        |
| `corner_threshold`  | `50`              | `60`        | `60`          | Angle threshold (degrees) for sharp corners                |
| `length_threshold`  | `4.0`             | `4.5`       | `4.0`         | Minimum segment length before curve subdivision            |
| `max_iterations`    | `12`              | `10`        | `10`          | Curve-fitting refinement passes                            |
| `splice_threshold`  | `45`              | `45`        | `45`          | Angle threshold for splicing adjacent splines              |
| `path_precision`    | `3`               | `2`         | `2`           | Decimal precision of SVG path coordinates                  |

### Exact Pixel Grid Preset (`grid_vectorizer.py`)

| Preset          | Engine            | Output Elements                                                | Pixel Cap                                    | Fidelity Guarantee                                                                        |
| :-------------- | :---------------- | :------------------------------------------------------------- | :------------------------------------------- | :---------------------------------------------------------------------------------------- |
| `lossless_grid` | NumPy RLE Emitter | `<rect x y width height="1" fill="..." [fill-opacity="..."]/>` | `MAX_LOSSLESS_GRID_PIXELS` (default `65536`) | 100% mathematically lossless (`SSIM == 1.0`); omits fully transparent (`alpha == 0`) runs |

---

## 5. API Contract

### `GET /health`

- **Response (`200 OK`):**
    ```json
    {
        "status": "ok",
        "engines": ["vtracer", "lossless_grid"]
    }
    ```

### `POST /api/v1/convert`

- **Request:** `multipart/form-data`
    - `file` (required): Binary image (`.jpg`, `.jpeg`, `.png`).
    - `preset` (optional, default `"ultra"`): `"ultra" | "balanced" | "pixel_exact" | "lossless_grid"`.
- **Success Response (`200 OK`):**
    - **Body:** Raw UTF-8 XML (`<svg ...>...</svg>`)
    - **Headers:**
        - `Content-Type: image/svg+xml; charset=utf-8`
        - `Content-Disposition: attachment; filename="<sanitized_stem>.svg"`
        - `X-Conversion-Time-Ms: <int>`
        - `X-Source-Width: <int>`
        - `X-Source-Height: <int>`
        - `X-Path-Count: <int>`
- **Error Responses (JSON `ErrorResponse`):**
    ```json
    {
        "error": {
            "code": "UNSUPPORTED_MEDIA_TYPE | PAYLOAD_TOO_LARGE | GRID_DIMENSION_EXCEEDED | INVALID_IMAGE | VECTORIZATION_FAILED",
            "message": "Human-readable error description"
        }
    }
    ```

    - `400 Bad Request`: Unsupported file signature (not valid JPEG/PNG) or truncated/corrupt image stream.
    - `413 Content Too Large`: File exceeds `MAX_UPLOAD_BYTES` (default `15728640` / 15 MB) or exceeds `MAX_IMAGE_PIXELS` (default `25000000` / 25 MP).
    - `422 Unprocessable Entity`: Missing `file` field, invalid `preset` value, or `preset="lossless_grid"` requested on an image exceeding `MAX_LOSSLESS_GRID_PIXELS`.
    - `500 Internal Server Error`: Unexpected vectorization error (sanitized message; no stack traces).

---

## 6. Runtime & Security Invariants

- **Port & Networking:** Binds to `0.0.0.0:${PORT:-8023}` on external Docker network `web_network`, running as non-root `appuser` (`UID 10001`).
- **Decompression Bomb & Memory Guards:** `PIL.Image.MAX_IMAGE_PIXELS` (`25_000_000`) is enforced before decoding pixel buffers; `MAX_LOSSLESS_GRID_PIXELS` (`65_536`) prevents oversized `<rect>` XML generation.
- **Filename Sanitization:** Strip directory paths and non-alphanumeric characters (except `-` and `_`) from input filenames before building `Content-Disposition`.
- **Visual Fidelity & Size Thresholds (Pytest):** Round-trip rasterization via `cairosvg.svg2png` must achieve:
    - `SSIM >= 0.95` on crisp multi-color vector fixtures under `preset="ultra"`.
    - `SSIM >= 0.90` on smooth gradient fixtures under `preset="ultra"`.
    - `SSIM >= 0.92` and SVG size `< 2.5 MB` with explicit `width`, `height`, and `viewBox` on a 2400×1800 noisy/gradient fixture under `preset="ultra"`.
