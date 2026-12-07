from .analysis import extract_entities
from .text import cosine


def find_related(ticket: dict, others: list[dict], limit: int = 5) -> list[dict]:
    """Rank possible duplicates (same customer) and related tickets. Suggestions only."""
    mine = f"{ticket['subject']} {ticket['description']}"
    my_orders = set(extract_entities(mine)["order_ids"])
    found = []
    for other in others:
        if other["id"] == ticket["id"]:
            continue
        theirs = f"{other['subject']} {other['description']}"
        similarity = cosine(mine, theirs)
        shared = sorted(my_orders & set(extract_entities(theirs)["order_ids"]))
        same = other["customer_email"] == ticket["customer_email"]
        active = other["status"] not in ("resolved", "closed")
        if same and active and (similarity >= 0.6 or (shared and similarity >= 0.35)):
            kind = "likely_duplicate"
        elif shared or similarity >= 0.45 or (same and similarity >= 0.25):
            kind = "related"
        else:
            continue
        reasons = [f"Text similarity {similarity:.2f}."]
        if same:
            reasons.append("Same customer.")
        if shared:
            reasons.append(f"Shared order: {', '.join(shared)}.")
        found.append(
            {
                "ticket_id": other["id"],
                "reference": other["reference"],
                "subject": other["subject"],
                "status": other["status"],
                "relation": kind,
                "similarity": round(similarity, 2),
                "reasons": reasons,
            }
        )
    found.sort(
        key=lambda r: (r["relation"] != "likely_duplicate", -r["similarity"], r["ticket_id"])
    )
    return found[:limit]
