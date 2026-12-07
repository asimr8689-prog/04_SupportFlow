"""Application service: every state change goes through here and is audited."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from . import analytics, knowledge
from . import constants as c
from . import rules as rule_engine
from . import validation as v
from .channels import ChannelAdapter, default_adapters
from .duplicates import find_related
from .errors import (
    AuthError,
    ConflictError,
    NotFoundError,
    PermissionDenied,
    SupportFlowError,
    ValidationError,
)
from .privacy import hash_password, mask_sensitive, verify_password
from .providers import AIProvider, MockAIProvider, review_reply
from .repository import Repository

log = logging.getLogger("supportflow.service")
OPEN_APPROVALS = ("pending", "approved", "executing")


@dataclass(frozen=True)
class Actor:
    name: str
    type: str = "agent"  # agent | automation | system
    role: str = "agent"
    id: int | None = None


AUTOMATION = Actor("rules-engine", "automation", "agent")
SYSTEM = Actor("system", "system", "admin")


def require_role(actor: Actor, role: str) -> None:
    if c.ROLE_RANK[actor.role] < c.ROLE_RANK[role]:
        raise PermissionDenied(f"This action requires the {role} role.")


def public_agent(agent: dict) -> dict:
    return {k: val for k, val in agent.items() if k != "password_hash"}


class SupportService:
    def __init__(
        self,
        repo: Repository,
        provider: AIProvider | None = None,
        channels: dict[str, ChannelAdapter] | None = None,
        clock: Callable[[], datetime] | None = None,
        signature: str = "The Support Team",
    ):
        self.repo = repo
        self.provider = provider or MockAIProvider()
        self.channels = channels or default_adapters()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.signature = signature

    # ---- helpers -------------------------------------------------------
    def _audit(
        self,
        actor: Actor,
        action: str,
        entity: str,
        entity_id: int | None = None,
        ticket_id: int | None = None,
        details: dict | None = None,
    ) -> None:
        self.repo.insert(
            "audit_log",
            {
                "created_at": self.clock(),
                "actor": actor.name,
                "actor_type": actor.type,
                "action": action,
                "entity_type": entity,
                "entity_id": entity_id,
                "ticket_id": ticket_id,
                "details": details or {},
            },
        )
        log.info(action, extra={"entity": entity, "entity_id": entity_id, "ticket_id": ticket_id})

    def _require(self, table: str, row_id: int) -> dict:
        row = self.repo.get(table, row_id)
        if row is None:
            raise NotFoundError(f"{table.rstrip('s').title()} {row_id} was not found.")
        return row

    def _messages(self, ticket_id: int) -> list[dict]:
        return self.repo.find("messages", {"ticket_id": ticket_id})

    def _last_customer_message(self, ticket_id: int) -> int:
        return max(
            (m["id"] for m in self._messages(ticket_id) if m["author_type"] == "customer"),
            default=0,
        )

    def _add_message(self, ticket_id, author_type, author_name, body, delivery=None):
        return self.repo.insert(
            "messages",
            {
                "ticket_id": ticket_id,
                "author_type": author_type,
                "author_name": author_name,
                "body": body,
                "delivery": delivery,
                "created_at": self.clock(),
            },
        )

    def _update_ticket(self, ticket_id: int, changes: dict) -> dict:
        self.repo.update("tickets", ticket_id, {**changes, "updated_at": self.clock()})
        return self.repo.get("tickets", ticket_id)

    # ---- agents --------------------------------------------------------
    def create_agent(self, data: dict, actor: Actor) -> dict:
        require_role(actor, "admin")
        password = data.get("password") or ""
        if len(password) < 10 or len(password) > 200:
            raise ValidationError("password must be 10 to 200 characters.")
        email = v.email(data.get("email"))
        values = {
            "email": email,
            "name": v.text(data.get("name"), "name", 100),
            "role": v.choice(data.get("role", "agent"), "role", c.ROLES),
            "team": v.choice(data.get("team", "general_support"), "team", c.TEAMS),
            "password_hash": hash_password(password),
            "active": True,
            "created_at": self.clock(),
        }
        with self.repo.transaction():
            if self.repo.find("agents", {"email": email}):
                raise ConflictError("An agent with this email already exists.")
            agent = self.repo.insert("agents", values)
            self._audit(
                actor, "agent.created", "agent", agent["id"], details={"role": agent["role"]}
            )
        return public_agent(agent)

    def set_agent_active(self, agent_id: int, active: bool, actor: Actor) -> dict:
        require_role(actor, "admin")
        if actor.id == agent_id and not active:
            raise ValidationError("You cannot deactivate yourself.")
        with self.repo.transaction():
            self._require("agents", agent_id)
            self.repo.update("agents", agent_id, {"active": bool(active)})
            self._audit(
                actor, "agent.activated" if active else "agent.deactivated", "agent", agent_id
            )
        return public_agent(self.repo.get("agents", agent_id))

    def authenticate(self, email: str, password: str) -> dict:
        found = self.repo.find("agents", {"email": (email or "").strip().lower()})
        if (
            not found
            or not found[0]["active"]
            or not verify_password(password or "", found[0]["password_hash"])
        ):
            raise AuthError("Invalid email or password.")
        return public_agent(found[0])

    def list_agents(self) -> list[dict]:
        return [public_agent(a) for a in self.repo.find("agents")]

    # ---- tickets -------------------------------------------------------
    def create_ticket(self, data: dict, actor: Actor) -> dict:
        subject = mask_sensitive(v.text(data.get("subject"), "subject", 200))
        description = mask_sensitive(v.text(data.get("description"), "description", 10000))
        name = v.text(data.get("customer_name"), "customer_name", 100)
        email = v.email(data.get("customer_email"))
        channel = v.choice(data.get("channel", "web"), "channel", c.CHANNELS)
        customer_type = v.choice(
            data.get("customer_type", "standard"), "customer_type", c.CUSTOMER_TYPES
        )
        external_id = v.text(data.get("external_id"), "external_id", 200, required=False) or None
        now = self.clock()
        with self.repo.transaction():
            ticket = self.repo.insert(
                "tickets",
                {
                    "reference": f"SF-{uuid.uuid4().hex[:10].upper()}",
                    "customer_name": name,
                    "customer_email": email,
                    "customer_type": customer_type,
                    "subject": subject,
                    "description": description,
                    "channel": channel,
                    "external_id": external_id,
                    "status": "open",
                    "category": None,
                    "priority": None,
                    "urgency": None,
                    "sentiment": None,
                    "team": None,
                    "assignee_id": None,
                    "needs_human": False,
                    "escalated": False,
                    "team_locked": False,
                    "priority_locked": False,
                    "category_locked": False,
                    "created_at": now,
                    "updated_at": now,
                    "first_response_at": None,
                    "resolved_at": None,
                    "closed_at": None,
                },
            )
            self._add_message(ticket["id"], "customer", name, description)
            self._audit(
                actor, "ticket.created", "ticket", ticket["id"], ticket["id"], {"channel": channel}
            )
            self._process(ticket["id"])
            duplicates = [
                r for r in self.related_tickets(ticket["id"]) if r["relation"] == "likely_duplicate"
            ]
            if duplicates:
                self._audit(
                    AUTOMATION,
                    "ticket.possible_duplicate",
                    "ticket",
                    ticket["id"],
                    ticket["id"],
                    {"of": [d["ticket_id"] for d in duplicates]},
                )
        return {**self.get_ticket(ticket["id"]), "possible_duplicates": duplicates}

    def ingest(self, channel: str, payload: dict, actor: Actor) -> dict:
        v.choice(channel, "channel", c.CHANNELS)
        data = self.channels[channel].parse_inbound(payload)
        with self.repo.transaction():
            existing = self.repo.find(
                "tickets", {"channel": channel, "external_id": data["external_id"].strip()}
            )
            if existing:
                return {"created": False, "ticket": self.get_ticket(existing[0]["id"])}
            return {"created": True, "ticket": self.create_ticket(data, actor)}

    def get_ticket(self, ticket_id: int) -> dict:
        ticket = self._require("tickets", ticket_id)
        analyses = self.repo.find("analyses", {"ticket_id": ticket_id}, newest_first=True, limit=1)
        return {
            **ticket,
            "status_label": c.STATUS_LABELS[ticket["status"]],
            "messages": self._messages(ticket_id),
            "analysis": analyses[0] if analyses else None,
        }

    def list_tickets(
        self, filters: dict | None = None, q: str = "", limit: int = 50, offset: int = 0
    ) -> dict:
        exact = {k: val for k, val in (filters or {}).items() if val is not None}
        rows = self.repo.find("tickets", exact, newest_first=True)
        if q:
            needle = q.strip().lower()
            hits = {
                m["ticket_id"] for m in self.repo.find("messages") if needle in m["body"].lower()
            }
            fields = ("reference", "subject", "description", "customer_name", "customer_email")
            rows = [
                t for t in rows if t["id"] in hits or any(needle in t[f].lower() for f in fields)
            ]
        return {
            "items": rows[offset : offset + limit],
            "total": len(rows),
            "limit": limit,
            "offset": offset,
        }

    def update_ticket(self, ticket_id: int, changes: dict, actor: Actor) -> dict:
        allowed = {
            "status",
            "priority",
            "category",
            "team",
            "assignee_id",
            "subject",
            "customer_type",
            "escalated",
        }
        if not changes or set(changes) - allowed:
            raise ValidationError(f"Provide one or more of: {', '.join(sorted(allowed))}.")
        with self.repo.transaction():
            ticket = self._require("tickets", ticket_id)
            update: dict = {}
            for field, value in changes.items():
                if field == "status":
                    v.choice(value, "status", c.STATUSES)
                    if value == ticket["status"]:
                        continue
                    if value not in c.TRANSITIONS[ticket["status"]]:
                        raise ConflictError(
                            f"Cannot move a ticket from {ticket['status']} to {value}."
                        )
                    update.update(self._status_changes(ticket, value))
                elif field == "priority":
                    update.update(
                        priority=v.choice(value, field, c.PRIORITIES), priority_locked=True
                    )
                elif field == "category":
                    update.update(
                        category=v.choice(value, field, c.CATEGORIES), category_locked=True
                    )
                elif field == "team":
                    update.update(team=v.choice(value, field, c.TEAMS), team_locked=True)
                elif field == "assignee_id":
                    if value is not None and not self._require("agents", value)["active"]:
                        raise ValidationError("The assignee is not an active agent.")
                    update[field] = value
                elif field == "subject":
                    update[field] = mask_sensitive(v.text(value, field, 200))
                elif field == "customer_type":
                    update[field] = v.choice(value, field, c.CUSTOMER_TYPES)
                elif field == "escalated":
                    if not isinstance(value, bool):
                        raise ValidationError("escalated must be true or false.")
                    if not value:
                        require_role(actor, "supervisor")
                    update[field] = value
                    if value:
                        update["needs_human"] = True
            if update:
                self._update_ticket(ticket_id, update)
                if update.get("status") in ("resolved", "closed"):
                    self._supersede_replies(ticket_id, actor, f"ticket {update['status']}")
                self._audit(
                    actor,
                    "ticket.updated",
                    "ticket",
                    ticket_id,
                    ticket_id,
                    {
                        "changes": {
                            k: {"from": str(ticket[k]), "to": str(val)}
                            for k, val in update.items()
                            if k in allowed - {"subject"} and ticket[k] != val
                        }
                    },
                )
        return self.get_ticket(ticket_id)

    def _status_changes(self, ticket: dict, status: str) -> dict:
        now = self.clock()
        changes = {"status": status}
        if status == "resolved":
            changes.update(resolved_at=now, closed_at=None)
        elif status == "closed":
            changes["closed_at"] = now
        else:
            changes.update(resolved_at=None, closed_at=None)
        return changes

    def add_message(self, ticket_id: int, author_type: str, body: str, actor: Actor) -> dict:
        """Record an inbound customer message or an internal note.

        Replies to customers can only be created by executing an approved send_reply.
        """
        v.choice(author_type, "author_type", ("customer", "note"))
        body = mask_sensitive(v.text(body, "body", 10000))
        with self.repo.transaction():
            ticket = self._require("tickets", ticket_id)
            if ticket["status"] == "closed" and author_type == "customer":
                self._update_ticket(ticket_id, self._status_changes(ticket, "open"))
                self._audit(SYSTEM, "ticket.reopened", "ticket", ticket_id, ticket_id)
            name = ticket["customer_name"] if author_type == "customer" else actor.name
            message = self._add_message(ticket_id, author_type, name, body)
            self._audit(actor, f"message.{author_type}_added", "message", message["id"], ticket_id)
            if author_type == "customer":
                if ticket["status"] in ("waiting_for_customer", "resolved"):
                    self._update_ticket(ticket_id, self._status_changes(ticket, "open"))
                    self._audit(SYSTEM, "ticket.reopened", "ticket", ticket_id, ticket_id)
                self._supersede_replies(ticket_id, SYSTEM, "new customer message")
                self._process(ticket_id)
            else:
                self._update_ticket(ticket_id, {})
        return message

    def related_tickets(self, ticket_id: int) -> list[dict]:
        ticket = self._require("tickets", ticket_id)
        return find_related(ticket, self.repo.find("tickets"))

    # ---- analysis and automation --------------------------------------
    def analyse_ticket(self, ticket_id: int, actor: Actor) -> dict:
        with self.repo.transaction():
            self._require("tickets", ticket_id)
            self._audit(actor, "analysis.requested", "ticket", ticket_id, ticket_id)
            self._process(ticket_id)
        return self.get_ticket(ticket_id)

    def _process(self, ticket_id: int) -> None:
        ticket = self.repo.get("tickets", ticket_id)
        texts = [m["body"] for m in self._messages(ticket_id) if m["author_type"] == "customer"]
        result = self.provider.analyse(ticket["subject"], texts, ticket["customer_type"])
        record = self.repo.insert(
            "analyses",
            {
                "ticket_id": ticket_id,
                "provider": self.provider.name,
                "result": result,
                "created_at": self.clock(),
            },
        )
        category = ticket["category"] if ticket["category_locked"] else result["category"]["value"]
        priority = result["priority"]["value"]
        if ticket["priority_locked"]:
            priority = ticket["priority"]
        elif ticket["priority"]:  # automation never lowers an existing priority
            priority = max(priority, ticket["priority"], key=c.PRIORITIES.index)
        self._audit(
            AUTOMATION,
            "ticket.analysed",
            "analysis",
            record["id"],
            ticket_id,
            {"category": category, "priority": priority, "sentiment": result["sentiment"]["value"]},
        )
        facts = {
            # A manual priority is kept, but must not hide new urgency from escalation rules.
            "category": category,
            "priority": max(priority, result["priority"]["value"], key=c.PRIORITIES.index),
            "sentiment": result["sentiment"]["value"],
            "customer_type": ticket["customer_type"],
            "intents": [i["intent"] for i in result["intents"]],
            "needs_human": result["needs_human"],
            "text": "\n".join([ticket["subject"], *texts]),
        }
        outcome = rule_engine.evaluate(self.repo.find("rules"), facts)
        if ticket["priority_locked"]:
            outcome["priority"] = ticket["priority"]
        escalated = ticket["escalated"] or outcome["escalate"]
        team = ticket["team"]
        if not ticket["team_locked"]:
            team = outcome["team"] or team or c.CATEGORY_TEAM[category]
        needs_human = result["needs_human"] or outcome["require_human"] or escalated
        self._update_ticket(
            ticket_id,
            {
                "category": category,
                "priority": outcome["priority"],
                "urgency": result["urgency"]["value"],
                "sentiment": result["sentiment"]["value"],
                "team": team,
                "escalated": escalated,
                "needs_human": needs_human,
            },
        )

        seen = {
            a["details"].get("rule_id")
            for a in self.repo.find("audit_log", {"ticket_id": ticket_id, "action": "rule.fired"})
        }
        for fired in outcome["fired"]:
            if fired["rule_id"] not in seen:
                self._audit(AUTOMATION, "rule.fired", "rule", fired["rule_id"], ticket_id, fired)
        for changed, action, details in (
            (team != ticket["team"], "routing.team_assigned", {"team": team}),
            (
                outcome["priority"] != ticket["priority"],
                "routing.priority_set",
                {"priority": outcome["priority"]},
            ),
            (escalated and not ticket["escalated"], "escalation.raised", {}),
            (
                needs_human and not ticket["needs_human"],
                "routing.human_required",
                {"reasons": result["human_reasons"]},
            ),
        ):
            if changed:
                self._audit(AUTOMATION, action, "ticket", ticket_id, ticket_id, details)
        for proposal in outcome["proposals"]:
            kind = proposal["kind"]
            existing = self.repo.find("approvals", {"ticket_id": ticket_id, "kind": kind})
            if any(a["status"] != "superseded" for a in existing):
                continue
            payload = {"note": "Proposed by an automation rule. Verify before approving."}
            orders = result["entities"]["order_ids"]
            if orders and kind in ("refund", "cancellation"):
                payload["order_id"] = orders[0]
            self._insert_approval(ticket_id, kind, payload, AUTOMATION)

    # ---- suggested replies --------------------------------------------
    def knowledge_for_ticket(self, ticket_id: int, limit: int = 3) -> list[dict]:
        ticket = self._require("tickets", ticket_id)
        latest = [m["body"] for m in self._messages(ticket_id) if m["author_type"] == "customer"]
        return self.search_articles(
            f"{ticket['subject']} {latest[-1]}", ticket["category"], limit, min_matches=2
        )

    def create_suggestion(self, ticket_id: int, actor: Actor) -> dict:
        ticket = self._require("tickets", ticket_id)
        if ticket["status"] == "closed":
            raise ConflictError("Reopen the ticket before drafting a reply.")
        conversation = [m for m in self._messages(ticket_id) if m["author_type"] != "note"]
        analysis = self.repo.find("analyses", {"ticket_id": ticket_id}, newest_first=True, limit=1)[
            0
        ]["result"]
        sources = self.knowledge_for_ticket(ticket_id)
        last = self._last_customer_message(ticket_id)
        draft = self.provider.draft_reply(
            {  # outside the transaction: may be slow
                "ticket": ticket,
                "analysis": analysis,
                "conversation": conversation,
                "sources": sources,
                "signature": self.signature,
                "has_agent_reply": any(m["author_type"] == "agent" for m in conversation),
            }
        )
        warnings = list(dict.fromkeys(draft["warnings"] + review_reply(draft["body"])))
        with self.repo.transaction():
            if self._last_customer_message(ticket_id) != last:
                raise ConflictError("The conversation changed while drafting. Try again.")
            now = self.clock()
            for old in self.repo.find("suggestions", {"ticket_id": ticket_id, "status": "draft"}):
                self.repo.update(
                    "suggestions", old["id"], {"status": "superseded", "updated_at": now}
                )
            row = self.repo.insert(
                "suggestions",
                {
                    "ticket_id": ticket_id,
                    "provider": draft["provider"],
                    "generated_body": draft["body"],
                    "edited_body": None,
                    "sources": sources,
                    "warnings": warnings,
                    "status": "draft",
                    "last_message_id": last,
                    "edited_by": None,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            self._audit(
                actor,
                "suggestion.created",
                "suggestion",
                row["id"],
                ticket_id,
                {"provider": draft["provider"], "article_ids": [s["article_id"] for s in sources]},
            )
        return self.present_suggestion(row)

    @staticmethod
    def present_suggestion(row: dict) -> dict:
        return {
            **row,
            "body": row["edited_body"] or row["generated_body"],
            "ai_generated": True,
            "auto_send": False,
        }

    def list_suggestions(self, ticket_id: int) -> list[dict]:
        self._require("tickets", ticket_id)
        return [
            self.present_suggestion(s)
            for s in self.repo.find("suggestions", {"ticket_id": ticket_id}, newest_first=True)
        ]

    def _draft(self, suggestion_id: int) -> dict:
        row = self._require("suggestions", suggestion_id)
        if row["status"] != "draft":
            raise ConflictError(f"Suggestion is {row['status']} and can no longer be changed.")
        return row

    def edit_suggestion(self, suggestion_id: int, body: str, actor: Actor) -> dict:
        body = mask_sensitive(v.text(body, "body", 5000))
        with self.repo.transaction():
            row = self._draft(suggestion_id)
            self.repo.update(
                "suggestions",
                suggestion_id,
                {
                    "edited_body": body,
                    "edited_by": actor.name,
                    "warnings": review_reply(body),
                    "updated_at": self.clock(),
                },
            )
            self._audit(actor, "suggestion.edited", "suggestion", suggestion_id, row["ticket_id"])
        return self.present_suggestion(self.repo.get("suggestions", suggestion_id))

    def discard_suggestion(self, suggestion_id: int, actor: Actor) -> dict:
        with self.repo.transaction():
            row = self._draft(suggestion_id)
            self.repo.update(
                "suggestions", suggestion_id, {"status": "discarded", "updated_at": self.clock()}
            )
            self._audit(
                actor, "suggestion.discarded", "suggestion", suggestion_id, row["ticket_id"]
            )
        return self.present_suggestion(self.repo.get("suggestions", suggestion_id))

    def submit_suggestion(self, suggestion_id: int, actor: Actor) -> dict:
        with self.repo.transaction():
            row = self._draft(suggestion_id)
            if row["last_message_id"] != self._last_customer_message(row["ticket_id"]):
                raise ConflictError("The customer has written again. Create a new draft.")
            if any(
                a["status"] in OPEN_APPROVALS
                for a in self.repo.find(
                    "approvals", {"ticket_id": row["ticket_id"], "kind": "send_reply"}
                )
            ):
                raise ConflictError("A reply is already awaiting approval or execution.")
            body = row["edited_body"] or row["generated_body"]
            payload = v.approval_payload("send_reply", {"body": body}, complete=True)
            approval = self._insert_approval(
                row["ticket_id"], "send_reply", payload, actor, suggestion_id
            )
            self.repo.update(
                "suggestions", suggestion_id, {"status": "submitted", "updated_at": self.clock()}
            )
        return approval

    def _supersede_replies(self, ticket_id: int, actor: Actor, reason: str) -> None:
        for row in self.repo.find("approvals", {"ticket_id": ticket_id, "kind": "send_reply"}):
            # Conditional, so a reply that another request is already sending is not relabelled.
            if row["status"] in ("pending", "approved") and self.repo.update(
                "approvals", row["id"], {"status": "superseded"}, expect={"status": row["status"]}
            ):
                self._audit(
                    actor,
                    "approval.superseded",
                    "approval",
                    row["id"],
                    ticket_id,
                    {"reason": reason},
                )
        for row in self.repo.find("suggestions", {"ticket_id": ticket_id}):
            if row["status"] in ("draft", "submitted"):
                self.repo.update(
                    "suggestions", row["id"], {"status": "superseded", "updated_at": self.clock()}
                )

    # ---- approvals -----------------------------------------------------
    def _insert_approval(self, ticket_id, kind, payload, actor, suggestion_id=None) -> dict:
        row = self.repo.insert(
            "approvals",
            {
                "ticket_id": ticket_id,
                "kind": kind,
                "status": "pending",
                "payload": payload,
                "original_payload": payload,
                "suggestion_id": suggestion_id,
                "requested_by": actor.name,
                "requested_at": self.clock(),
                "modified_by": None,
                "decided_by": None,
                "decided_at": None,
                "decision_note": None,
                "executed_by": None,
                "executed_at": None,
            },
        )
        self._audit(actor, "approval.requested", "approval", row["id"], ticket_id, {"kind": kind})
        return row

    def request_approval(self, ticket_id: int, kind: str, payload: dict, actor: Actor) -> dict:
        v.choice(kind, "kind", c.APPROVAL_KINDS)
        payload = v.approval_payload(kind, payload, complete=False)
        if "body" in payload:
            payload["body"] = mask_sensitive(payload["body"])
        with self.repo.transaction():
            ticket = self._require("tickets", ticket_id)
            if ticket["status"] == "closed":
                raise ConflictError("Reopen the ticket before requesting an action.")
            if any(
                a["status"] in OPEN_APPROVALS
                for a in self.repo.find("approvals", {"ticket_id": ticket_id, "kind": kind})
            ):
                raise ConflictError(f"An open {kind} approval already exists for this ticket.")
            return self._insert_approval(ticket_id, kind, payload, actor)

    def list_approvals(self, status: str | None = None, ticket_id: int | None = None):
        filters = {
            k: val for k, val in (("status", status), ("ticket_id", ticket_id)) if val is not None
        }
        return self.repo.find("approvals", filters, newest_first=True)

    def _pending(self, approval_id: int) -> dict:
        row = self._require("approvals", approval_id)
        if row["status"] != "pending":
            raise ConflictError(f"Approval is already {row['status']}.")
        return row

    def modify_approval(self, approval_id: int, payload: dict, actor: Actor) -> dict:
        with self.repo.transaction():
            row = self._pending(approval_id)
            self._apply_modification(row, payload, actor)
        return self.repo.get("approvals", approval_id)

    def _apply_modification(self, row: dict, payload: dict, actor: Actor) -> dict:
        clean = v.approval_payload(row["kind"], payload, complete=False)
        if "body" in clean:
            clean["body"] = mask_sensitive(clean["body"])
        changed = sorted(
            k for k in set(clean) | set(row["payload"]) if clean.get(k) != row["payload"].get(k)
        )
        if changed:
            if not self.repo.update(
                "approvals",
                row["id"],
                {"payload": clean, "modified_by": actor.name},
                expect={"status": "pending"},
            ):
                raise ConflictError("Approval changed while you were editing.")
            self._audit(
                actor,
                "approval.modified",
                "approval",
                row["id"],
                row["ticket_id"],
                {"changed_fields": changed},
            )
        return clean

    def decide_approval(
        self,
        approval_id: int,
        approve: bool,
        actor: Actor,
        note: str = "",
        payload: dict | None = None,
    ) -> dict:
        if actor.type != "agent":
            raise PermissionDenied("Only a signed-in person can decide an approval.")
        note = mask_sensitive(v.text(note, "note", 500, required=False))
        with self.repo.transaction():
            row = self._pending(approval_id)
            if row["kind"] in c.SENSITIVE_KINDS:
                require_role(actor, "supervisor")
                if approve and row["requested_by"] == actor.name:
                    raise PermissionDenied("A different person must approve your own request.")
            final = row["payload"]
            if payload is not None:
                if not approve:
                    raise ValidationError("A payload can only accompany an approval.")
                final = self._apply_modification(row, payload, actor)
            if approve:
                v.approval_payload(row["kind"], final, complete=True)
            status = "approved" if approve else "rejected"
            if not self.repo.update(
                "approvals",
                approval_id,
                {
                    "status": status,
                    "decided_by": actor.name,
                    "decided_at": self.clock(),
                    "decision_note": note or None,
                },
                expect={"status": "pending"},
            ):
                raise ConflictError("Approval changed while you were deciding.")
            if not approve and row["suggestion_id"]:
                self.repo.update(
                    "suggestions",
                    row["suggestion_id"],
                    {"status": "discarded", "updated_at": self.clock()},
                )
            self._audit(
                actor,
                f"approval.{status}",
                "approval",
                approval_id,
                row["ticket_id"],
                {"kind": row["kind"]},
            )
        return self.repo.get("approvals", approval_id)

    def execute_approval(self, approval_id: int, actor: Actor, completion_note: str = "") -> dict:
        """Carry out an approved action as an explicit second step by a person.

        Replies go through the channel adapter (mock by default). Refunds, cancellations and
        account changes are only recorded: the person performs them in the relevant system.
        """
        if actor.type != "agent":
            raise PermissionDenied("Only a signed-in person can execute an approval.")
        note = mask_sensitive(v.text(completion_note, "completion_note", 500, required=False))
        with self.repo.transaction():
            row = self._require("approvals", approval_id)
            if row["status"] != "approved":
                raise ConflictError(f"Only approved actions can be executed (is {row['status']}).")
            ticket = self._require("tickets", row["ticket_id"])
            reply = row["kind"] == "send_reply"
            if reply and ticket["status"] == "closed":
                raise ConflictError("The ticket is closed.")
            if not reply:
                require_role(actor, "supervisor")
                if not note:
                    raise ValidationError("completion_note is required: say where it was done.")
            if not self.repo.update(
                "approvals", approval_id, {"status": "executing"}, expect={"status": "approved"}
            ):
                raise ConflictError("Approval is already being executed.")
        receipt = None
        if reply:
            try:
                receipt = self.channels[ticket["channel"]].send(
                    ticket["customer_email"], f"Re: {ticket['subject']}", row["payload"]["body"]
                )
            except Exception as error:
                with self.repo.transaction():
                    self.repo.update("approvals", approval_id, {"status": "failed"})
                    self._audit(
                        actor,
                        "approval.failed",
                        "approval",
                        approval_id,
                        ticket["id"],
                        {"error_type": type(error).__name__},
                    )
                failure = SupportFlowError("The channel could not deliver the reply.")
                failure.status, failure.code = 502, "delivery_failed"
                raise failure from error
        with self.repo.transaction():
            now = self.clock()
            self.repo.update(
                "approvals",
                approval_id,
                {"status": "executed", "executed_by": actor.name, "executed_at": now},
            )
            if reply:
                self._add_message(
                    ticket["id"], "agent", actor.name, row["payload"]["body"], receipt
                )
                current = self.repo.get("tickets", ticket["id"])
                changes = {"first_response_at": current["first_response_at"] or now}
                if current["status"] in ("open", "in_progress"):
                    changes["status"] = "waiting_for_customer"
                self._update_ticket(ticket["id"], changes)
                if row["suggestion_id"]:
                    self.repo.update(
                        "suggestions", row["suggestion_id"], {"status": "sent", "updated_at": now}
                    )
            details = {"kind": row["kind"]}
            if receipt:
                details.update(delivery_id=receipt["delivery_id"], simulated=receipt["simulated"])
            else:
                details["completion_note"] = note
            self._audit(actor, "approval.executed", "approval", approval_id, ticket["id"], details)
        return self.repo.get("approvals", approval_id)

    # ---- knowledge base ------------------------------------------------
    def _article_values(self, data: dict) -> dict:
        checks = {
            "title": lambda x: v.text(x, "title", 200),
            "body": lambda x: v.text(x, "body", 20000),
            "category": lambda x: v.choice(x, "category", c.CATEGORIES),
            "tags": v.tags,
            "status": lambda x: v.choice(x, "status", c.ARTICLE_STATUSES),
        }
        if set(data) - set(checks):
            raise ValidationError("Unknown article field.")
        return {k: checks[k](val) for k, val in data.items()}

    def create_article(self, data: dict, actor: Actor) -> dict:
        values = self._article_values(
            {
                "title": None,
                "body": None,
                "category": "general",
                "tags": [],
                "status": "draft",
                **data,
            }
        )
        if values["status"] != "draft":
            require_role(actor, "supervisor")
        now = self.clock()
        with self.repo.transaction():
            row = self.repo.insert(
                "articles",
                {**values, "created_by": actor.name, "created_at": now, "updated_at": now},
            )
            self._audit(actor, "article.created", "article", row["id"])
        return row

    def update_article(self, article_id: int, data: dict, actor: Actor) -> dict:
        values = self._article_values(data)
        if not values:
            raise ValidationError("No changes were provided.")
        with self.repo.transaction():
            row = self._require("articles", article_id)
            if row["status"] != "draft" or values.get("status", "draft") != "draft":
                require_role(actor, "supervisor")
            self.repo.update("articles", article_id, {**values, "updated_at": self.clock()})
            self._audit(
                actor, "article.updated", "article", article_id, details={"fields": sorted(values)}
            )
        return self.repo.get("articles", article_id)

    def get_article(self, article_id: int) -> dict:
        return self._require("articles", article_id)

    def list_articles(self, category: str | None = None, status: str | None = None):
        filters = {k: val for k, val in (("category", category), ("status", status)) if val}
        return self.repo.find("articles", filters)

    def search_articles(
        self, query: str, category: str | None = None, limit: int = 5, min_matches: int = 1
    ) -> list[dict]:
        published = self.repo.find("articles", {"status": "published"})
        return knowledge.search(published, query, category, limit, min_matches)

    # ---- rules, audit, analytics --------------------------------------
    def list_rules(self) -> list[dict]:
        return sorted(self.repo.find("rules"), key=lambda r: (r["position"], r["id"]))

    def _rule_values(self, data: dict) -> dict:
        rule_engine.validate_rule(data.get("conditions"), data.get("actions"))
        position = data.get("position", 100)
        if (
            isinstance(position, bool)
            or not isinstance(position, int)
            or not 0 <= position <= 10000
        ):
            raise ValidationError("position must be an integer from 0 to 10000.")
        return {
            "name": v.text(data.get("name"), "name", 100),
            "position": position,
            "enabled": bool(data.get("enabled", True)),
            "stop_processing": bool(data.get("stop_processing", False)),
            "conditions": data["conditions"],
            "actions": data["actions"],
        }

    def create_rule(self, data: dict, actor: Actor) -> dict:
        require_role(actor, "supervisor")
        values, now = self._rule_values(data), self.clock()
        with self.repo.transaction():
            if self.repo.find("rules", {"name": values["name"]}):
                raise ConflictError("A rule with this name already exists.")
            row = self.repo.insert("rules", {**values, "created_at": now, "updated_at": now})
            self._audit(actor, "rule.created", "rule", row["id"])
        return row

    def update_rule(self, rule_id: int, data: dict, actor: Actor) -> dict:
        require_role(actor, "supervisor")
        with self.repo.transaction():
            current = self._require("rules", rule_id)
            values = self._rule_values({**current, **data})
            self.repo.update("rules", rule_id, {**values, "updated_at": self.clock()})
            self._audit(actor, "rule.updated", "rule", rule_id, details={"fields": sorted(data)})
        return self.repo.get("rules", rule_id)

    def install_default_rules(self) -> int:
        with self.repo.transaction():
            if self.repo.find("rules", limit=1):
                return 0
            for rule in rule_engine.DEFAULT_RULES:
                self.create_rule(rule, SYSTEM)
        return len(rule_engine.DEFAULT_RULES)

    def preview_rules(self, ticket_id: int) -> dict:
        """Dry run of the current rules against a ticket. Changes nothing."""
        ticket = self.get_ticket(ticket_id)
        result = ticket["analysis"]["result"]
        facts = {
            "category": ticket["category"],
            "priority": ticket["priority"],
            "sentiment": ticket["sentiment"],
            "customer_type": ticket["customer_type"],
            "intents": [i["intent"] for i in result["intents"]],
            "needs_human": result["needs_human"],
            "text": "\n".join(
                [
                    ticket["subject"],
                    *[m["body"] for m in ticket["messages"] if m["author_type"] == "customer"],
                ]
            ),
        }
        return rule_engine.evaluate(self.repo.find("rules"), facts)

    def audit_entries(
        self,
        ticket_id: int | None = None,
        action: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        filters = {
            k: val for k, val in (("ticket_id", ticket_id), ("action", action)) if val is not None
        }
        return self.repo.find("audit_log", filters, newest_first=True, limit=limit, offset=offset)

    def analytics(self) -> dict:
        return analytics.build(
            self.repo.find("tickets"),
            self.repo.find("agents"),
            self.repo.find("approvals"),
            self.repo.find("audit_log"),
            self.repo.find("suggestions"),
        )
