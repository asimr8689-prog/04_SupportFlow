"""Regenerate src/demo/snapshot.json from the real API (synthetic seed data only).

Runs the Phase 1 dispatcher in-process on an in-memory SQLite database. No network, no files
other than the snapshot. Usage, from the project root:  python frontend/scripts/capture_demo.py
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from supportflow.api.auth import Authenticator  # noqa: E402
from supportflow.api.dispatch import handle, to_json  # noqa: E402
from supportflow.api.routes import ROUTES  # noqa: E402
from supportflow.cli import seed  # noqa: E402
from supportflow.core.service import SupportService  # noqa: E402
from supportflow.persistence.sqlite_repo import SQLiteRepository  # noqa: E402

PASSWORD = "demo-capture-only-password"
service = SupportService(SQLiteRepository())
seed(service, PASSWORD)
auth = Authenticator(service, "capture-secret-" * 4)
table = {(r.method, r.path): r for r in ROUTES}
tokens = {}


def call(method, template, ident=None, body=None, query=None, who="sam"):
    status, result = handle(
        table[(method, template)],
        auth,
        {} if ident is None else {"id": ident},
        query or {},
        f"Bearer {tokens[who]}" if who in tokens else None,
        json.dumps(body or {}).encode(),
    )
    assert status < 300, (method, template, status, result)
    return json.loads(to_json(result))


for who in ("sam", "alex"):
    login = {"email": f"{who}@supportflow.example", "password": PASSWORD}
    tokens[who] = call("POST", "/api/auth/login", body=login, who="nobody")["access_token"]

draft = call("POST", "/api/tickets/{id}/suggestions", 1, who="alex")
call(
    "PATCH",
    "/api/suggestions/{id}",
    draft["id"],
    {"body": draft["body"] + "\n\n(Edited by Alex)"},
    who="alex",
)
call("POST", "/api/suggestions/{id}/submit", draft["id"], who="alex")
call("POST", "/api/tickets/{id}/suggestions", 2, who="alex")

out = {}


def get(template, ident=None, query=None):
    key = template if ident is None else template.replace("{id}", str(ident))
    out[key] = call("GET", template, ident, query=query)


for path in (
    "/health",
    "/api/auth/me",
    "/api/meta",
    "/api/agents",
    "/api/approvals",
    "/api/knowledge",
    "/api/rules",
    "/api/analytics",
):
    get(path)
get("/api/tickets", query={"limit": "200"})
get("/api/audit", query={"limit": "200"})
for ticket in out["/api/tickets"]["items"]:
    for suffix in ("", "/related", "/knowledge", "/suggestions", "/rules-preview"):
        get("/api/tickets/{id}" + suffix, ticket["id"])
for article in out["/api/knowledge"]:
    get("/api/knowledge/{id}", article["id"])

target = ROOT / "frontend" / "src" / "demo" / "snapshot.json"
snapshot = {"captured_at": datetime.now(UTC).isoformat(), "responses": out}
target.write_text(json.dumps(snapshot, separators=(",", ":")) + "\n", encoding="utf-8")
print(f"Wrote {target.relative_to(ROOT)} with {len(out)} responses")
