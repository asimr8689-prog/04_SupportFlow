import pytest
from conftest import AGENT, BOSS

from supportflow.core.errors import ConflictError, NotFoundError, PermissionDenied, ValidationError


def test_create_stores_customer_conversation_and_timestamps(service, make, clock):
    ticket = make(channel="email")
    assert ticket["reference"].startswith("SF-")
    assert ticket["status_label"] == "Open"
    assert ticket["created_at"] == clock.now
    assert [m["author_type"] for m in ticket["messages"]] == ["customer"]


@pytest.mark.parametrize(
    "override",
    [
        {"subject": "  "},
        {"customer_email": "nope"},
        {"channel": "fax"},
        {"description": "x" * 10001},
        {"customer_type": "gold"},
    ],
)
def test_creation_validation(service, make, override):
    with pytest.raises(ValidationError):
        make(**override)
    assert service.list_tickets()["total"] == 0


def test_card_numbers_and_passwords_are_masked_before_storage(service, make):
    ticket = make(description="Card 4111 1111 1111 1111 was charged. My password is hunter2x")
    stored = ticket["description"] + ticket["messages"][0]["body"]
    assert "4111 1111" not in stored and "hunter2x" not in stored
    assert "[card ending 1111]" in stored


def test_status_workflow_and_timestamps(service, make, clock):
    ticket = make()
    clock.advance(hours=3)
    resolved = service.update_ticket(ticket["id"], {"status": "resolved"}, AGENT)
    assert resolved["resolved_at"] == clock.now
    closed = service.update_ticket(ticket["id"], {"status": "closed"}, AGENT)
    assert closed["closed_at"]
    with pytest.raises(ConflictError):
        service.update_ticket(ticket["id"], {"status": "resolved"}, AGENT)
    reopened = service.update_ticket(ticket["id"], {"status": "open"}, AGENT)
    assert reopened["resolved_at"] is None and reopened["closed_at"] is None


def test_customer_reply_reopens_and_agents_cannot_post_public_replies(service, make):
    ticket = make()
    service.update_ticket(ticket["id"], {"status": "resolved"}, AGENT)
    service.add_message(ticket["id"], "customer", "It happened again", AGENT)
    assert service.get_ticket(ticket["id"])["status"] == "open"
    with pytest.raises(ValidationError):
        service.add_message(ticket["id"], "agent", "Sent without approval", AGENT)


def test_search_and_filters(service, make):
    first = make("Invoice problem", "I was charged twice")
    make("App crash", "The app shows an error")
    service.add_message(first["id"], "note", "Spoke about zebra reference", AGENT)
    assert service.list_tickets(q="zebra")["items"][0]["id"] == first["id"]
    assert service.list_tickets({"category": "technical"})["total"] == 1
    page = service.list_tickets(limit=1, offset=1)
    assert page["total"] == 2 and page["items"][0]["id"] == first["id"]


def test_manual_overrides_survive_reanalysis(service, make):
    ticket = make("App crash", "The app shows an error")
    service.update_ticket(
        ticket["id"], {"team": "returns", "priority": "low", "category": "general"}, AGENT
    )
    service.add_message(ticket["id"], "customer", "This is urgent, production is down!", AGENT)
    current = service.get_ticket(ticket["id"])
    assert (current["team"], current["priority"], current["category"]) == (
        "returns",
        "low",
        "general",
    )
    assert current["escalated"]
    with pytest.raises(PermissionDenied):
        service.update_ticket(ticket["id"], {"escalated": False}, AGENT)
    assert not service.update_ticket(ticket["id"], {"escalated": False}, BOSS)["escalated"]


def test_duplicates_and_related(service, make):
    first = make("Charged twice for order ORD-55501", "I was charged twice for order ORD-55501.")
    second = make("Double charge ORD-55501", "I was charged twice for order ORD-55501 today.")
    assert second["possible_duplicates"][0]["ticket_id"] == first["id"]
    other = make("Password help", "I cannot log in", customer_email="else@example.com")
    assert other["possible_duplicates"] == []
    assert service.related_tickets(other["id"]) == []


def test_ingest_is_idempotent(service):
    payload = {
        "external_id": "m-1",
        "customer_name": "A",
        "customer_email": "a@example.com",
        "subject": "Hello",
        "message": "A question",
    }
    first = service.ingest("email", payload, AGENT)
    second = service.ingest("email", payload, AGENT)
    assert first["created"] and not second["created"]
    assert service.list_tickets()["total"] == 1


def test_missing_ticket(service):
    with pytest.raises(NotFoundError):
        service.get_ticket(99)


def test_failed_operation_rolls_back(service, make, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("provider failed")

    monkeypatch.setattr(service.provider, "analyse", boom)
    with pytest.raises(RuntimeError):
        make()
    assert service.list_tickets()["total"] == 0
    assert not service.audit_entries(action="ticket.created")
