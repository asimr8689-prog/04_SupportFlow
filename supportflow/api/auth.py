import time
from datetime import UTC, datetime, timedelta

import jwt

from ..core.errors import AuthError, RateLimited
from ..core.service import Actor, SupportService


class Authenticator:
    MAX_FAILURES, WINDOW_SECONDS = 5, 300

    def __init__(self, service: SupportService, secret: str, minutes: int = 480):
        self.service, self.secret, self.minutes = service, secret, minutes
        self._failures: dict[str, list[float]] = {}  # per process

    def login(self, email: str, password: str) -> dict:
        key, now = email.strip().lower(), time.monotonic()
        recent = [t for t in self._failures.get(key, []) if now - t < self.WINDOW_SECONDS]
        if len(recent) >= self.MAX_FAILURES:
            raise RateLimited("Too many failed attempts. Try again later.")
        try:
            agent = self.service.authenticate(key, password)
        except AuthError:
            if len(self._failures) > 10_000:
                self._failures.clear()
            self._failures[key] = [*recent, now]
            raise
        self._failures.pop(key, None)
        issued = datetime.now(UTC)
        token = jwt.encode(
            {
                "sub": str(agent["id"]),
                "iat": issued,
                "exp": issued + timedelta(minutes=self.minutes),
            },
            self.secret,
            algorithm="HS256",
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": self.minutes * 60,
            "agent": agent,
        }

    def actor(self, authorization: str | None) -> tuple[Actor, dict]:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise AuthError("A bearer token is required.")
        try:
            claims = jwt.decode(
                token, self.secret, algorithms=["HS256"], options={"require": ["sub", "exp"]}
            )
            agent_id = int(claims["sub"])
        except (jwt.PyJWTError, ValueError) as error:
            raise AuthError("Invalid or expired token.") from error
        agent = self.service.repo.get("agents", agent_id)
        if not agent or not agent["active"]:
            raise AuthError("This account is not active.")
        public = {k: v for k, v in agent.items() if k != "password_hash"}
        return Actor(agent["email"], "agent", agent["role"], agent["id"]), public
