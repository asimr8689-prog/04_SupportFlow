"""Initial schema (frozen copy; add new revisions rather than editing this one).

Revision ID: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(500), nullable=False, unique=True),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("role", sa.String(500), nullable=False),
        sa.Column("team", sa.String(500), nullable=False),
        sa.Column("password_hash", sa.String(500), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role IN ('agent', 'supervisor', 'admin')",
            name="ck_agents_role",
        ),
        sa.CheckConstraint(
            "team IN ('general_support', 'billing', 'technical', 'accounts', "
            "'logistics', 'returns', 'escalations')",
            name="ck_agents_team",
        ),
    )
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(500), nullable=False, unique=True),
        sa.Column("customer_name", sa.String(500), nullable=False),
        sa.Column("customer_email", sa.String(500), nullable=False),
        sa.Column("customer_type", sa.String(500), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("channel", sa.String(500), nullable=False),
        sa.Column("external_id", sa.String(500), nullable=True),
        sa.Column("status", sa.String(500), nullable=False),
        sa.Column("category", sa.String(500), nullable=True),
        sa.Column("priority", sa.String(500), nullable=True),
        sa.Column("urgency", sa.String(500), nullable=True),
        sa.Column("sentiment", sa.String(500), nullable=True),
        sa.Column("team", sa.String(500), nullable=True),
        sa.Column(
            "assignee_id",
            sa.Integer(),
            sa.ForeignKey("agents.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("needs_human", sa.Boolean(), nullable=False),
        sa.Column("escalated", sa.Boolean(), nullable=False),
        sa.Column("team_locked", sa.Boolean(), nullable=False),
        sa.Column("priority_locked", sa.Boolean(), nullable=False),
        sa.Column("category_locked", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "customer_type IN ('standard', 'premium', 'enterprise')",
            name="ck_tickets_customer_type",
        ),
        sa.CheckConstraint(
            "channel IN ('email', 'web', 'chat', 'phone')",
            name="ck_tickets_channel",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'waiting_for_customer', 'resolved', 'closed')",
            name="ck_tickets_status",
        ),
        sa.CheckConstraint(
            "category IN ('billing', 'technical', 'account', 'shipping', 'returns', 'general')",
            name="ck_tickets_category",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')",
            name="ck_tickets_priority",
        ),
        sa.CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="ck_tickets_urgency",
        ),
        sa.CheckConstraint(
            "sentiment IN ('negative', 'neutral', 'positive')",
            name="ck_tickets_sentiment",
        ),
        sa.CheckConstraint(
            "team IN ('general_support', 'billing', 'technical', 'accounts', "
            "'logistics', 'returns', 'escalations')",
            name="ck_tickets_team",
        ),
        sa.UniqueConstraint("channel", "external_id"),
    )
    op.create_index("ix_tickets_customer_email", "tickets", ["customer_email"])
    op.create_index("ix_tickets_status", "tickets", ["status"])
    op.create_index("ix_tickets_category", "tickets", ["category"])
    op.create_index("ix_tickets_priority", "tickets", ["priority"])
    op.create_index("ix_tickets_team", "tickets", ["team"])
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("author_type", sa.String(500), nullable=False),
        sa.Column("author_name", sa.String(500), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("delivery", JSON, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "author_type IN ('customer', 'agent', 'note')",
            name="ck_messages_author_type",
        ),
    )
    op.create_index("ix_messages_ticket_id", "messages", ["ticket_id"])
    op.create_table(
        "analyses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(500), nullable=False),
        sa.Column("result", JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_analyses_ticket_id", "analyses", ["ticket_id"])
    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("category", sa.String(500), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tags", JSON, nullable=False),
        sa.Column("status", sa.String(500), nullable=False),
        sa.Column("created_by", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('billing', 'technical', 'account', 'shipping', 'returns', 'general')",
            name="ck_articles_category",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_articles_status",
        ),
    )
    op.create_table(
        "suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(500), nullable=False),
        sa.Column("generated_body", sa.Text(), nullable=False),
        sa.Column("edited_body", sa.Text(), nullable=True),
        sa.Column("sources", JSON, nullable=False),
        sa.Column("warnings", JSON, nullable=False),
        sa.Column("status", sa.String(500), nullable=False),
        sa.Column("last_message_id", sa.Integer(), nullable=False),
        sa.Column("edited_by", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'sent', 'discarded', 'superseded')",
            name="ck_suggestions_status",
        ),
    )
    op.create_index("ix_suggestions_ticket_id", "suggestions", ["ticket_id"])
    op.create_table(
        "rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(500), nullable=False, unique=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("stop_processing", sa.Boolean(), nullable=False),
        sa.Column("conditions", JSON, nullable=False),
        sa.Column("actions", JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(500), nullable=False),
        sa.Column("status", sa.String(500), nullable=False),
        sa.Column("payload", JSON, nullable=False),
        sa.Column("original_payload", JSON, nullable=False),
        sa.Column(
            "suggestion_id",
            sa.Integer(),
            sa.ForeignKey("suggestions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("requested_by", sa.String(500), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("modified_by", sa.String(500), nullable=True),
        sa.Column("decided_by", sa.String(500), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(500), nullable=True),
        sa.Column("executed_by", sa.String(500), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('send_reply', 'refund', 'cancellation', 'account_change')",
            name="ck_approvals_kind",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'executing', 'executed', "
            "'failed', 'superseded')",
            name="ck_approvals_status",
        ),
    )
    op.create_index("ix_approvals_ticket_id", "approvals", ["ticket_id"])
    op.create_index("ix_approvals_status", "approvals", ["status"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String(500), nullable=False),
        sa.Column("actor_type", sa.String(500), nullable=False),
        sa.Column("action", sa.String(500), nullable=False),
        sa.Column("entity_type", sa.String(500), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("ticket_id", sa.Integer(), nullable=True),
        sa.Column("details", JSON, nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('agent', 'automation', 'system')",
            name="ck_audit_log_actor_type",
        ),
    )
    op.create_index("ix_audit_log_ticket_id", "audit_log", ["ticket_id"])


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("approvals")
    op.drop_table("rules")
    op.drop_table("suggestions")
    op.drop_table("articles")
    op.drop_table("analyses")
    op.drop_table("messages")
    op.drop_table("tickets")
    op.drop_table("agents")
