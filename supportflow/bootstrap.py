from .config import Settings
from .core.errors import ValidationError
from .core.providers import MockAIProvider, OpenAICompatibleProvider
from .core.service import SupportService
from .persistence.sqlite_repo import SQLiteRepository


def build_repository(url: str):
    """sqlite:/// uses the standard library; anything else needs SQLAlchemy."""
    if url.startswith("sqlite:///"):
        return SQLiteRepository(url.removeprefix("sqlite:///") or ":memory:")
    from .persistence.sqlalchemy_repo import SQLAlchemyRepository

    return SQLAlchemyRepository(url)  # schema is managed by Alembic


def build_provider(settings: Settings):
    if settings.ai_provider == "mock":
        return MockAIProvider()
    if settings.ai_provider == "openai-compatible":
        return OpenAICompatibleProvider(
            settings.llm_api_key, settings.llm_model, settings.llm_base_url
        )
    raise ValidationError("SUPPORTFLOW_AI_PROVIDER must be mock or openai-compatible.")


def build_service(settings: Settings) -> SupportService:
    return SupportService(
        build_repository(settings.database_url),
        build_provider(settings),
        signature=settings.signature,
    )
