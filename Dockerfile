FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production \
    FRONTEND_DIST=frontend/dist \
    CORS_ORIGINS="" \
    UVICORN_HOST=0.0.0.0 \
    UVICORN_PORT=8000

COPY backend/pip-version.txt backend/requirements-runtime.txt ./backend/
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: --no-deps \
        "pip==$(cat backend/pip-version.txt)" \
    && python -m pip install --no-cache-dir --disable-pip-version-check -r backend/requirements-runtime.txt
COPY backend/app/ ./backend/app/
COPY data/service-usage.json ./data/
RUN chmod -R go-w backend/app && chmod 0444 data/service-usage.json
COPY --from=frontend-build /build/frontend/dist/ ./frontend/dist/

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from os import environ; from urllib.request import urlopen; urlopen('http://127.0.0.1:' + environ['UVICORN_PORT'] + '/api/v1/health', timeout=2).close()"]
CMD ["uvicorn", "backend.app.main:app"]
