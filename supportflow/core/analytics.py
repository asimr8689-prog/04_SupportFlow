from collections import Counter
from statistics import median

from .constants import (
    ACTIVE_STATUSES,
    APPROVAL_STATUSES,
    CATEGORIES,
    PRIORITIES,
    SENTIMENTS,
    STATUSES,
)


def _counts(rows, key, keys):
    counted = Counter(r[key] or "unanalysed" for r in rows)
    return {**dict.fromkeys(keys, 0), **counted}


def _durations(tickets, field):
    hours = [(t[field] - t["created_at"]).total_seconds() / 3600 for t in tickets if t[field]]
    if not hours:
        return {
            "count": 0,
            "average_hours": None,
            "median_hours": None,
            "min_hours": None,
            "max_hours": None,
        }
    return {
        "count": len(hours),
        "average_hours": round(sum(hours) / len(hours), 2),
        "median_hours": round(median(hours), 2),
        "min_hours": round(min(hours), 2),
        "max_hours": round(max(hours), 2),
    }


def build(tickets, agents, approvals, audit, suggestions) -> dict:
    active = [t for t in tickets if t["status"] in ACTIVE_STATUSES]
    by_agent = Counter(t["assignee_id"] for t in active)
    fired = Counter(a["details"].get("name") for a in audit if a["action"] == "rule.fired")
    actions = Counter(a["action"] for a in audit if a["actor_type"] == "automation")
    return {
        "volume": {
            "total": len(tickets),
            "active": len(active),
            "by_day": dict(
                sorted(Counter(t["created_at"].date().isoformat() for t in tickets).items())
            ),
            "by_channel": dict(Counter(t["channel"] for t in tickets)),
        },
        "category": _counts(tickets, "category", CATEGORIES),
        "priority": _counts(tickets, "priority", PRIORITIES),
        "status": _counts(tickets, "status", STATUSES),
        "sentiment": _counts(tickets, "sentiment", SENTIMENTS),
        "resolution_time": _durations(tickets, "resolved_at"),
        "first_response_time": _durations(tickets, "first_response_at"),
        "workload": {
            "teams": dict(Counter(t["team"] or "unassigned" for t in active)),
            "agents": [
                {
                    "agent_id": a["id"],
                    "name": a["name"],
                    "team": a["team"],
                    "active_tickets": by_agent.get(a["id"], 0),
                }
                for a in agents
                if a["active"]
            ],
            "unassigned_to_agent": by_agent.get(None, 0),
        },
        "automation": {
            "rules_fired": dict(fired),
            "actions": dict(actions),
            "escalated_tickets": sum(t["escalated"] for t in tickets),
            "needs_human": sum(t["needs_human"] for t in active),
        },
        "approvals": _counts(approvals, "status", APPROVAL_STATUSES),
        "suggestions": {
            "total": len(suggestions),
            "edited": sum(s["edited_body"] is not None for s in suggestions),
            "sent": sum(s["status"] == "sent" for s in suggestions),
        },
    }
