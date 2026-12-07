"""Real HTTP tests against uvicorn on localhost, using the Starlette adapter."""

import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

pytest.importorskip("starlette")
pytest.importorskip("uvicorn")
pytest.importorskip("jwt")
pytest.importorskip("pydantic")

import uvicorn  # noqa: E402

from supportflow.api.routes import ROUTES  # noqa: E402
from supportflow.api.starlette_app import create_app  # noqa: E402
from supportflow.cli import seed  # noqa: E402
from supportflow.config import Settings  # noqa: E402
from supportflow.core.service import SupportService  # noqa: E402
from supportflow.persistence.sqlite_repo import SQLiteRepository  # noqa: E402

PASSWORD = "offline-demo-password"


class Client:
    def __init__(self, base):
        self.base, self.tokens = base, {}

    def call(self, method, path, body=None, who=None, raw=None, headers=None):
        headers = dict(headers or {})
        if who:
            headers["Authorization"] = f"Bearer {self.tokens[who]}"
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data, headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=10) as response:
                content = response.read()
                is_json = "json" in response.headers.get("content-type", "")
                parsed = json.loads(content) if is_json else content
                return response.status, parsed, response.headers
        except urllib.error.HTTPError as error:
            content = error.read()
            try:
                return error.code, json.loads(content), error.headers
            except ValueError:
                return error.code, content, error.headers


@pytest.fixture(scope="module")
def client():
    service = SupportService(SQLiteRepository())
    seed(service, PASSWORD)
    app = create_app(
        Settings(secret_key="k" * 40, cors_origins=("http://localhost:5173",)), service
    )
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    assert server.started
    api = Client(f"http://127.0.0.1:{port}")
    for who, email in (("agent", "alex"), ("boss", "sam"), ("admin", "admin")):
        status, data, _ = api.call(
            "POST",
            "/api/auth/login",
            {"email": f"{email}@supportflow.example", "password": PASSWORD},
        )
        assert status == 200
        api.tokens[who] = data["access_token"]
    yield api
    server.should_exit = True
    thread.join(5)


NEW = {
    "customer_name": "Zed",
    "customer_email": "zed@example.com",
    "subject": "Refund for order ORD-77777",
    "description": "I want a refund please",
}


def test_authentication_and_roles(client):
    assert client.call("GET", "/health")[0] == 200
    assert client.call("GET", "/api/tickets")[0] == 401
    assert client.call("GET", "/api/tickets", headers={"Authorization": "Bearer junk"})[0] == 401
    status, me, headers = client.call("GET", "/api/auth/me", who="agent")
    assert status == 200 and "password_hash" not in me
    assert headers["Cache-Control"] == "no-store"
    assert client.call("GET", "/api/agents", who="agent")[1][0].get("password_hash") is None
    assert (
        client.call(
            "POST",
            "/api/rules",
            {"name": "x", "conditions": {"needs_human": True}, "actions": {"escalate": True}},
            "agent",
        )[0]
        == 403
    )


