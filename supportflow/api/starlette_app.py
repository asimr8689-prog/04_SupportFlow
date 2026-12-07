"""Starlette adapter. Runs wherever FastAPI is not installed."""

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route as StarletteRoute

from ..bootstrap import build_service
from ..config import Settings
from ..logging_setup import configure
from .auth import Authenticator
from .dispatch import MAX_BODY, error_body, handle, to_json
from .openapi import build as build_openapi
from .routes import ROUTES

SECURITY_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


async def read_body(request: Request) -> bytes:
    """Read at most one byte past the limit so oversized uploads are not buffered."""
    chunks, size = [], 0
    async for chunk in request.stream():
        chunks.append(chunk)
        size += len(chunk)
        if size > MAX_BODY:
            break
    return b"".join(chunks)


def make_endpoint(routes, auth):
    by_method = {r.method: r for r in routes}

    async def endpoint(request: Request) -> Response:
        method = "GET" if request.method == "HEAD" else request.method
        route = by_method[method]
        raw = await read_body(request) if route.body else b""
        status, result = await run_in_threadpool(
            handle,
            route,
            auth,
            dict(request.path_params),
            dict(request.query_params),
            request.headers.get("authorization"),
            raw,
        )
        return Response(
            to_json(result), status, media_type="application/json", headers=SECURITY_HEADERS
        )

    return endpoint


def grouped_routes():
    groups: dict[str, list] = {}
    for route in ROUTES:
        groups.setdefault(route.path, []).append(route)
    # literal paths first so /api/knowledge/search wins over /api/knowledge/{id}
    return sorted(groups.items(), key=lambda item: "{" in item[0])


def create_app(settings: Settings | None = None, service=None):
    settings = settings or Settings.from_env()
    configure(settings.log_level)
    service = service or build_service(settings)
    auth = Authenticator(service, settings.secret_key, settings.token_minutes)
    spec = build_openapi()
    routes = [
        StarletteRoute(path, make_endpoint(items, auth), methods=[r.method for r in items])
        for path, items in grouped_routes()
    ]
    routes.append(StarletteRoute("/openapi.json", lambda request: JSONResponse(spec)))

    async def http_error(request, error):
        return JSONResponse(
            error_body("not_found" if error.status_code == 404 else "http_error", error.detail),
            error.status_code,
            headers=error.headers,
        )

    from starlette.exceptions import HTTPException

    app = Starlette(
        routes=routes,
        exception_handlers={HTTPException: http_error},
        middleware=[
            Middleware(
                CORSMiddleware,
                allow_origins=list(settings.cors_origins),
                allow_methods=["GET", "POST", "PATCH"],
                allow_headers=["Authorization", "Content-Type"],
            )
        ],
    )
    app.state.service = service
    return app
