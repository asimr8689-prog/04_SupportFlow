import os
import secrets
from dataclasses import dataclass

from .core.errors import ValidationError


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///supportflow.db"
    secret_key: str = ""
    token_minutes: int = 480
    cors_origins: tuple[str, ...] = ()
    ai_provider: str = "mock"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    signature: str = "The Support Team"
    log_level: str = "INFO"

    def __repr__(self) -> str:  # never expose secrets
        return f"Settings(ai_provider={self.ai_provider!r}, token_minutes={self.token_minutes})"

    @classmethod
    def from_env(cls, env=None) -> "Settings":
        env = os.environ if env is None else env
        secret = env.get("SUPPORTFLOW_SECRET_KEY", "")
        if secret and len(secret) < 32:
            raise ValidationError("SUPPORTFLOW_SECRET_KEY must be at least 32 characters.")
        if not secret:
            secret = secrets.token_urlsafe(48)  # tokens will not survive a restart
        origins = env.get("SUPPORTFLOW_CORS_ORIGINS", "http://localhost:5173")
        return cls(
            database_url=env.get("DATABASE_URL", cls.database_url),
            secret_key=secret,
            token_minutes=int(env.get("SUPPORTFLOW_TOKEN_MINUTES", "480")),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
            ai_provider=env.get("SUPPORTFLOW_AI_PROVIDER", "mock"),
            llm_api_key=env.get("LLM_API_KEY", ""),
            llm_model=env.get("LLM_MODEL", ""),
            llm_base_url=env.get("LLM_BASE_URL", cls.llm_base_url),
            signature=env.get("SUPPORTFLOW_SIGNATURE", cls.signature),
            log_level=env.get("SUPPORTFLOW_LOG_LEVEL", "INFO"),
        )
