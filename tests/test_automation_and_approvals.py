import pytest
from conftest import AGENT, BOSS

from supportflow.core.errors import (
    ConflictError,
    PermissionDenied,
    SupportFlowError,
    ValidationError,
)
from supportflow.core.rules import evaluate, validate_rule
from supportflow.core.service import AUTOMATION


def rule(rule_id, position, conditions, actions, stop=False):
    return {
        "id": rule_id,
        "name": f"r{rule_id}",
        "position": position,
        "enabled": True,
        "stop_processing": stop,
        "conditions": conditions,
        "actions": actions,
    }


FACTS = {
    "category": "billing",
    "priority": "medium",
    "sentiment": "neutral",
    "customer_type": "premium",
    "intents": [],
    "needs_human": False,
    "text": "my invoice is wrong",
}


def test_rule_order_priority_and_stop():
    outcome = evaluate(
        [
            rule(2, 20, {"priority": ["high"]}, {"assign_team": "escalations"}),
            rule(
                1,
                10,
                {"keywords_any": ["invoice"], "customer_type": ["premium"]},
                {"set_priority": "high"},
            ),
            rule(3, 30, {"category": ["billing"]}, {"assign_team": "billing"}, stop=True),
            rule(4, 40, {"category": ["billing"]}, {"escalate": True}),
        ],
        FACTS,
    )
    assert (outcome["priority"], outcome["team"], outcome["escalate"]) == (
        "high",
        "escalations",
        False,
    )
    assert (
        evaluate([rule(1, 1, {"keywords_any": ["voice"]}, {"escalate": True})], FACTS)["fired"]
        == []
    )


@pytest.mark.parametrize(
    "conditions,actions",
    [
        ({}, {"escalate": True}),
        ({"category": ["x"]}, {"escalate": True}),
        ({"category": ["billing"]}, {"send_reply": True}),
        ({"category": ["billing"]}, {"propose_approval": "send_reply"}),
    ],
)
def test_invalid_rules(conditions, actions):
    with pytest.raises(ValidationError):
        validate_rule(conditions, actions)


def test_routing_escalation_and_idempotent_audit(service, make):
    ticket = make("Account hacked", "Urgent: my account was hacked, I want a refund")
    assert ticket["team"] == "escalations" and ticket["escalated"] and ticket["needs_human"]
    count = len(service.audit_entries(ticket["id"], limit=200))
    approvals = service.list_approvals(ticket_id=ticket["id"])
    service.analyse_ticket(ticket["id"], AGENT)
    assert len(service.list_approvals(ticket_id=ticket["id"])) == len(approvals)
    added = service.audit_entries(ticket["id"], limit=200)[:-count]
    assert {a["action"] for a in added} == {"analysis.requested", "ticket.analysed"}
    actions = {a["action"] for a in service.audit_entries(ticket["id"], limit=200)}
    assert {"escalation.raised", "routing.team_assigned", "rule.fired"} <= actions
    assert len(service.audit_entries(ticket["id"], "escalation.raised")) == 1


def test_custom_rule_by_keyword_and_permissions(service, make):
    data = {
        "name": "VIP gadget",
        "position": 1,
        "conditions": {"keywords_any": ["gizmo"]},
        "actions": {"assign_team": "technical"},
    }
    with pytest.raises(PermissionDenied):
        service.create_rule(data, AGENT)
    created = service.create_rule(data, BOSS)
    assert make("Gizmo", "My gizmo invoice")["team"] == "technical"
    service.update_rule(created["id"], {"enabled": False}, BOSS)
    assert make("Gizmo", "My gizmo invoice")["team"] == "billing"


def refund_approval(service, make):
    ticket = make("Refund please", "I want a refund for order ORD-90001")
    (approval,) = service.list_approvals(ticket_id=ticket["id"])
    assert approval["kind"] == "refund" and approval["requested_by"] == "rules-engine"
    return ticket, approval


