from datetime import UTC, datetime, timedelta

import pytest

from supportflow.cli import load
from supportflow.core.service import SYSTEM, Actor, SupportService
from supportflow.persistence.sqlite_repo import SQLiteRepository

AGENT = Actor("alex@supportflow.example", role="agent", id=None)
BOSS = Actor("sam@supportflow.example", role="supervisor")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def service(clock):
    repo = SQLiteRepository()
    svc = SupportService(repo, clock=clock)
    svc.install_default_rules()
    for article in load("articles.json"):
        svc.create_article(article, SYSTEM)
    yield svc
    repo.close()


@pytest.fixture
def make(service):
    def create(subject="Question about opening hours", description="What are your hours?", **extra):
        data = {
            "customer_name": "Priya Shah",
            "customer_email": "priya@example.com",
            "subject": subject,
            "description": description,
            **extra,
        }
        return service.create_ticket(data, AGENT)

    return create
