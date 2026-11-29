# Image Toolkit API

A stateless, offline FastAPI image toolkit. The current operations convert raster images (`.jpg`, `.jpeg`, `.png`) into high-fidelity, full-color `.svg` vector graphics, with the application designed to add further image operations behind `/api/v1` routes.

## Overview

- **Offline & Deterministic:** Powered locally by [Pillow](https://python-pillow.org/) and [VTracer](https://github.com/visioncortex/vtracer) — no external cloud or AI API calls.
- **High-Fidelity Pipeline:**
    - Validates file size, magic bytes (`JPEG`/`PNG`), pixel count, and stream integrity.
    - Normalizes EXIF orientation and converts color profiles to sRGB (`RGB` for opaque images, `RGBA` when alpha transparency is present).
    - Traces images in memory using stacked layering to prevent color shifting and hairline gaps between adjacent paths.
- **Zero Disk Persistence:** All processing happens strictly in memory (`bytes` / `BytesIO`).

### Quality Presets

| Preset        | Mode      | Description                                                                               |
| :------------ | :-------- | :---------------------------------------------------------------------------------------- |
| `ultra`       | `spline`  | **Default.** Maximum color precision (`8`) and fine stacked gradient layering.              |
| `balanced`    | `spline`  | Smooth output with mild speckle filtering (`8`) and coarser layering (`12`).                |
| `pixel_exact` | `polygon` | Sharp polygon edges with fine detail and low speckle filtering (`2`).                       |

---

## Setup

### Prerequisites

- Docker and Docker Compose
- An external Docker network named `web_network` (create once if it does not exist):

```bash
docker network create web_network
```

### Environment Configuration

Copy `.env.example` to `.env` and adjust values if needed:

```bash
cp .env.example .env
```

Supported environment variables:

| Variable           | Default    | Description                                  |
| :----------------- | :--------- | :------------------------------------------- |
| `PORT`             | `8023`     | Port the Uvicorn server binds to (`0.0.0.0`) |
| `MAX_UPLOAD_BYTES` | `15728640` | Maximum upload payload size (15 MB)          |
| `MAX_IMAGE_PIXELS` | `25000000` | Maximum decoded pixel count (25 MP)          |

### Run with Docker Compose

```bash
docker compose up --build -d
```

The API will be available at `http://localhost:8023` (or your configured `PORT`).

### Development & Verification

Run linting, strict type checking, and the test suite inside the container:

```bash
docker compose run --rm api ruff check --fix app
docker compose run --rm api mypy app
docker compose run --rm api pytest
```

---

## How to Call the API

### `GET /health`

Health check endpoint for Docker and load balancers.

```bash
curl -s http://localhost:8023/health
```

**Response (`200 OK`):**

```json
{
    "status": "ok",
    "engine": "vtracer"
}
```

### `POST /api/v1/convert`

Converts an uploaded JPEG or PNG image into an SVG document.

- **Content-Type:** `multipart/form-data`
- **Form fields:**
    - `file` _(required)_: Binary image file (`.jpg`, `.jpeg`, `.png`)
    - `preset` _(optional, default `"ultra"`)_: `"ultra"`, `"balanced"`, or `"pixel_exact"`

#### Example with `curl`

Using the default `ultra` preset:

```bash
curl -X POST http://localhost:8023/api/v1/convert \
  -F "file=@input.png" \
  -o output.svg
```

Specifying a preset and inspecting response headers:

```bash
curl -i -X POST http://localhost:8023/api/v1/convert \
  -F "file=@photo.jpg" \
  -F "preset=balanced" \
  -o output.svg
```

#### Example with Python (`httpx`)

```python
import httpx

with open("input.png", "rb") as f:
    response = httpx.post(
        "http://localhost:8023/api/v1/convert",
        files={"file": ("input.png", f, "image/png")},
        data={"preset": "ultra"},
        timeout=60.0,
    )

response.raise_for_status()
with open("output.svg", "wb") as out:
    out.write(response.content)
```

#### Success Response (`200 OK`)

- **Body:** Raw UTF-8 SVG XML (`<svg ...>...</svg>`)
- **Headers:**
    - `Content-Type: image/svg+xml; charset=utf-8`
    - `Content-Disposition: attachment; filename="<sanitized_stem>.svg"`
    - `X-Conversion-Time-Ms: <int>`
    - `X-Source-Width: <int>`
    - `X-Source-Height: <int>`

#### Error Responses

| Status | Meaning                                                                 |
| :----- | :---------------------------------------------------------------------- |
| `400`  | Empty file, unsupported file signature (not JPEG/PNG), or corrupt image |
| `413`  | File exceeds `MAX_UPLOAD_BYTES` or image exceeds `MAX_IMAGE_PIXELS`     |
| `422`  | Missing `file` field or invalid `preset` value                          |
| `500`  | Unexpected internal or vectorization error (sanitized JSON response)    |
