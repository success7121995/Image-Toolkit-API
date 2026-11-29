---
description: Implement or update features following the architecture summary and Docker verification loop
---

1. Read `AGENT.md` and `docs/image-toolkit-api-summary.md`.
2. Implement the requested changes strictly within the defined directory boundaries (`app/routers/`, `app/schemas/`, `app/validator/`, `app/services/`, `app/services/imaging/`).
3. Run `docker compose run --rm api ruff check --fix app`.
4. Run `docker compose run --rm api mypy app`.
5. Run `docker compose run --rm api pytest`.
