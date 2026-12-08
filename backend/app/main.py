import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.routing import Route

from .analytics import InvalidFilter
from .api import router
from .dataset import load_dataset
from .settings import Settings

logger = logging.getLogger(__name__)
HASHED_ASSET = re.compile(r"/assets/[^/]+-[A-Za-z0-9_-]{8}\.[^/]+")


def error(status: int, code: str, message: str, headers=None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers=headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.dataset = load_dataset(config.dataset)
        app.state.settings = config
        yield

    app = FastAPI(title="Service Operations API", version="1.0.0", lifespan=lifespan, debug=False)
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def response_policy(request: Request, call_next):
        if len(request.scope["query_string"]) > 2048:
            result = error(414, "query_too_long", "The query string exceeds 2048 bytes.")
        elif request.url.path.startswith("/api/v1/") and len(request.query_params) != len(
            request.query_params.multi_items()
        ):
            result = error(422, "invalid_query", "Query parameters must appear at most once.")
        else:
            try:
                result = await call_next(request)
            except Exception:
                logger.exception("Unhandled request failure")
                result = error(500, "internal_error", "The request could not be completed.")
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["X-Frame-Options"] = "DENY"
        result.headers["Referrer-Policy"] = "no-referrer"
        if result.status_code == 200 and request.url.path.startswith("/api/v1/"):
            cache_control = "no-store" if request.url.path == "/api/v1/health" else "private, max-age=60"
        elif (
            config.frontend_dist is not None
            and result.status_code in {200, 206, 304}
            and HASHED_ASSET.fullmatch(request.url.path)
        ):
            cache_control = "public, max-age=31536000, immutable"
        else:
            cache_control = "no-store"
        result.headers["Cache-Control"] = cache_control
        return result

    @app.exception_handler(InvalidFilter)
    async def filter_error(_request: Request, exc: InvalidFilter):
        return error(400, "invalid_filter", str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        fields = ", ".join(sorted({str(item["loc"][-1]) for item in exc.errors()}))
        return error(422, "invalid_query", f"Invalid query parameter: {fields}.")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return error(exc.status_code, "http_error", str(exc.detail), exc.headers)

    app.add_middleware(CORSMiddleware, allow_origins=list(config.origins), allow_methods=["GET"])
    app.include_router(router)
    if config.frontend_dist is not None:
        index = config.frontend_dist / "index.html"
        assets = config.frontend_dist / "assets"
        if not index.is_file() or any(
            not any(path.is_file() for path in assets.glob(pattern)) for pattern in ("*.js", "*.css")
        ):
            raise RuntimeError(
                "Production frontend build is missing index.html, JavaScript, or CSS. Run the Vite build."
            )

        async def dashboard(_request: Request) -> FileResponse:
            return FileResponse(index, media_type="text/html")

        app.router.routes.append(Route("/", dashboard, methods=["GET"]))
        app.mount("/assets", StaticFiles(directory=assets), name="frontend-assets")
    return app


app = create_app()
