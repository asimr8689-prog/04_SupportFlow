from collections.abc import Callable
from dataclasses import dataclass

from ..core import constants as c
from . import schemas as s


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    handler: Callable
    summary: str
    tag: str
    body: type | None = None
    query: type | None = None
    role: str | None = "agent"  # None means public
    status: int = 200


def _changes(model, nullable: tuple[str, ...] = ()) -> dict:
    """Fields the client actually sent. Explicit null is only meaningful for `nullable`."""
    return {
        k: v
        for k, v in model.model_dump(exclude_unset=True).items()
        if v is not None or k in nullable
    }


def meta(x):
    return {
        "statuses": c.STATUS_LABELS,
        "transitions": c.TRANSITIONS,
        "categories": c.CATEGORIES,
        "priorities": c.PRIORITIES,
        "sentiments": c.SENTIMENTS,
        "teams": c.TEAMS,
        "channels": c.CHANNELS,
        "customer_types": c.CUSTOMER_TYPES,
        "approval_kinds": c.APPROVAL_KINDS,
        "ai_provider": x.service.provider.name,
        "channels_simulated": {k: a.simulated for k, a in x.service.channels.items()},
    }


def list_tickets(x):
    filters = x.query.model_dump(exclude={"q", "limit", "offset"})
    return x.service.list_tickets(filters, x.query.q, x.query.limit, x.query.offset)


