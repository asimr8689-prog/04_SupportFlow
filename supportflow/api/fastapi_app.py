"""FastAPI adapter over the same route table and dispatcher. Adds interactive /docs."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from .. import __version__
from ..bootstrap import build_service
from ..config import Settings
from ..logging_setup import configure
from .auth import Authenticator
from .dispatch import error_body
from .openapi import build as build_openapi
from .starlette_app import grouped_routes, make_endpoint


def create_app(settings: Settings | None = None, service=None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure(settings.log_level)
    service = service or build_service(settings)
    auth = Authenticator(service, settings.secret_key, settings.token_minutes)
    app = FastAPI(title="SupportFlow API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for path, items in grouped_routes():
        endpoint = make_endpoint(items, auth)
        app.add_api_route(
            path,
            endpoint,
            methods=[r.method for r in items],
            include_in_schema=False,
            response_model=None,
            response_class=Response,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return JSONResponse(
            error_body(
                "not_found" if error.status_code == 404 else "http_error", str(error.detail)
            ),
            error.status_code,
            headers=error.headers,
        )

    spec = build_openapi()
    app.openapi = lambda: spec
    app.state.service = service
    return app
