"""SQLAlchemy 2 repository for PostgreSQL (or SQLite). Optional dependency."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from ..core.errors import ConflictError
from ..core.schema import TABLES

TYPES = {
    "str": lambda: sa.String(500),
    "text": sa.Text,
    "int": sa.Integer,
    "bool": sa.Boolean,
    "json": lambda: sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
    "datetime": lambda: sa.DateTime(timezone=True),
}


def build_metadata() -> sa.MetaData:
    metadata = sa.MetaData()
    for spec in TABLES.values():
        items = [sa.Column("id", sa.Integer, primary_key=True)]
        for col in spec.columns:
            args = [TYPES[col.type]()]
            if col.references:
                args.append(sa.ForeignKey(f"{col.references}.id", ondelete="RESTRICT"))
            items.append(
                sa.Column(
                    col.name, *args, nullable=col.nullable, unique=col.unique, index=col.index
                )
            )
            if col.choices:
                values = ", ".join(f"'{v}'" for v in col.choices)
                items.append(
                    sa.CheckConstraint(
                        f"{col.name} IN ({values})", name=f"ck_{spec.name}_{col.name}"
                    )
                )
        items += [sa.UniqueConstraint(*group) for group in spec.unique_together]
        sa.Table(spec.name, metadata, *items)
    return metadata


class SQLAlchemyRepository:
    def __init__(self, url: str, create: bool = False):
        self.engine = sa.create_engine(url, pool_pre_ping=True)
        self.metadata = build_metadata()
        self._current: ContextVar = ContextVar("supportflow_connection", default=None)
        if create:
            self.metadata.create_all(self.engine)

    @contextmanager
    def transaction(self):
        if self._current.get() is not None:
            yield
            return
        with self.engine.begin() as connection:
            token = self._current.set(connection)
            try:
                yield
            finally:
                self._current.reset(token)

    def _execute(self, statement, handler):
        try:
            with self.transaction():
                return handler(self._current.get().execute(statement))
        except IntegrityError as error:
            raise ConflictError("Record conflicts with existing data.") from error

    def _conditions(self, table, filters):
        return [
            table.c[n].is_(None) if v is None else table.c[n] == v
            for n, v in (filters or {}).items()
        ]

    @staticmethod
    def _decode(name, row) -> dict:
        result = dict(row._mapping)
        for col in TABLES[name].columns:
            value = result[col.name]
            if col.type == "datetime" and value is not None and value.tzinfo is None:
                result[col.name] = value.replace(tzinfo=UTC)
        return result

    def insert(self, table, values):
        target = self.metadata.tables[table]
        key = self._execute(target.insert().values(**values), lambda r: r.inserted_primary_key[0])
        return self.get(table, key)

    def get(self, table, row_id):
        rows = self.find(table, {"id": row_id})
        return rows[0] if rows else None

    def find(self, table, filters=None, newest_first=False, limit=None, offset=0):
        target = self.metadata.tables[table]
        statement = (
            sa.select(target)
            .where(*self._conditions(target, filters))
            .order_by(target.c.id.desc() if newest_first else target.c.id.asc())
        )
        if limit is not None:
            statement = statement.limit(limit)
        if offset:
            statement = statement.offset(offset)
        return self._execute(statement, lambda r: [self._decode(table, row) for row in r])

    def update(self, table, row_id, changes, expect=None):
        target = self.metadata.tables[table]
        statement = (
            target.update()
            .where(*self._conditions(target, {"id": row_id, **(expect or {})}))
            .values(**changes)
        )
        return self._execute(statement, lambda r: r.rowcount == 1)
