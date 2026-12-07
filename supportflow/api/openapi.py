"""OpenAPI 3.1 document generated from the route table and pydantic request models."""

from .. import __version__
from .routes import ROUTES

REF = "#/components/schemas/{model}"
ERROR = {
    "type": "object",
    "properties": {
        "error": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "details": {},
            },
        }
    },
}


def build() -> dict:
    schemas: dict = {"Error": ERROR}
    paths: dict = {}

    def register(model) -> dict:
        schema = model.model_json_schema(ref_template=REF)
        schemas.update(schema.pop("$defs", {}))
        schemas[model.__name__] = schema
        return schema

    for route in ROUTES:
        parameters = []
        if "{id}" in route.path:
            parameters.append(
                {"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}
            )
        if route.query:
            schema = route.query.model_json_schema(ref_template=REF)
            schemas.update(schema.pop("$defs", {}))
            parameters += [
                {
                    "name": name,
                    "in": "query",
                    "required": name in schema.get("required", []),
                    "schema": spec,
                }
                for name, spec in schema["properties"].items()
            ]
        operation = {
            "summary": route.summary,
            "tags": [route.tag],
            "operationId": f"{route.method.lower()}{route.path}".replace("/", "_")
            .replace("{", "")
            .replace("}", "")
            .replace("-", "_"),
            "responses": {
                str(route.status): {
                    "description": "Success",
                    "content": {"application/json": {"schema": {}}},
                },
                "default": {
                    "description": "Error",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
            },
        }
        if parameters:
            operation["parameters"] = parameters
        if route.body:
            register(route.body)
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {"schema": {"$ref": REF.format(model=route.body.__name__)}}
                },
            }
        if route.role:
            operation["security"] = [{"bearer": []}]
            operation["description"] = f"Minimum role: {route.role}."
        paths.setdefault(route.path, {})[route.method.lower()] = operation
    return {
        "openapi": "3.1.0",
        "info": {"title": "SupportFlow API", "version": __version__},
        "paths": paths,
        "components": {
            "schemas": schemas,
            "securitySchemes": {
                "bearer": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
            },
        },
    }
