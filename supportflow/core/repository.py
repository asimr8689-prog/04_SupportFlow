from contextlib import AbstractContextManager
from typing import Any, Protocol


class Repository(Protocol):
    """Minimal storage contract. Filters are equality matches; None means IS NULL."""

    def transaction(self) -> AbstractContextManager: ...

    def insert(self, table: str, values: dict[str, Any]) -> dict: ...

    def get(self, table: str, row_id: int) -> dict | None: ...

    def find(
        self,
        table: str,
        filters: dict | None = None,
        newest_first: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict]: ...

    def update(self, table: str, row_id: int, changes: dict, expect: dict | None = None) -> bool:
        """Apply changes only if the row still matches `expect`. Returns False otherwise."""
        ...
