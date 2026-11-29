# Agent Instructions

## Architecture

Source of truth for architectural decisions:
`docs/image-toolkit-api-summary.md`

### Directory boundaries

- `app/routers/` — FastAPI APIs. Define endpoints as `APIRouter` modules and register them in `app/main.py`. Handlers stay thin.
- `app/schemas/` — Types. Pydantic request/response models, quality preset definitions, and shared type aliases (no business logic).
- `app/services/` — Business logic and orchestration. Use-case functions that wire validators, image preprocessing, and local vectorization.
    - `app/services/imaging/` — Local image preprocessing and vectorization helpers (EXIF orientation normalization, sRGB/RGBA color conversion, `vtracer` execution). No upload validation here.
- `app/validator/` — Upload acceptance. Magic-byte verification (`JPEG`/`PNG`), file size/pixel-dimension/decompression-bomb checks, corrupt stream decoding checks, and related validation errors.

Do not place route handlers, schemas, business logic, validators, or imaging helpers outside these boundaries.

### Model & AI policy

- **No paid, charged, or cloud AI APIs** (no external LLM/vision/vectorization API calls, no `httpx` cloud fallbacks).
- Local, free, open-source deterministic vectorization engines (`vtracer`) and image processing libraries (`Pillow`) are permitted for offline raster-to-SVG conversion.

### Canonical frontend contract

- `image/svg+xml` binary SVG output (paired with standardized `X-Conversion-Time-Ms`, `X-Source-Width`, and `X-Source-Height` headers) and `SvgConversionResponse` (for metadata/diagnostic responses) form the canonical frontend output contract.
- Keep responses decoupled from internal validator, Pillow, and `vtracer` implementation details.
- Preserve full color accuracy, fine detail, and transparency invariants across all conversions:
    - Normalize EXIF orientation (`ImageOps.exif_transpose`) and convert color spaces to sRGB (`RGB` for opaque images, `RGBA` when alpha transparency is present).
    - Default to `ultra` fidelity (`colormode="color"`, `hierarchical="stacked"`, `mode="spline"`, `filter_speckle=0`, `color_precision=8`, `layer_difference=2`, `corner_threshold=45`, `length_threshold=3.5`, `max_iterations=15`, `splice_threshold=45`, `path_precision=8`) to prevent color shifting, detail loss, and anti-aliased edge gaps.

### v1 non-goals

Do **not** introduce any of the following in v1:

- Redis
- Celery
- Background queues
- Microservices
- A separate TypeScript gateway
- Heavy ML, diffusion, or neural vectorization models (e.g., PyTorch, DiffVG)
- Persistent server-side file storage or database persistence for uploaded images or generated SVGs

## Python standards (`app/**/*.py`)

### Route and service layering

- All API routes must live in `app/routers/`.
- Keep handlers thin: adapt the request, offload CPU-bound work via `run_in_threadpool`, and delegate to `app/services/`.
- Do not embed business, validation, or orchestration logic in router modules.
- `app/services/` owns business logic and orchestration.
- Types belong in `app/schemas/`; upload checks in `app/validator/`; local preprocessing and `vtracer` helpers in `app/services/imaging/`.

### Docstrings and inline comments

- Every function and method (`def` and `async def`) must have a triple-quoted `"""` docstring immediately below its signature.
- All internal logic, validation steps, and control-flow notes inside functions must use `#` comments.
- Never use block `"""` strings inside function bodies for commentary.

### Typing

- Use strict Python type hints on all parameters, return values, and Pydantic models.

### Verification loop (Docker)

After editing any `.py` file, run this loop in order:

1. `docker compose run --rm api ruff check --fix app`
2. `docker compose run --rm api mypy app`
3. `docker compose run --rm api pytest`
