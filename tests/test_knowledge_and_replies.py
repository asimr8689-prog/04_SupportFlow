import pytest
from conftest import AGENT, BOSS

from supportflow.core.errors import ConflictError, PermissionDenied, ValidationError
from supportflow.core.providers import OpenAICompatibleProvider, review_reply


def test_search_ranks_relevant_article(service):
    results = service.search_articles("my password is locked")
    assert results[0]["title"] == "Resetting your password"
    assert results[0]["source"] == "knowledge_base" and results[0]["matched_terms"]
    assert service.search_articles("zzzz qqqq") == []


def test_drafts_are_not_searchable_and_publishing_needs_supervisor(service):
    article = service.create_article({"title": "Gizmo", "body": "Quasar gizmo steps"}, AGENT)
    assert service.search_articles("quasar") == []
    with pytest.raises(PermissionDenied):
        service.update_article(article["id"], {"status": "published"}, AGENT)
    service.update_article(article["id"], {"status": "published"}, BOSS)
    assert service.search_articles("quasar")[0]["article_id"] == article["id"]
    with pytest.raises(PermissionDenied):
        service.update_article(article["id"], {"body": "changed"}, AGENT)


def test_suggestion_uses_knowledge_and_is_never_sent(service, make):
    ticket = make("SmartHub keeps disconnecting", "My SmartHub will not connect after firmware")
    suggestion = service.create_suggestion(ticket["id"], AGENT)
    assert suggestion["sources"][0]["title"] == "SmartHub keeps disconnecting"
    assert suggestion["sources"][0]["excerpt"] in suggestion["body"]
    assert suggestion["ai_generated"] and suggestion["auto_send"] is False
    assert all(not channel.outbox for channel in service.channels.values())
    assert len(service.get_ticket(ticket["id"])["messages"]) == 1


def test_internal_notes_never_reach_drafts(service, make):
    ticket = make()
    service.add_message(ticket["id"], "note", "SECRETNOTE do not share", AGENT)
    assert "SECRETNOTE" not in service.create_suggestion(ticket["id"], AGENT)["body"]


def test_no_article_gives_placeholder_that_blocks_submission(service, make):
    ticket = make("Zorb", "Zorb qux flim")
    suggestion = service.create_suggestion(ticket["id"], AGENT)
    assert suggestion["sources"] == [] and suggestion["warnings"]
    with pytest.raises(ValidationError):
        service.submit_suggestion(suggestion["id"], AGENT)
    edited = service.edit_suggestion(suggestion["id"], "Here is the answer.", AGENT)
    assert edited["body"] == "Here is the answer." and edited["generated_body"] != edited["body"]
    assert service.submit_suggestion(suggestion["id"], AGENT)["status"] == "pending"
    with pytest.raises(ConflictError):
        service.edit_suggestion(suggestion["id"], "late", AGENT)


def test_history_changes_follow_up_wording(service, make):
    ticket = make()
    first = service.create_suggestion(ticket["id"], AGENT)
    service.edit_suggestion(first["id"], "We open at nine.", AGENT)
    approval = service.submit_suggestion(first["id"], AGENT)
    service.decide_approval(approval["id"], True, AGENT)
    service.execute_approval(approval["id"], AGENT)
    service.add_message(ticket["id"], "customer", "And on weekends?", AGENT)
    assert "getting back to us" in service.create_suggestion(ticket["id"], AGENT)["body"]


def test_commitment_warnings():
    assert review_reply("We have refunded you and guarantee it.")
    assert review_reply("We will review your request.") == []


def context():
    return {
        "ticket": {"customer_name": "Priya Shah", "subject": "Help Priya"},
        "analysis": {
            "sentiment": {"value": "neutral"},
            "intents": [],
            "entities": {"order_ids": []},
            "category": {"value": "general"},
        },
        "conversation": [{"author_type": "customer", "body": "I am Priya, p@example.com"}],
        "sources": [],
        "signature": "Team",
        "has_agent_reply": False,
    }


def test_external_provider_redacts_and_falls_back():
    seen = {}

    def good(url, headers, payload):
        seen["payload"] = str(payload)
        return {"choices": [{"message": {"content": "Draft"}}]}

    provider = OpenAICompatibleProvider("k", "m", "https://llm.example/v1", transport=good)
    assert provider.draft_reply(context())["body"] == "Draft"
    assert "p@example.com" not in seen["payload"] and "Priya" not in seen["payload"]

    def bad(*args):
        raise OSError("offline")

    fallback = OpenAICompatibleProvider("k", "m", "https://llm.example/v1", transport=bad)
    result = fallback.draft_reply(context())
    assert result["provider"] == "mock-deterministic" and result["warnings"]
    with pytest.raises(ValueError):
        OpenAICompatibleProvider("k", "m", "http://insecure")
