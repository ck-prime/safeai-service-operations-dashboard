# Engineering report

## Dual execution verification

Final packaging was exercised on Ubuntu 22.04 under WSL 2 with Docker Desktop on linux/amd64, Docker 29.10.1, and Compose 5.8.1. Native Python was 3.12.16 and Node.js was 22.23.5. The reports below this section describe earlier development runs.

| Check | Result |
|---|---|
| Native startup, tests, and shutdown | PASS. The launcher selected Python 3.12, both servers became ready, and both exited after SIGTERM. Pytest passed 76 tests. Ruff, TypeScript, ESLint, and the Vite production build passed. |
| Compose build and lifecycle | PASS. Configuration validated, the image built and became healthy on port 8000, and a restart restored readiness. Uvicorn logged application shutdown before Compose removed the validation container and network. |
| Clean-source startup | PASS. A source-only temporary copy built with `--no-cache` and ran with `docker compose up --build` on host port 18000. |
| HTTP and data | PASS. Swagger, ReDoc, OpenAPI, static assets, and all seven data routes responded successfully. Eighteen default, filtered, paginated, and invalid API cases returned identical native and Docker JSON. The source checksum also matched the runtime file. |
| Chromium | PASS. All 10 existing tests passed in each mode. Docker rendering and hash-route reloads at 1,440 and 390 pixels produced no browser errors or failed requests with external requests blocked. Native and Docker production assets were byte-identical. |
| Runtime isolation | PASS. UID 10001, zero effective capabilities, no-new-privileges, read-only root, and dataset mode 0444 were verified. A standalone run with Docker networking disabled served the dashboard and overview over loopback. |
| Dependency checks | PASS. npm audit reported zero vulnerabilities. PyPI release metadata reported no active advisories for 25 installed native distributions and 16 installed image distributions after aligning the image installer with the existing pip 26.3 pin. |
| Other hosts | NOT VERIFIED. The updated Windows batch launcher, macOS, and non-amd64 images require checks on those hosts. |

Docker reported a 229,900,547-byte image and a 40.49 MiB memory snapshot via `docker stats --no-stream`. The final `docker compose up --build -d --wait` took 36.9 seconds with base images and the frontend build already cached. After restart, the separate readiness wait took 5.7 seconds. The first workspace build transferred about 304 kB of build context.

Resolved base image digests for this run:

- `node:22-bookworm-slim` — `sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb`
- `python:3.12-slim-bookworm` — `sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`

## Implementation

A React dashboard uses a versioned FastAPI REST API. FastAPI validates the original JSON at startup and indexes the analytical records by date in memory. Pydantic defines query and response contracts. TanStack Query caches filtered reads and Zod validates the received data. The dashboard provides synchronized filters, KPI cards, daily charts, sortable and paginated service performance, service drill-downs, alert investigations, and inspectable data-quality findings.

| Layer | Versions used |
|---|---|
| Runtime | Python 3.12.10, Node.js 22.16.0, npm 10.9.2 |
| API | FastAPI 0.165.2, Pydantic 2.14.4, Uvicorn 0.56.0 |
| Dashboard | React 19.1.0, TypeScript 5.8.3, Vite 6.4.6, Tailwind 4.3.5 |
| Dashboard libraries | Recharts 3.11.3, TanStack Query 5.80.10, Zod 4.6.7, Lucide React 0.522.0 |
| Checks | Pytest 9.2.0, HTTPX 0.28.1, Ruff 0.17.6, ESLint 9.39.5, Playwright 1.65.2 |

The API exposes GET `/api/v1/health`, `/api/v1/overview`, `/api/v1/services`, `/api/v1/usage`, `/api/v1/timeseries`, `/api/v1/alerts`, and `/api/v1/data-quality`. Swagger UI, ReDoc, and machine-readable OpenAPI are available at `/docs`, `/redoc`, and `/openapi.json`. [API reference](API.md)

## Verified data and decisions

- The original and project-copy SHA-256 hashes match. The source contains 241 rows, eight services, four regions, and 30 reporting days. The pipeline retains 238 analytical rows.
- The seven findings include one redundant duplicate row, one conflict involving two quarantined rows, one case normalization, two missing p95 values, one negative cost, and one missing service-day.
- The full reporting period contains **44,133,921 requests**, **167,073 errors**, a **0.378559% weighted error rate**, and **$16,616.27 valid cost**. Two services require attention under the default thresholds. The latest available p95 was 1,389 ms for search and 1,022 ms for reports.
- Validation leaves unaffected metrics eligible, pairs errors and requests for the weighted rate, and accumulates money with Decimal. Calendar gaps stay visible. The source provides daily p95 observations per service-region. Service health uses configurable threshold rules, and trends compare three recent days with the seven preceding days. Comparisons require metric coverage in both equal-length windows.
- The API uses bounded query parameters, explicit CORS, security headers, and consistent error envelopes. Loopback binding and Vite file scope keep the local service and source file confined to their intended entry points.
- Date indexes, compact JSON, gzip, short HTTP caching, request cancellation, server pagination and client-side query caching reduce compute and transfer.

