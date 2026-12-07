"""Configurable routing rules. Rules propose and route; they never send or refund."""

import re

from .constants import (
    APPROVAL_KINDS,
    CATEGORIES,
    CUSTOMER_TYPES,
    PRIORITIES,
    SENSITIVE_KINDS,
    SENTIMENTS,
    TEAMS,
)
from .errors import ValidationError
from .text import normalise

LIST_CONDITIONS = {
    "category": CATEGORIES,
    "priority": PRIORITIES,
    "sentiment": SENTIMENTS,
    "customer_type": CUSTOMER_TYPES,
    "keywords_any": None,
    "intents_any": None,
}
BOOL_CONDITIONS = ("needs_human",)
ACTIONS = ("assign_team", "set_priority", "escalate", "require_human", "propose_approval")


def validate_rule(conditions: dict, actions: dict) -> None:
    errors = []
    if not isinstance(conditions, dict) or not isinstance(actions, dict):
        raise ValidationError("conditions and actions must be objects.")
    if not conditions:
        errors.append("At least one condition is required.")
    for key, value in conditions.items():
        if key in BOOL_CONDITIONS:
            if not isinstance(value, bool):
                errors.append(f"{key} must be true or false.")
        elif key in LIST_CONDITIONS:
            allowed = LIST_CONDITIONS[key]
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(v, str) and v.strip() for v in value)
            ):
                errors.append(f"{key} must be a non-empty list of strings.")
            elif allowed and set(value) - set(allowed):
                errors.append(f"{key} allows only: {', '.join(allowed)}.")
        else:
            errors.append(f"Unknown condition: {key}.")
    if not actions:
        errors.append("At least one action is required.")
    for key, value in actions.items():
        if key not in ACTIONS:
            errors.append(f"Unknown action: {key}.")
        elif key == "assign_team" and value not in TEAMS:
            errors.append(f"assign_team allows only: {', '.join(TEAMS)}.")
        elif key == "set_priority" and value not in PRIORITIES:
            errors.append(f"set_priority allows only: {', '.join(PRIORITIES)}.")
        elif key in ("escalate", "require_human") and value is not True:
            errors.append(f"{key} must be true when present.")
        elif key == "propose_approval" and value not in SENSITIVE_KINDS:
            errors.append(
                f"propose_approval allows only: {', '.join(SENSITIVE_KINDS)} "
                f"(replies are drafted by an agent, not by rules: {APPROVAL_KINDS[0]})."
            )
    if errors:
        raise ValidationError("Invalid rule.", errors)


def matches(conditions: dict, facts: dict) -> bool:
    """All conditions must hold; within a list any value may match."""
    for key, expected in conditions.items():
        if key == "keywords_any":
            text = normalise(facts["text"])
            if not any(
                re.search(rf"(?<!\w){re.escape(normalise(k))}(?!\w)", text) for k in expected
            ):
                return False
        elif key == "intents_any":
            if not set(expected) & set(facts["intents"]):
                return False
        elif key == "needs_human":
            if facts["needs_human"] is not expected:
                return False
        elif facts[key] not in expected:
            return False
    return True


def evaluate(rules: list[dict], facts: dict) -> dict:
    """Return the combined outcome. First team assignment wins; priority only ever rises."""
    outcome = {
        "team": None,
        "priority": facts["priority"],
        "escalate": False,
        "require_human": False,
        "proposals": [],
        "fired": [],
    }
    current = dict(facts)
    for rule in sorted(rules, key=lambda r: (r["position"], r["id"])):
        if not rule["enabled"] or not matches(rule["conditions"], current):
            continue
        actions, applied = rule["actions"], []
        if "assign_team" in actions and outcome["team"] is None:
            outcome["team"] = actions["assign_team"]
            applied.append(f"assign_team={actions['assign_team']}")
        target = actions.get("set_priority")
        if target and PRIORITIES.index(target) > PRIORITIES.index(outcome["priority"]):
            outcome["priority"] = current["priority"] = target
            applied.append(f"set_priority={target}")
        if actions.get("escalate"):
            outcome["escalate"] = True
            applied.append("escalate")
        if actions.get("require_human"):
            outcome["require_human"] = current["needs_human"] = True
            applied.append("require_human")
        kind = actions.get("propose_approval")
        if kind and kind not in [p["kind"] for p in outcome["proposals"]]:
            outcome["proposals"].append({"kind": kind, "rule_id": rule["id"]})
            applied.append(f"propose_approval={kind}")
        outcome["fired"].append({"rule_id": rule["id"], "name": rule["name"], "applied": applied})
        if rule["stop_processing"]:
            break
    return outcome


def _rule(position, name, conditions, actions):
    return {
        "name": name,
        "position": position,
        "enabled": True,
        "stop_processing": False,
        "conditions": conditions,
        "actions": actions,
    }


DEFAULT_RULES = [
    _rule(
        10,
        "Escalate urgent tickets",
        {"priority": ["urgent"]},
        {"escalate": True, "require_human": True, "assign_team": "escalations"},
    ),
    _rule(
        20,
        "Escalate negative high-priority tickets",
        {"sentiment": ["negative"], "priority": ["high", "urgent"]},
        {"escalate": True, "require_human": True},
    ),
    _rule(21, "Review negative sentiment", {"sentiment": ["negative"]}, {"require_human": True}),
    _rule(
        25,
        "Escalation requested",
        {"intents_any": ["escalation_request"]},
        {"escalate": True, "require_human": True},
    ),
    _rule(
        30,
        "Refund needs approval",
        {"intents_any": ["refund_request"]},
        {"require_human": True, "propose_approval": "refund"},
    ),
    _rule(
        31,
        "Cancellation needs approval",
        {"intents_any": ["cancellation_request"]},
        {"require_human": True, "propose_approval": "cancellation"},
    ),
    _rule(
        32,
        "Account change needs approval",
        {"intents_any": ["account_change"]},
        {"require_human": True, "propose_approval": "account_change"},
    ),
    _rule(
        50,
        "Enterprise customers first",
        {"customer_type": ["enterprise"]},
        {"set_priority": "high"},
    ),
    *[
        _rule(100 + i, f"Route {category}", {"category": [category]}, {"assign_team": team})
        for i, (category, team) in enumerate(
            [
                ("billing", "billing"),
                ("technical", "technical"),
                ("account", "accounts"),
                ("shipping", "logistics"),
                ("returns", "returns"),
                ("general", "general_support"),
            ]
        )
    ],
]
