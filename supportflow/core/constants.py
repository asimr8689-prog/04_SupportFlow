STATUSES = ("open", "in_progress", "waiting_for_customer", "resolved", "closed")
STATUS_LABELS = {
    "open": "Open",
    "in_progress": "In Progress",
    "waiting_for_customer": "Waiting for Customer",
    "resolved": "Resolved",
    "closed": "Closed",
}
ACTIVE_STATUSES = ("open", "in_progress", "waiting_for_customer")
TRANSITIONS = {
    "open": ("in_progress", "waiting_for_customer", "resolved", "closed"),
    "in_progress": ("open", "waiting_for_customer", "resolved", "closed"),
    "waiting_for_customer": ("open", "in_progress", "resolved", "closed"),
    "resolved": ("open", "in_progress", "closed"),
    "closed": ("open",),
}
CATEGORIES = ("billing", "technical", "account", "shipping", "returns", "general")
PRIORITIES = ("low", "medium", "high", "urgent")
URGENCIES = ("low", "medium", "high", "critical")
SENTIMENTS = ("negative", "neutral", "positive")
CUSTOMER_TYPES = ("standard", "premium", "enterprise")
CHANNELS = ("email", "web", "chat", "phone")
TEAMS = (
    "general_support",
    "billing",
    "technical",
    "accounts",
    "logistics",
    "returns",
    "escalations",
)
CATEGORY_TEAM = {
    "billing": "billing",
    "technical": "technical",
    "account": "accounts",
    "shipping": "logistics",
    "returns": "returns",
    "general": "general_support",
}
ROLES = ("agent", "supervisor", "admin")
ROLE_RANK = {"agent": 1, "supervisor": 2, "admin": 3}
APPROVAL_KINDS = ("send_reply", "refund", "cancellation", "account_change")
SENSITIVE_KINDS = ("refund", "cancellation", "account_change")
APPROVAL_STATUSES = (
    "pending",
    "approved",
    "rejected",
    "executing",
    "executed",
    "failed",
    "superseded",
)
ARTICLE_STATUSES = ("draft", "published", "archived")
SUGGESTION_STATUSES = ("draft", "submitted", "sent", "discarded", "superseded")
