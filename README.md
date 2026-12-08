# SafeAI Service Operations

A local dashboard for investigating traffic, errors, latency, cost, and data quality in the supplied October 1–30, 2026 reporting dataset.

The dashboard includes linked service, region, and date filters, period comparisons, daily trend charts, sortable service performance, explainable alerts, service drill-downs, and quality findings with source-row evidence.

## Quick start with Docker

Install Docker with the Compose plugin and start the Docker daemon. Python, Node.js, and npm are only needed for the native workflow. The first Docker build downloads base images and dependencies.

Replace `<repository-url>` with the URL provided with the submission. If you received an archive, extract it and open its project folder instead.

```sh
git clone <repository-url> safe-ai-assesment
cd safe-ai-assesment
docker compose up --build
```

Open [the dashboard](http://localhost:8000) or [Swagger UI](http://localhost:8000/docs). Run `docker compose down` from the project directory to stop and remove the application container and its network.

## Quick start without Docker

Install Python 3.11+ with `venv` support and Node.js 22+ with npm. From the project root, run the appropriate command.

| Platform | Command |
|---|---|
| Linux or macOS | `bash start.sh` |
| Linux or macOS with an explicit interpreter | `PYTHON=python3.12 bash start.sh` |
| Windows Command Prompt | `start.bat` |
| Windows PowerShell | `.\start.bat` |

On first run, the launcher creates an isolated virtual environment, installs the pinned Python dependencies, and runs `npm ci`. It checks the installed dependencies and manifest hashes on later runs. Press Ctrl+C to stop both servers. The launchers are the native entrypoints.

## Application URLs

| Resource | Docker | Native |
|---|---|---|
| Dashboard | http://localhost:8000 | http://127.0.0.1:5173 |
| API base | http://localhost:8000/api/v1 | http://127.0.0.1:8000/api/v1 |
| Swagger UI | http://localhost:8000/docs | http://127.0.0.1:8000/docs |
| OpenAPI schema | http://localhost:8000/openapi.json | http://127.0.0.1:8000/openapi.json |
| Readiness | http://localhost:8000/api/v1/health | http://127.0.0.1:8000/api/v1/health |

Select a service, region, and date range, then select **Apply Filter** to update the dashboard. Use the single calendar to select both dates. **Refresh** revalidates visible queries against the in-memory dataset and clears cached results for inactive filters.

## Technology stack and architecture

Docker builds the dashboard with Node.js 22 and runs it with Python 3.12 and Uvicorn. FastAPI serves the compiled dashboard and API on the same origin. Native mode runs FastAPI and the Vite development server separately. Vite proxies relative API and documentation requests to FastAPI.

```mermaid
flowchart LR
  JSON["Original usage JSON"] --> Loader["Startup validation and normalization"]
  Loader --> Index["In-memory date index"]
  Loader --> Findings["Quality findings and original rows"]
  Index --> Analytics["Aggregations and alert rules"]
  Findings --> API["Versioned FastAPI endpoints"]
  Analytics --> API
  API --> Query["TanStack Query and Zod"]
  Query --> UI["React dashboard and Recharts"]
```

Python, FastAPI, Pydantic v2 and Uvicorn handle the data pipeline and API. React, strict TypeScript, Vite, Tailwind CSS, Recharts, Lucide and TanStack Query handle the interface.

| Location | Contents |
|---|---|
| `backend/app/` | Dataset validation and indexing, analytics, health rules, contracts, HTTP |
| `backend/tests/` | Pytest loader, rules, and HTTP contract tests |
| `frontend/src/` | Dashboard, components, API client, chart and table features |
| `frontend/tests/` | Playwright browser tests |
| `data/` | Original JSON |
| `scripts/` | Audit and local process launcher |
| `docs/` | Architecture, API, quality and engineering decisions |

## Dataset and metrics

The JSON root is an array. Each object has a calendar date, service and region strings, integer requests and errors, numeric or null `p95_ms`, and numeric `cost_usd`. The application traces validation issues to source rows and applies field-level exclusions. Trimmed, lowercase identifiers determine identity. Exact duplicates contribute once. Conflicting copies contribute no measurements.

The source contains 241 rows across eight services and four regions. There are 238 analytical rows and seven findings. The findings include an exact duplicate, a two-row conflict, a normalized service name, two missing latency values, one negative cost, and a missing service-day. See the full audit. [Data quality](docs/DATA_QUALITY.md)

Coverage is evaluated against service-region days in the selected scope. The dashboard shows incomplete coverage for rate and cost totals and dates older latency readings.

| Metric | Calculation |
|---|---|
| Total requests and errors | Independent sums of valid counts |
| Error rate | 100 × errors ÷ requests from rows with both counts valid |
| Total valid cost | Sum of valid non-negative USD amounts using Decimal |
| Average daily requests | Valid request total ÷ calendar days in the selected range |
| Latency | Latest, mean, and maximum observed daily p95 per service-region |
| Period comparison | Immediately preceding equal-length window, requiring complete metric coverage in both windows. Error rate change uses percentage points. |
| Trend heuristic | Latest three calendar days vs. preceding seven, with at least two and five valid points respectively and a nonzero baseline |

Default warning and critical thresholds are greater than 1% and 3% period error rate and greater than 500 ms and 1,000 ms latest p95. A recent increase of at least 25% flags error rate, latency, or cost as a warning, or request growth as informational. Missing endpoint coverage produces an insufficient-data status when no warning or critical rule fires. These configurable thresholds are demonstration rules.

## API

All data endpoints use GET under `/api/v1`. The endpoints are `health`, `overview`, `services`, `usage`, `timeseries`, `alerts`, and `data-quality`.

```sh
curl "http://127.0.0.1:8000/api/v1/overview"
curl "http://127.0.0.1:8000/api/v1/timeseries?service=search&metric=cost"
```

These are the full-period `overview.metrics` from the supplied source.

```json
{
  "total_requests": 44133921,
  "total_errors": 167073,
  "error_rate_percent": 0.3785591586118079,
  "error_rate_observation_count": 238,
  "total_cost_usd": "16616.27",
  "cost_observation_count": 237,
  "average_daily_requests": 1471130.7
}
```

[API reference](docs/API.md) · [Architecture](docs/ARCHITECTURE.md) · [Engineering decisions](docs/ENGINEERING_DECISIONS.md) · [Verification report](docs/VERIFICATION.md)

## Testing

After native startup has installed dependencies, activate the virtual environment. Run the browser suite with either the native servers or the Docker service already running.

```sh
python -m scripts.verify_dataset
python -m pytest -q
python -m ruff check backend scripts
python -m ruff format --check backend scripts
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
(cd frontend && npx playwright install chromium)
npm --prefix frontend run test:e2e
TEST_WEB_URL=http://localhost:8000 npm --prefix frontend run test:e2e
```

Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to use an existing Chromium binary. On Windows, set environment variables in the current shell before running the command.

## Configuration

Copy `.env.example` to `.env` to override native defaults. Process environment variables take precedence. Relative dataset and build paths resolve from the project root. The Compose service uses its image settings and starts without an environment file.

| Variable | Default | Purpose |
|---|---|---|
| `APP_HOST` | `127.0.0.1` | Native API and Vite bind address |
| `API_PORT`, `WEB_PORT` | `8000`, `5173` | Native API and Vite ports |
| `APP_ENV` | `development` natively, `production` in Docker | Enables FastAPI frontend serving in production |
| `FRONTEND_DIST` | `frontend/dist` | Compiled Vite assets for production |
| `DATASET_PATH` | `data/service-usage.json` | Source file loaded at startup |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` natively, empty in Docker | Comma-separated explicit browser origins |
| `ERROR_WARNING`, `ERROR_CRITICAL` | `1`, `3` | Error-rate thresholds in percent |
| `LATENCY_WARNING`, `LATENCY_CRITICAL` | `500`, `1000` | Latest p95 thresholds in milliseconds |
| `TREND_WARNING` | `25` | Relative increase threshold in percent |
| `VITE_API_BASE_URL`, `VITE_API_DOCS_URL` | `/api/v1`, `/docs` | Optional Vite settings, read at build or dev-server startup |
| `DASHBOARD_PORT` | `8000` | Compose host port, bound to loopback |
| `UVICORN_HOST`, `UVICORN_PORT` | `0.0.0.0`, `8000` in Docker | Image listener, keep port 8000 when using the supplied Compose mapping |

### Troubleshooting

- If Docker reports a daemon error, start Docker Desktop or Docker Engine and check `docker info`. If `docker compose version` fails, install or enable the Compose plugin.
- If port 8000 is occupied, run `DASHBOARD_PORT=8080 docker compose up --build` on POSIX. In PowerShell, set `$env:DASHBOARD_PORT = '8080'` first. Open port 8080 in the browser.
- For native runtime errors, check `python3 --version`, `node --version`, and `npm --version`. Use `PYTHON` to select a supported interpreter. If Python reports missing `venv` support, install the matching Python venv package.
- For dependency download failures, check registry access and any proxy configuration, then retry. For container startup failures, run `docker compose ps -a` and `docker compose logs dashboard`.

## Engineering decisions and limitations

FastAPI loads and indexes the dataset once per process. The API uses server-side pagination, gzip and short private caches. Compiled assets with Vite fingerprints use immutable caching. The HTML entrypoint uses `no-store`. Dashboard navigation uses URL fragments. The default Compose service runs as a non-root user with a read-only root filesystem and dropped Linux capabilities.

The 30-day source limits historical comparisons. Daily p95 values support descriptive trends. A pooled percentile would require raw latency samples or mergeable distributions. Dashboard assets are served locally after the build. Swagger UI and ReDoc use their default CDN assets.

## AI-assisted development

The developer directed the dual execution modes, single-container architecture, runtime versions, and preservation of the API, dataset, analytics and UI. Codex inspected the existing implementation, added Docker packaging and FastAPI static serving, improved the launcher, and ran regression and deployment checks. The static-serving review covered missing builds, API routing, caching, HTTP methods and filesystem containment. The developer should confirm the disclosure covers their earlier work and review the final changes before submitting.

## Future improvements

Track dataset versions so a reviewer can tie a dashboard snapshot to its source. Add historical reporting periods to evaluate the current comparison and alert thresholds over longer intervals.