def test_refund_requires_supervisor_amount_and_explicit_execution(service, make):
    ticket, approval = refund_approval(service, make)
    with pytest.raises(PermissionDenied):
        service.decide_approval(approval["id"], True, AGENT)
    with pytest.raises(PermissionDenied):
        service.decide_approval(approval["id"], True, AUTOMATION)
    with pytest.raises(ValidationError):
        service.decide_approval(approval["id"], True, BOSS)  # no amount yet
    approved = service.decide_approval(
        approval["id"], True, BOSS, "ok", {"amount": 25, "currency": "USD", "order_id": "ORD-90001"}
    )
    assert approved["decided_by"] == BOSS.name and approved["decided_at"]
    assert approved["modified_by"] == BOSS.name
    assert approved["original_payload"] != approved["payload"]
    with pytest.raises(ValidationError):
        service.execute_approval(approval["id"], BOSS)
    done = service.execute_approval(approval["id"], BOSS, "Refunded in billing console")
    assert done["status"] == "executed" and done["executed_by"] == BOSS.name
    with pytest.raises(ConflictError):
        service.execute_approval(approval["id"], BOSS, "again")
    actions = [a["action"] for a in service.audit_entries(ticket["id"])]
    for name in (
        "approval.requested",
        "approval.modified",
        "approval.approved",
        "approval.executed",
    ):
        assert name in actions


def test_rejection_is_final(service, make):
    _, approval = refund_approval(service, make)
    assert service.decide_approval(approval["id"], False, BOSS, "no")["status"] == "rejected"
    with pytest.raises(ConflictError):
        service.decide_approval(approval["id"], True, BOSS)
    with pytest.raises(ConflictError):
        service.execute_approval(approval["id"], BOSS, "x")


def test_cannot_approve_own_sensitive_request(service, make):
    ticket = make()
    approval = service.request_approval(
        ticket["id"], "account_change", {"change": "new email"}, BOSS
    )
    with pytest.raises(PermissionDenied):
        service.decide_approval(approval["id"], True, BOSS)


@pytest.mark.parametrize("amount", [-1, 0, True, float("inf"), "10"])
def test_bad_amounts(service, make, amount):
    with pytest.raises(ValidationError):
        service.request_approval(make()["id"], "refund", {"amount": amount}, AGENT)


def approved_reply(service, make):
    ticket = make()
    approval = service.request_approval(ticket["id"], "send_reply", {"body": "Hello"}, AGENT)
    assert service.get_ticket(ticket["id"])["first_response_at"] is None
    service.decide_approval(approval["id"], True, AGENT)
    return ticket, approval


def test_reply_only_goes_out_on_execute(service, make):
    ticket, approval = approved_reply(service, make)
    outbox = service.channels[ticket["channel"]].outbox
    assert outbox == []
    service.execute_approval(approval["id"], AGENT)
    current = service.get_ticket(ticket["id"])
    assert len(outbox) == 1 and current["status"] == "waiting_for_customer"
    assert current["messages"][-1]["delivery"]["simulated"] is True
    assert current["first_response_at"]


@pytest.mark.parametrize("event", ["message", "resolve"])
def test_stale_reply_cannot_be_sent(service, make, event):
    ticket, approval = approved_reply(service, make)
    if event == "message":
        service.add_message(ticket["id"], "customer", "Actually never mind", AGENT)
    else:
        service.update_ticket(ticket["id"], {"status": "resolved"}, AGENT)
    with pytest.raises(ConflictError):
        service.execute_approval(approval["id"], AGENT)


def test_delivery_failure_is_recorded(service, make, monkeypatch):
    ticket, approval = approved_reply(service, make)
    monkeypatch.setattr(
        service.channels[ticket["channel"]],
        "send",
        lambda *a: (_ for _ in ()).throw(OSError("down")),
    )
    with pytest.raises(SupportFlowError):
        service.execute_approval(approval["id"], AGENT)
    assert service.list_approvals(ticket_id=ticket["id"])[0]["status"] == "failed"
    assert service.audit_entries(ticket["id"], "approval.failed")


def test_audit_never_contains_message_text(service, make, caplog):
    caplog.set_level("INFO", logger="supportflow")
    ticket = make("Private subject", "VERYPRIVATE details, refund please")
    service.add_message(ticket["id"], "note", "VERYPRIVATE note", AGENT)
    assert "VERYPRIVATE" not in str(service.audit_entries(limit=200))
    assert "VERYPRIVATE" not in caplog.text


def test_analytics(service, make, clock):
    first = make("Refund please", "I want a refund")
    make("App crash", "The app shows an error")
    clock.advance(hours=4)
    service.update_ticket(first["id"], {"status": "resolved"}, AGENT)
    data = service.analytics()
    assert data["volume"]["total"] == 2 and data["volume"]["active"] == 1
    assert data["category"]["billing"] == 1 and data["status"]["resolved"] == 1
    assert data["resolution_time"]["average_hours"] == 4.0
    assert data["first_response_time"]["average_hours"] is None
    assert data["workload"]["teams"] == {"technical": 1}
    assert data["approvals"]["pending"] == 1 and data["automation"]["actions"]
