import pytest

from supportflow.core.analysis import analyse_ticket
from supportflow.core.privacy import mask_sensitive, redact


@pytest.mark.parametrize(
    "subject,body,category",
    [
        ("Charged twice", "My credit card was charged twice on this invoice", "billing"),
        ("App crashes", "The app crashes with an error after the update", "technical"),
        ("Locked out", "I cannot log in and need a password reset", "account"),
        ("Where is my parcel", "Tracking has not moved and delivery is late", "shipping"),
        ("Damaged item", "I want to return a defective product for a replacement", "returns"),
        ("Opening hours", "I have a question about your opening hours", "general"),
    ],
)
def test_categories_with_reasons(subject, body, category):
    result = analyse_ticket(subject, [body])["category"]
    assert result["value"] == category
    assert 0 < result["confidence"] <= 1 and result["reasons"]


def test_urgent_negative_refund_with_entities():
    result = analyse_ticket(
        "Charged twice",
        ["This is unacceptable! I want a refund of $59.99 for order ORD-10482 immediately."],
    )
    assert result["sentiment"]["value"] == "negative"
    assert result["priority"]["value"] in ("high", "urgent")
    assert result["flags"]["refund"] and result["needs_human"]
    assert result["entities"]["order_ids"] == ["ORD-10482"]
    assert result["entities"]["amounts"] == ["$59.99"]
    assert "ORD-10482" in result["summary"]


def test_positive_and_calm_ticket():
    result = analyse_ticket("Great service", ["Thank you, your team was excellent and helpful."])
    assert result["sentiment"]["value"] == "positive"
    assert result["priority"]["value"] == "low" and not result["needs_human"]


def test_negation_is_respected():
    result = analyse_ticket("Delivery", ["I do not want a refund, I am not angry."])
    assert not result["flags"]["refund"]
    assert result["sentiment"]["value"] != "negative"


def test_escalation_cancellation_and_security():
    result = analyse_ticket(
        "Help", ["My account was hacked. Cancel my plan and let me speak to a manager."]
    )
    assert result["flags"]["cancellation"] and result["flags"]["escalation"]
    assert "security" in result["risks"] and result["urgency"]["value"] in ("high", "critical")


def test_password_reset_email_is_not_an_account_change():
    names = [
        i["intent"]
        for i in analyse_ticket("Login", ["The password reset email never arrives."])["intents"]
    ]
    assert "account_change" not in names


def test_deterministic_and_customer_type():
    args = ("Question", ["How do I update my plan?"])
    assert analyse_ticket(*args) == analyse_ticket(*args)
    assert analyse_ticket(*args, "enterprise")["priority"]["value"] == "medium"


def test_redaction():
    text = "mail a@b.com phone +44 20 7946 0958 order ORD-10482"
    assert redact(text) == "mail [email] phone [phone] order ORD-10482"
    assert mask_sensitive("ref 1234567890123") == "ref 1234567890123"  # fails Luhn
