"""Single description of the relational schema, shared by the SQLite and SQLAlchemy backends."""

from dataclasses import dataclass

from . import constants as c


@dataclass(frozen=True)
class Column:
    name: str
    type: str  # str | text | int | bool | json | datetime
    nullable: bool = False
    unique: bool = False
    references: str | None = None
    choices: tuple[str, ...] | None = None
    index: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]  # an integer primary key "id" is implicit
    unique_together: tuple[tuple[str, ...], ...] = ()

    def column(self, name: str) -> Column:
        return next(col for col in self.columns if col.name == name)


C = Column
TABLES: dict[str, Table] = {
    t.name: t
    for t in (
        Table(
            "agents",
            (
                C("email", "str", unique=True),
                C("name", "str"),
                C("role", "str", choices=c.ROLES),
                C("team", "str", choices=c.TEAMS),
                C("password_hash", "str"),
                C("active", "bool"),
                C("created_at", "datetime"),
            ),
        ),
        Table(
            "tickets",
            (
                C("reference", "str", unique=True),
                C("customer_name", "str"),
                C("customer_email", "str", index=True),
                C("customer_type", "str", choices=c.CUSTOMER_TYPES),
                C("subject", "str"),
                C("description", "text"),
                C("channel", "str", choices=c.CHANNELS),
                C("external_id", "str", nullable=True),
                C("status", "str", choices=c.STATUSES, index=True),
                C("category", "str", nullable=True, choices=c.CATEGORIES, index=True),
                C("priority", "str", nullable=True, choices=c.PRIORITIES, index=True),
                C("urgency", "str", nullable=True, choices=c.URGENCIES),
                C("sentiment", "str", nullable=True, choices=c.SENTIMENTS),
                C("team", "str", nullable=True, choices=c.TEAMS, index=True),
                C("assignee_id", "int", nullable=True, references="agents"),
                C("needs_human", "bool"),
                C("escalated", "bool"),
                C("team_locked", "bool"),
                C("priority_locked", "bool"),
                C("category_locked", "bool"),
                C("created_at", "datetime"),
                C("updated_at", "datetime"),
                C("first_response_at", "datetime", nullable=True),
                C("resolved_at", "datetime", nullable=True),
                C("closed_at", "datetime", nullable=True),
            ),
            unique_together=(("channel", "external_id"),),
        ),
        Table(
            "messages",
            (
                C("ticket_id", "int", references="tickets", index=True),
                C("author_type", "str", choices=("customer", "agent", "note")),
                C("author_name", "str"),
                C("body", "text"),
                C("delivery", "json", nullable=True),
                C("created_at", "datetime"),
            ),
        ),
        Table(
            "analyses",
            (
                C("ticket_id", "int", references="tickets", index=True),
                C("provider", "str"),
                C("result", "json"),
                C("created_at", "datetime"),
            ),
        ),
        Table(
            "articles",
            (
                C("title", "str"),
                C("category", "str", choices=c.CATEGORIES),
                C("body", "text"),
                C("tags", "json"),
                C("status", "str", choices=c.ARTICLE_STATUSES),
                C("created_by", "str"),
                C("created_at", "datetime"),
                C("updated_at", "datetime"),
            ),
        ),
        Table(
            "suggestions",
            (
                C("ticket_id", "int", references="tickets", index=True),
                C("provider", "str"),
                C("generated_body", "text"),
                C("edited_body", "text", nullable=True),
                C("sources", "json"),
                C("warnings", "json"),
                C("status", "str", choices=c.SUGGESTION_STATUSES),
                C("last_message_id", "int"),
                C("edited_by", "str", nullable=True),
                C("created_at", "datetime"),
                C("updated_at", "datetime"),
            ),
        ),
        Table(
            "rules",
            (
                C("name", "str", unique=True),
                C("position", "int"),
                C("enabled", "bool"),
                C("stop_processing", "bool"),
                C("conditions", "json"),
                C("actions", "json"),
                C("created_at", "datetime"),
                C("updated_at", "datetime"),
            ),
        ),
        Table(
            "approvals",
            (
                C("ticket_id", "int", references="tickets", index=True),
                C("kind", "str", choices=c.APPROVAL_KINDS),
                C("status", "str", choices=c.APPROVAL_STATUSES, index=True),
                C("payload", "json"),
                C("original_payload", "json"),
                C("suggestion_id", "int", nullable=True, references="suggestions"),
                C("requested_by", "str"),
                C("requested_at", "datetime"),
                C("modified_by", "str", nullable=True),
                C("decided_by", "str", nullable=True),
                C("decided_at", "datetime", nullable=True),
                C("decision_note", "str", nullable=True),
                C("executed_by", "str", nullable=True),
                C("executed_at", "datetime", nullable=True),
            ),
        ),
        Table(
            "audit_log",
            (
                C("created_at", "datetime"),
                C("actor", "str"),
                C("actor_type", "str", choices=("agent", "automation", "system")),
                C("action", "str"),
                C("entity_type", "str"),
                C("entity_id", "int", nullable=True),
                C("ticket_id", "int", nullable=True, index=True),
                C("details", "json"),
            ),
        ),
    )
}

SQL_TYPES = {
    "sqlite": {
        "str": "TEXT",
        "text": "TEXT",
        "int": "INTEGER",
        "bool": "INTEGER",
        "json": "TEXT",
        "datetime": "TEXT",
    },
    "postgresql": {
        "str": "VARCHAR(500)",
        "text": "TEXT",
        "int": "INTEGER",
        "bool": "BOOLEAN",
        "json": "JSONB",
        "datetime": "TIMESTAMPTZ",
    },
}


def ddl(dialect: str) -> list[str]:
    statements = []
    for table in TABLES.values():
        key = (
            "id INTEGER PRIMARY KEY AUTOINCREMENT"
            if dialect == "sqlite"
            else "id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
        )
        parts = [key]
        for col in table.columns:
            piece = f"{col.name} {SQL_TYPES[dialect][col.type]}"
            if not col.nullable:
                piece += " NOT NULL"
            if col.unique:
                piece += " UNIQUE"
            if col.references:
                piece += f" REFERENCES {col.references}(id) ON DELETE RESTRICT"
            if col.choices:
                values = ", ".join(f"'{v}'" for v in col.choices)
                piece += f" CHECK ({col.name} IN ({values}))"
            parts.append(piece)
        parts += [f"UNIQUE ({', '.join(group)})" for group in table.unique_together]
        body = ",\n  ".join(parts)
        statements.append(f"CREATE TABLE IF NOT EXISTS {table.name} (\n  {body}\n)")
        statements += [
            f"CREATE INDEX IF NOT EXISTS ix_{table.name}_{col.name} ON {table.name} ({col.name})"
            for col in table.columns
            if col.index
        ]
    return statements
