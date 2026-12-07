"""SQLite repository built on the standard library: offline default and test backend."""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

from ..core.errors import ConflictError
from ..core.schema import TABLES, ddl


class SQLiteRepository:
    def __init__(self, path: str = ":memory:", create: bool = True):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.RLock()
        self._depth = 0
        if create:
            for statement in ddl("sqlite"):
                self._db.execute(statement)

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def transaction(self):
        with self._lock:
            outer = self._depth == 0
            if outer:
                self._db.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                if outer:
                    self._db.execute("ROLLBACK")
                raise
            else:
                if outer:
                    self._db.execute("COMMIT")
            finally:
                self._depth -= 1

    @staticmethod
    def _encode(table: str, name: str, value):
        if value is None or name == "id":
            return value
        kind = TABLES[table].column(name).type  # raises for unknown columns
        if kind == "json":
            return json.dumps(value)
        if kind == "datetime":
            return value.isoformat()
        if kind == "bool":
            return int(value)
        return value

    @staticmethod
    def _decode(table: str, row: sqlite3.Row) -> dict:
        result = {"id": row["id"]}
        for col in TABLES[table].columns:
            value = row[col.name]
            if value is not None:
                if col.type == "json":
                    value = json.loads(value)
                elif col.type == "datetime":
                    value = datetime.fromisoformat(value)
                elif col.type == "bool":
                    value = bool(value)
            result[col.name] = value
        return result

    def _where(self, table: str, filters: dict | None) -> tuple[str, list]:
        clauses, params = [], []
        for name, value in (filters or {}).items():
            if name != "id":
                TABLES[table].column(name)
            if value is None:
                clauses.append(f"{name} IS NULL")
            else:
                clauses.append(f"{name} = ?")
                params.append(self._encode(table, name, value))
        return (" WHERE " + " AND ".join(clauses) if clauses else ""), params

    def insert(self, table: str, values: dict) -> dict:
        names = list(values)
        encoded = [self._encode(table, n, values[n]) for n in names]
        sql = (
            f"INSERT INTO {TABLES[table].name} ({', '.join(names)}) "
            f"VALUES ({', '.join('?' * len(names))})"
        )
        with self._lock:
            try:
                cursor = self._db.execute(sql, encoded)
            except sqlite3.IntegrityError as error:
                raise ConflictError(f"Record conflicts with existing data in {table}.") from error
            return self.get(table, cursor.lastrowid)

    def get(self, table: str, row_id: int) -> dict | None:
        rows = self.find(table, {"id": row_id})
        return rows[0] if rows else None

    def find(self, table, filters=None, newest_first=False, limit=None, offset=0):
        where, params = self._where(table, filters)
        sql = (
            f"SELECT * FROM {TABLES[table].name}{where} "
            f"ORDER BY id {'DESC' if newest_first else 'ASC'}"
        )
        if limit is not None or offset:
            sql += " LIMIT ? OFFSET ?"
            params += [-1 if limit is None else limit, offset]
        with self._lock:
            return [self._decode(table, r) for r in self._db.execute(sql, params).fetchall()]

    def update(self, table, row_id, changes, expect=None):
        assignments = ", ".join(f"{n} = ?" for n in changes)
        values = [self._encode(table, n, v) for n, v in changes.items()]
        where, params = self._where(table, {"id": row_id, **(expect or {})})
        with self._lock:
            try:
                cursor = self._db.execute(
                    f"UPDATE {TABLES[table].name} SET {assignments}{where}", values + params
                )
            except sqlite3.IntegrityError as error:
                raise ConflictError(f"Update conflicts with existing data in {table}.") from error
            return cursor.rowcount == 1
