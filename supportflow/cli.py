"""Command line: seed synthetic data, create agents, export OpenAPI, run an offline demo."""

import argparse
import getpass
import json
import os
from pathlib import Path

from .bootstrap import build_service
from .config import Settings
from .core.errors import SupportFlowError
from .core.service import SYSTEM, Actor, SupportService
from .persistence.sqlite_repo import SQLiteRepository

DATA = Path(__file__).parent / "data"
DEMO_AGENTS = (
    ("admin@supportflow.example", "Ada Admin", "admin", "general_support"),
    ("sam@supportflow.example", "Sam Supervisor", "supervisor", "escalations"),
    ("alex@supportflow.example", "Alex Agent", "agent", "billing"),
)


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed(service: SupportService, password: str) -> dict:
    """Idempotent: loads synthetic agents, rules, articles and tickets."""
    existing = {a["email"] for a in service.list_agents()}
    for email, name, role, team in DEMO_AGENTS:
        if email not in existing:
            service.create_agent(
                {"email": email, "name": name, "role": role, "team": team, "password": password},
                SYSTEM,
            )
    service.install_default_rules()
    if not service.list_articles():
        for article in load("articles.json"):
            service.create_article(article, SYSTEM)
    agent = Actor("alex@supportflow.example")
    for index, ticket in enumerate(load("tickets.json")):
        payload = {**ticket, "message": ticket["description"], "external_id": f"seed-{index}"}
        payload.pop("description")
        service.ingest(payload.pop("channel"), payload, agent)
    return {
        "agents": len(service.list_agents()),
        "articles": len(service.list_articles()),
        "tickets": service.list_tickets()["total"],
        "rules": len(service.list_rules()),
    }


def demo() -> None:
    service = SupportService(SQLiteRepository())
    print("Seeded:", seed(service, "offline-demo-password"))
    agent = Actor("alex@supportflow.example")
    boss = Actor("sam@supportflow.example", role="supervisor")
    ticket = service.get_ticket(1)
    analysis = ticket["analysis"]["result"]
    print(f"\nTicket {ticket['id']}: {ticket['subject']}")
    for key in ("category", "priority", "sentiment"):
        item = analysis[key]
        print(f"  {key}: {item['value']} ({item['confidence']}) {item['reasons'][0]}")
    print(f"  team: {ticket['team']}, escalated: {ticket['escalated']}")
    suggestion = service.create_suggestion(1, agent)
    print("\nRetrieved:", [s["title"] for s in suggestion["sources"]])
    print("Suggested draft (not sent):\n" + suggestion["body"])
    approval = service.submit_suggestion(suggestion["id"], agent)
    service.decide_approval(approval["id"], True, boss, "Checked")
    done = service.execute_approval(approval["id"], boss)
    print(f"\nReply approval: {done['status']} by {done['decided_by']} (mock delivery only)")
    print(
        "Pending actions:", [(a["ticket_id"], a["kind"]) for a in service.list_approvals("pending")]
    )
    print("Analytics:", json.dumps(service.analytics()["automation"], indent=2))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="supportflow")
    parser.add_argument("command", choices=("demo", "seed", "create-admin", "openapi"))
    parser.add_argument("--email")
    parser.add_argument("--name", default="Administrator")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            demo()
        elif args.command == "openapi":
            from .api.openapi import build

            print(json.dumps(build(), indent=2))
        else:
            service = build_service(Settings.from_env())
            password = os.environ.get("SUPPORTFLOW_SEED_PASSWORD") or getpass.getpass("Password: ")
            if args.command == "seed":
                print(seed(service, password))
            else:
                service.create_agent(
                    {"email": args.email, "name": args.name, "role": "admin", "password": password},
                    SYSTEM,
                )
                print("Administrator created.")
    except SupportFlowError as error:
        print(f"Error: {error.message}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
