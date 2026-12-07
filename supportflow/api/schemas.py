"""Request contracts (pydantic). Responses are the service dictionaries, documented in HANDOFF."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..core import constants as c

Status = Literal[c.STATUSES]
Category = Literal[c.CATEGORIES]
Priority = Literal[c.PRIORITIES]
Sentiment = Literal[c.SENTIMENTS]
CustomerType = Literal[c.CUSTOMER_TYPES]
Channel = Literal[c.CHANNELS]
Team = Literal[c.TEAMS]
Role = Literal[c.ROLES]
Kind = Literal[c.APPROVAL_KINDS]
ApprovalStatus = Literal[c.APPROVAL_STATUSES]
ArticleStatus = Literal[c.ARTICLE_STATUSES]
Email = Annotated[str, Field(min_length=3, max_length=254)]
Page = Annotated[int, Field(ge=1, le=200)]
Offset = Annotated[int, Field(ge=0)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Model):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class AgentCreate(Model):
    email: Email
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=10, max_length=200)
    role: Role = "agent"
    team: Team = "general_support"


class AgentUpdate(Model):
    active: bool


class TicketCreate(Model):
    customer_name: str = Field(min_length=1, max_length=100)
    customer_email: Email
    customer_type: CustomerType = "standard"
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    channel: Channel = "web"
    external_id: str | None = Field(None, max_length=200)


class Inbound(Model):
    external_id: str = Field(min_length=1, max_length=200)
    customer_name: str = Field(min_length=1, max_length=100)
    customer_email: Email
    customer_type: CustomerType = "standard"
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=10000)


class TicketUpdate(Model):
    status: Status | None = None
    priority: Priority | None = None
    category: Category | None = None
    team: Team | None = None
    assignee_id: int | None = None
    subject: str | None = Field(None, min_length=1, max_length=200)
    customer_type: CustomerType | None = None
    escalated: bool | None = None


class TicketQuery(Model):
    q: str = Field("", max_length=200)
    status: Status | None = None
    category: Category | None = None
    priority: Priority | None = None
    sentiment: Sentiment | None = None
    team: Team | None = None
    assignee_id: int | None = None
    escalated: bool | None = None
    needs_human: bool | None = None
    limit: Page = 50
    offset: Offset = 0


class MessageCreate(Model):
    author_type: Literal["customer", "note"]
    body: str = Field(min_length=1, max_length=10000)


class BodyEdit(Model):
    body: str = Field(min_length=1, max_length=5000)


class ApprovalCreate(Model):
    kind: Kind
    payload: dict[str, Any]


class ApprovalModify(Model):
    payload: dict[str, Any]


class Approve(Model):
    note: str = Field("", max_length=500)
    payload: dict[str, Any] | None = None


class Reject(Model):
    note: str = Field("", max_length=500)


class Execute(Model):
    completion_note: str = Field("", max_length=500)


class ApprovalQuery(Model):
    status: ApprovalStatus | None = None
    ticket_id: int | None = None


class ArticleCreate(Model):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    category: Category = "general"
    tags: list[str] = Field(default_factory=list, max_length=20)
    status: ArticleStatus = "draft"


class ArticleUpdate(Model):
    title: str | None = Field(None, min_length=1, max_length=200)
    body: str | None = Field(None, min_length=1, max_length=20000)
    category: Category | None = None
    tags: list[str] | None = Field(None, max_length=20)
    status: ArticleStatus | None = None


class ArticleQuery(Model):
    category: Category | None = None
    status: ArticleStatus | None = None


class SearchQuery(Model):
    q: str = Field(min_length=1, max_length=500)
    category: Category | None = None
    limit: int = Field(5, ge=1, le=20)


class RuleCreate(Model):
    name: str = Field(min_length=1, max_length=100)
    position: int = Field(100, ge=0, le=10000)
    enabled: bool = True
    stop_processing: bool = False
    conditions: dict[str, Any]
    actions: dict[str, Any]


class RuleUpdate(Model):
    name: str | None = Field(None, min_length=1, max_length=100)
    position: int | None = Field(None, ge=0, le=10000)
    enabled: bool | None = None
    stop_processing: bool | None = None
    conditions: dict[str, Any] | None = None
    actions: dict[str, Any] | None = None


class AuditQuery(Model):
    ticket_id: int | None = None
    action: str | None = Field(None, max_length=100)
    limit: Page = 100
    offset: Offset = 0
