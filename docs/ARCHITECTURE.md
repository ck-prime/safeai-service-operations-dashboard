# Architecture

FastAPI opens the configured JSON once in its lifespan hook and builds a dataset snapshot. The loader keeps immutable raw row text, normalized records, and analytical records indexed by date. Findings retain source row numbers. A restart loads the next snapshot.

| Backend module | Responsibility |
|---|---|
| `settings.py` | Environment configuration and threshold validation |
| `dataset.py` | Source parsing, Pydantic field validation, canonical identities and duplicate policy |
| `analytics.py` | Scope validation, selection, aggregation, calendar series, comparisons and quality counts |
| `operations.py` | Service-region health and deterministic alerts |
| `contracts.py` | Query inputs, response models and error schemas |
| `api.py` | REST handlers and response assembly |
| `main.py` | Lifespan, middleware, exception envelopes and OpenAPI setup |

React shares one reporting scope across panels. The API client attaches an abort signal and validates response shapes with Zod. TanStack Query caches each endpoint and complete set of query parameters. The service detail dialog narrows the same scope to one service-region pair. Recharts and accessible daily tables consume the same values.

Vite proxies API and documentation routes to Uvicorn during local development and preview. For static hosting, serve the built frontend and proxy those routes on the same origin, or set the frontend API origin during build and configure explicit CORS on the backend.