[Dataset audit](DATA_QUALITY.md) · [Engineering decisions](ENGINEERING_DECISIONS.md)

## Initial implementation verification

| Check | Result |
|---|---|
| Source audit | 241 rows, eight services, four regions, seven findings. SHA-256 matches the original. |
| Pytest | 57 passed. Starlette emitted a deprecation warning for its HTTPX test client. |
| Ruff and pip | Lint and formatting checks passed. `pip check` reported no broken requirements. |
| API smoke | All seven endpoints and three OpenAPI documentation routes returned HTTP 200. A paginated service query returned HTTP 200 and an unknown service returned HTTP 400. |
| TypeScript, ESLint, Vite | Type checking and lint passed. The production build emitted a 4.44 kB gzip CSS bundle and 229.32 kB of gzip JavaScript across two bundles. Rollup removed two malformed annotation comments in Zod. |
| npm audit | Zero reported vulnerabilities in the final lockfile. |
| Playwright | Four tests passed against the development server and the same four passed against the production bundle. They cover filters, chart updates and gaps, service sorting and pagination, service drill-down, loading and API failure recovery, mobile width, and quality source evidence. |
| Layout | Chromium rendered the production bundle at 1,440 px and 390 px with zero page errors and no page-level horizontal overflow. |
| Windows launcher | Created the virtual environment, installed dependencies, and started both processes. Uvicorn completed shutdown when the paired Vite process stopped. |

## Code review verification

- The backend suite passed all 72 tests. Ruff lint and formatting checks passed. The regression cases cover exact cost totals, large count serialization, repeated JSON keys, regional gaps, evidence bounds, CORS, null-last sorting, calendar limits and the installer bootstrap.
- TypeScript, ESLint and the production build passed. All eight Chromium tests passed against development and again against the production bundle. The additional tests exercise sort and pagination through scope changes, refresh failures, inactive cache eviction, exact display and coverage. The service dialog also verifies keyboard focus restoration.
- All seven API endpoints returned HTTP 200. The audit reconfirmed 241 source rows, 238 analytical rows, the original SHA-256 digest and the published full-period totals.
- The Windows launcher replaced pip 25.0.1 with pip 26.3 and the dashboard became ready on its default port. `pip check` passed. PyPI reported no advisories for the 26 installed Python distributions after the update, and npm audit reported zero vulnerabilities.

## Initial implementation environment

Run `.\start.bat` in Windows PowerShell or `sh start.sh` on macOS/Linux. The dashboard uses http://127.0.0.1:5173 and API documentation uses http://127.0.0.1:8000/docs.

The supplied source has a 30-day history and threshold rules are heuristics. Swagger UI and ReDoc use their default CDN assets. Windows startup was exercised with workspace-local runtimes because Python and Node were absent from PATH. The POSIX launcher syntax was checked with Git Bash on Windows. macOS and Linux execution remain unverified.

The workspace started without Git metadata. The source tree is ready to add to a repository or archive for submission. Dependency installs, virtual environments, verification tools, test outputs, and production builds are ignored.

## Project source tree

```text
.
├── .env.example
├── .gitignore
├── README.md
├── package.json
├── pyproject.toml
├── start.bat
├── start.sh
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── analytics.py
│   │   ├── api.py
│   │   ├── contracts.py
│   │   ├── dataset.py
│   │   ├── main.py
│   │   ├── operations.py
│   │   └── settings.py
│   └── tests/
│       ├── conftest.py
│       ├── test_analytics.py
│       ├── test_api.py
│       ├── test_dataset.py
│       └── test_start.py
├── data/
│   └── service-usage.json
├── docs/
│   ├── API.md
│   ├── ARCHITECTURE.md
│   ├── DATA_QUALITY.md
│   ├── ENGINEERING_DECISIONS.md
│   └── VERIFICATION.md
├── frontend/
│   ├── eslint.config.js
│   ├── index.html
│   ├── package-lock.json
│   ├── package.json
│   ├── playwright.config.ts
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── App.tsx
│   │   ├── DateRange.tsx
│   │   ├── api.ts
│   │   ├── charts.tsx
│   │   ├── components.tsx
│   │   ├── format.ts
│   │   ├── insights.tsx
│   │   ├── main.tsx
│   │   ├── services.tsx
│   │   └── styles.css
│   └── tests/
│       └── dashboard.spec.ts
└── scripts/
    ├── start.py
    └── verify_dataset.py
```
