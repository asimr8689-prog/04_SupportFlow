"""Framework-neutral request handling shared by both adapters."""

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import ValidationError as PydanticError

from ..core.errors import SupportFlowError, ValidationError
from ..core.service import require_role
from .auth import Authenticator
from .routes import Route

log = logging.getLogger("supportflow.api")
MAX_BODY = 256 * 1024


@dataclass
class Context:
    service: Any
    auth: Authenticator
    actor: Any = None
    agent: dict | None = None
    id: int | None = None
    body: Any = None
    query: Any = None


def to_json(value) -> bytes:
    def default(item):
        if isinstance(item, datetime):
            return item.isoformat()
        raise TypeError(type(item).__name__)

    return json.dumps(value, default=default, allow_nan=False).encode()


def error_body(code: str, message: str, details=None) -> dict:
    return {"error": {"code": code, "message": message, "details": details}}


def parse(model, data):
    try:
        return model.model_validate(data)
    except PydanticError as error:  # input values are omitted so they are never echoed
        raise ValidationError(
            "Request validation failed.",
            [
                {"field": ".".join(map(str, e["loc"])), "message": e["msg"]}
                for e in error.errors(include_input=False, include_url=False)
            ],
        ) from error


def handle(
    route: Route,
    auth: Authenticator,
    path_params: dict,
    query: dict,
    authorization: str | None,
    raw: bytes,
) -> tuple[int, dict | list]:
    started = time.perf_counter()
    try:
        context = Context(auth.service, auth)
        if route.role:
            context.actor, context.agent = auth.actor(authorization)
            require_role(context.actor, route.role)
        if "id" in path_params:
            value = str(path_params["id"])
            if not re.fullmatch(r"[0-9]{1,9}", value):
                raise ValidationError("id must be a positive integer.")
            context.id = int(value)
        if route.query:
            context.query = parse(route.query, query)
        if route.body:
            if len(raw) > MAX_BODY:
                too_large = ValidationError("Request body is too large.")
                too_large.status, too_large.code = 413, "payload_too_large"
                raise too_large
            try:
                data = json.loads(raw or b"{}")
            except (ValueError, RecursionError) as error:
                bad = ValidationError("Request body is not valid JSON.")
                bad.status, bad.code = 400, "bad_json"
                raise bad from error
            context.body = parse(route.body, data)
        status, result = route.status, route.handler(context)
    except SupportFlowError as error:
        status, result = error.status, error_body(error.code, error.message, error.details)
    except Exception:
        log.exception("unhandled error")
        status, result = 500, error_body("internal_error", "An unexpected error occurred.")
    log.info(
        "request",
        extra={
            "method": route.method,
            "route": route.path,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )
    return status, result