R = Route
ID = "{id}"
ROUTES: tuple[Route, ...] = (
    R("GET", "/health", lambda x: {"status": "ok"}, "Liveness", "system", role=None),
    R(
        "POST",
        "/api/auth/login",
        lambda x: x.auth.login(x.body.email, x.body.password),
        "Obtain a bearer token",
        "auth",
        body=s.Login,
        role=None,
    ),
    R("GET", "/api/auth/me", lambda x: x.agent, "Current agent", "auth"),
    R("GET", "/api/meta", meta, "Enumerations and runtime mode", "system"),
    R("GET", "/api/agents", lambda x: x.service.list_agents(), "List agents", "agents"),
    R(
        "POST",
        "/api/agents",
        lambda x: x.service.create_agent(x.body.model_dump(), x.actor),
        "Create agent",
        "agents",
        body=s.AgentCreate,
        role="admin",
        status=201,
    ),
    R(
        "PATCH",
        f"/api/agents/{ID}",
        lambda x: x.service.set_agent_active(x.id, x.body.active, x.actor),
        "Activate or deactivate agent",
        "agents",
        body=s.AgentUpdate,
        role="admin",
    ),
    R(
        "GET",
        "/api/tickets",
        list_tickets,
        "List and search tickets",
        "tickets",
        query=s.TicketQuery,
    ),
    R(
        "POST",
        "/api/tickets",
        lambda x: x.service.create_ticket(x.body.model_dump(), x.actor),
        "Create ticket (analyses and routes it)",
        "tickets",
        body=s.TicketCreate,
        status=201,
    ),
    R(
        "POST",
        "/api/channels/web/ingest",
        lambda x: x.service.ingest("web", x.body.model_dump(), x.actor),
        "Idempotent inbound web ticket",
        "channels",
        body=s.Inbound,
    ),
    R(
        "POST",
        "/api/channels/email/ingest",
        lambda x: x.service.ingest("email", x.body.model_dump(), x.actor),
        "Idempotent inbound email ticket",
        "channels",
        body=s.Inbound,
    ),
    R(
        "POST",
        "/api/channels/chat/ingest",
        lambda x: x.service.ingest("chat", x.body.model_dump(), x.actor),
        "Idempotent inbound chat ticket",
        "channels",
        body=s.Inbound,
    ),
    R(
        "GET",
        f"/api/tickets/{ID}",
        lambda x: x.service.get_ticket(x.id),
        "Ticket with conversation and latest analysis",
        "tickets",
    ),
    R(
        "PATCH",
        f"/api/tickets/{ID}",
        lambda x: x.service.update_ticket(x.id, _changes(x.body, ("assignee_id",)), x.actor),
        "Update ticket",
        "tickets",
        body=s.TicketUpdate,
    ),
    R(
        "POST",
        f"/api/tickets/{ID}/messages",
        lambda x: x.service.add_message(x.id, x.body.author_type, x.body.body, x.actor),
        "Add customer message or internal note",
        "tickets",
        body=s.MessageCreate,
        status=201,
    ),
    R(
        "GET",
        f"/api/tickets/{ID}/related",
        lambda x: x.service.related_tickets(x.id),
        "Possible duplicates and related tickets",
        "tickets",
    ),
    R(
        "POST",
        f"/api/tickets/{ID}/analyse",
        lambda x: x.service.analyse_ticket(x.id, x.actor),
        "Re-analyse and re-route",
        "analysis",
    ),
    R(
        "GET",
        f"/api/tickets/{ID}/knowledge",
        lambda x: x.service.knowledge_for_ticket(x.id),
        "Retrieved articles for a ticket",
        "knowledge",
    ),
    R(
        "GET",
        f"/api/tickets/{ID}/suggestions",
        lambda x: x.service.list_suggestions(x.id),
        "List suggested replies",
        "suggestions",
    ),
    R(
        "POST",
        f"/api/tickets/{ID}/suggestions",
        lambda x: x.service.create_suggestion(x.id, x.actor),
        "Draft a suggested reply",
        "suggestions",
        status=201,
    ),
    R(
        "PATCH",
        f"/api/suggestions/{ID}",
        lambda x: x.service.edit_suggestion(x.id, x.body.body, x.actor),
        "Edit a draft",
        "suggestions",
        body=s.BodyEdit,
    ),
    R(
        "POST",
        f"/api/suggestions/{ID}/discard",
        lambda x: x.service.discard_suggestion(x.id, x.actor),
        "Discard a draft",
        "suggestions",
    ),
    R(
        "POST",
        f"/api/suggestions/{ID}/submit",
        lambda x: x.service.submit_suggestion(x.id, x.actor),
        "Submit a draft for approval",
        "suggestions",
        status=201,
    ),
    R(
        "GET",
        "/api/approvals",
        lambda x: x.service.list_approvals(x.query.status, x.query.ticket_id),
        "List approvals",
        "approvals",
        query=s.ApprovalQuery,
    ),
    R(
        "POST",
        f"/api/tickets/{ID}/approvals",
        lambda x: x.service.request_approval(x.id, x.body.kind, x.body.payload, x.actor),
        "Request an action",
        "approvals",
        body=s.ApprovalCreate,
        status=201,
    ),
    R(
        "PATCH",
        f"/api/approvals/{ID}",
        lambda x: x.service.modify_approval(x.id, x.body.payload, x.actor),
        "Modify a pending action",
        "approvals",
        body=s.ApprovalModify,
    ),
    R(
        "POST",
        f"/api/approvals/{ID}/approve",
        lambda x: x.service.decide_approval(x.id, True, x.actor, x.body.note, x.body.payload),
        "Approve (optionally with changes)",
        "approvals",
        body=s.Approve,
    ),
    R(
        "POST",
        f"/api/approvals/{ID}/reject",
        lambda x: x.service.decide_approval(x.id, False, x.actor, x.body.note),
        "Reject",
        "approvals",
        body=s.Reject,
    ),
    R(
        "POST",
        f"/api/approvals/{ID}/execute",
        lambda x: x.service.execute_approval(x.id, x.actor, x.body.completion_note),
        "Send an approved reply, or record a completed action",
        "approvals",
        body=s.Execute,
    ),
    R(
        "GET",
        "/api/knowledge",
        lambda x: x.service.list_articles(x.query.category, x.query.status),
        "List articles",
        "knowledge",
        query=s.ArticleQuery,
    ),
    R(
        "POST",
        "/api/knowledge",
        lambda x: x.service.create_article(x.body.model_dump(), x.actor),
        "Create article",
        "knowledge",
        body=s.ArticleCreate,
        status=201,
    ),
    R(
        "GET",
        "/api/knowledge/search",
        lambda x: x.service.search_articles(x.query.q, x.query.category, x.query.limit),
        "Search published articles",
        "knowledge",
        query=s.SearchQuery,
    ),
    R(
        "GET",
        f"/api/knowledge/{ID}",
        lambda x: x.service.get_article(x.id),
        "Get article",
        "knowledge",
    ),
    R(
        "PATCH",
        f"/api/knowledge/{ID}",
        lambda x: x.service.update_article(x.id, _changes(x.body), x.actor),
        "Edit article",
        "knowledge",
        body=s.ArticleUpdate,
    ),
    R("GET", "/api/rules", lambda x: x.service.list_rules(), "List rules", "automation"),
    R(
        "POST",
        "/api/rules",
        lambda x: x.service.create_rule(x.body.model_dump(), x.actor),
        "Create rule",
        "automation",
        body=s.RuleCreate,
        role="supervisor",
        status=201,
    ),
    R(
        "PATCH",
        f"/api/rules/{ID}",
        lambda x: x.service.update_rule(x.id, _changes(x.body), x.actor),
        "Edit or disable rule",
        "automation",
        body=s.RuleUpdate,
        role="supervisor",
    ),
    R(
        "GET",
        f"/api/tickets/{ID}/rules-preview",
        lambda x: x.service.preview_rules(x.id),
        "Dry-run rules against a ticket",
        "automation",
    ),
    R(
        "GET",
        "/api/audit",
        lambda x: x.service.audit_entries(**x.query.model_dump()),
        "Audit log",
        "audit",
        query=s.AuditQuery,
    ),
    R("GET", "/api/analytics", lambda x: x.service.analytics(), "Support analytics", "analytics"),
)