def test_login_failures_are_rate_limited(client):
    body = {"email": "nobody@example.com", "password": "wrong"}
    codes = [client.call("POST", "/api/auth/login", body)[0] for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_validation_errors_do_not_echo_input(client):
    status, data, _ = client.call(
        "POST", "/api/tickets", {**NEW, "channel": "SENSITIVEVALUE"}, "agent"
    )
    assert status == 422 and "SENSITIVEVALUE" not in json.dumps(data)
    assert data["error"]["details"][0]["field"] == "channel"
    assert client.call("POST", "/api/tickets", who="agent", raw=b"{bad")[0] == 400
    assert client.call("POST", "/api/tickets", who="agent", raw=b"x" * 300_000)[0] == 413
    assert client.call("GET", "/api/tickets?limit=0", who="agent")[0] == 422
    assert client.call("GET", "/api/tickets/abc", who="agent")[0] == 422
    assert client.call("GET", "/api/tickets/9999", who="agent")[0] == 404
    assert client.call("GET", "/api/nothing", who="agent")[0] == 404
    assert client.call("DELETE", "/api/tickets", who="agent")[0] == 405


def test_end_to_end_ticket_to_approved_actions(client):
    status, ticket, _ = client.call("POST", "/api/tickets", NEW, "agent")
    assert status == 201 and ticket["category"] == "billing"
    base = f"/api/tickets/{ticket['id']}"
    assert client.call("GET", base + "/knowledge", who="agent")[1]
    assert client.call("POST", base + "/analyse", who="agent")[0] == 200
    status, draft, _ = client.call("POST", base + "/suggestions", who="agent")
    assert status == 201 and draft["auto_send"] is False
    edit = f"/api/suggestions/{draft['id']}"
    assert client.call("PATCH", edit, {"body": "We are reviewing it."}, "agent")[0] == 200
    reply = client.call("POST", edit + "/submit", who="agent")[1]
    path = f"/api/approvals/{reply['id']}"
    assert client.call("POST", path + "/execute", {}, "agent")[0] == 409
    assert client.call("POST", path + "/approve", {}, "agent")[0] == 200
    assert client.call("POST", path + "/execute", {}, "agent")[1]["status"] == "executed"
    pending = client.call(
        "GET", f"/api/approvals?status=pending&ticket_id={ticket['id']}", who="agent"
    )[1]
    refund = f"/api/approvals/{pending[0]['id']}"
    change = {"payload": {"amount": 10, "currency": "USD"}}
    assert client.call("PATCH", refund, change, "agent")[0] == 200
    assert client.call("POST", refund + "/approve", {}, "agent")[0] == 403
    assert client.call("POST", refund + "/approve", {}, "boss")[0] == 200
    assert client.call("POST", refund + "/execute", {"completion_note": "done"}, "boss")[0] == 200
    audit = client.call("GET", f"/api/audit?ticket_id={ticket['id']}", who="agent")[1]
    assert {"ticket.created", "approval.executed"} <= {a["action"] for a in audit}
    assert (
        client.call("PATCH", base, {"status": "resolved", "assignee_id": None}, "agent")[1][
            "status"
        ]
        == "resolved"
    )


def test_knowledge_rules_agents_analytics_and_filters(client):
    status, found, _ = client.call("GET", "/api/knowledge/search?q=password", who="agent")
    assert status == 200 and found[0]["source"] == "knowledge_base"
    article = client.call("POST", "/api/knowledge", {"title": "T", "body": "B"}, "agent")[1]
    path = f"/api/knowledge/{article['id']}"
    assert client.call("PATCH", path, {"title": "T2"}, "agent")[1]["title"] == "T2"
    assert client.call("GET", path, who="agent")[0] == 200
    made = client.call(
        "POST",
        "/api/rules",
        {
            "name": "api rule",
            "conditions": {"needs_human": True},
            "actions": {"require_human": True},
        },
        "boss",
    )
    assert made[0] == 201
    assert (
        client.call("PATCH", f"/api/rules/{made[1]['id']}", {"enabled": False}, "boss")[1][
            "enabled"
        ]
        is False
    )
    assert client.call("GET", "/api/tickets/1/rules-preview", who="agent")[1]["fired"]
    assert client.call("GET", "/api/tickets/1/related", who="agent")[0] == 200
    assert client.call("GET", "/api/analytics", who="agent")[1]["volume"]["total"] >= 10
    escalated = client.call("GET", "/api/tickets?escalated=true", who="agent")[1]["items"]
    assert escalated and all(t["escalated"] for t in escalated)
    new_agent = {"email": "n@supportflow.example", "name": "N", "password": "longpassword1"}
    assert client.call("POST", "/api/agents", new_agent, "boss")[0] == 403
    created = client.call("POST", "/api/agents", new_agent, "admin")[1]
    token = client.call(
        "POST", "/api/auth/login", {"email": new_agent["email"], "password": new_agent["password"]}
    )[1]["access_token"]
    client.tokens["new"] = token
    client.call("PATCH", f"/api/agents/{created['id']}", {"active": False}, "admin")
    assert client.call("GET", "/api/auth/me", who="new")[0] == 401


def test_ingest_cors_and_openapi(client):
    inbound = {
        "external_id": "api-1",
        "customer_name": "A",
        "customer_email": "a@example.com",
        "subject": "Hi",
        "message": "Hello",
    }
    for channel in ("web", "email", "chat"):
        assert client.call("POST", f"/api/channels/{channel}/ingest", inbound, "agent")[1][
            "created"
        ]
    status, spec, _ = client.call("GET", "/openapi.json")
    assert status == 200
    documented = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops}
    assert documented == {(r.method, r.path) for r in ROUTES}
    refs = json.dumps(spec).split('"$ref": "#/components/schemas/')[1:]
    assert all(r.split('"')[0] in spec["components"]["schemas"] for r in refs)
    request = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    headers = client.call("OPTIONS", "/api/tickets", headers=request)[2]
    assert headers["access-control-allow-origin"] == "http://localhost:5173"
