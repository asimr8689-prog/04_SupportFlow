"""Ticket-channel integrations. Only offline mock adapters ship with Phase 1."""

import uuid
from typing import Protocol

from .constants import CHANNELS
from .errors import ValidationError


class ChannelAdapter(Protocol):
    channel: str
    simulated: bool

    def parse_inbound(self, payload: dict) -> dict: ...

    def send(self, recipient: str, subject: str, body: str) -> dict: ...


class MockChannelAdapter:
    """Records outbound replies in memory. Nothing is delivered to anyone."""

    simulated = True

    def __init__(self, channel: str):
        self.channel = channel
        self.outbox: list[dict] = []

    def parse_inbound(self, payload: dict) -> dict:
        required = ("external_id", "customer_name", "customer_email", "subject", "message")
        missing = [k for k in required if not str(payload.get(k) or "").strip()]
        if missing:
            raise ValidationError(f"Inbound payload is missing: {', '.join(missing)}.")
        return {
            "external_id": str(payload["external_id"]),
            "channel": self.channel,
            "customer_name": payload["customer_name"],
            "customer_email": payload["customer_email"],
            "subject": payload["subject"],
            "description": payload["message"],
            "customer_type": payload.get("customer_type", "standard"),
        }

    def send(self, recipient: str, subject: str, body: str) -> dict:
        receipt = {
            "delivery_id": f"mock-{uuid.uuid4().hex[:12]}",
            "channel": self.channel,
            "simulated": True,
        }
        self.outbox.append({**receipt, "recipient": recipient, "subject": subject, "body": body})
        return receipt


def default_adapters() -> dict[str, ChannelAdapter]:
    return {channel: MockChannelAdapter(channel) for channel in CHANNELS}
