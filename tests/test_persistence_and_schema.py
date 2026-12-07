import ast
import subprocess
import sys
from pathlib import Path

import pytest

from supportflow.cli import main, seed
from supportflow.core.errors import ConflictError
from supportflow.core.schema import TABLES, ddl
from supportflow.core.service import SupportService
from supportflow.persistence.sqlite_repo import SQLiteRepository

ROOT = Path(__file__).parents[1]


def test_data_survives_reopen_and_seed_is_idempotent(tmp_path):
    path = str(tmp_path / "db.sqlite")
    first = SupportService(SQLiteRepository(path))
    counts = seed(first, "offline-demo-password")
    first.repo.close()
    again = SupportService(SQLiteRepository(path))
    assert seed(again, "offline-demo-password") == counts
    assert counts["tickets"] == 10
    assert again.authenticate("alex@supportflow.example", "offline-demo-password")


def test_constraints_and_conditional_update(service, make):
    ticket = make()
    with pytest.raises(ConflictError):
        service.repo.update("tickets", ticket["id"], {"status": "lost"})
    assert not service.repo.update(
        "tickets", ticket["id"], {"status": "closed"}, expect={"status": "resolved"}
    )
    with pytest.raises(StopIteration):
        service.repo.find("tickets", {"nope; DROP TABLE tickets": 1})


def test_sql_file_matches_schema():
    text = (ROOT / "migrations/sql/0001_initial.postgresql.sql").read_text()
    assert all(statement in text for statement in ddl("postgresql"))


def test_alembic_revision_matches_schema_statically():
    """Parses the migration without importing Alembic. It does not execute it."""
    tree = ast.parse((ROOT / "migrations/versions/0001_initial.py").read_text())
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "create_table":
            columns = [a.args[0].value for a in node.args[1:] if a.func.attr == "Column"]
            found[node.args[0].value] = columns
    assert found == {t.name: ["id", *[c.name for c in t.columns]] for t in TABLES.values()}


def test_offline_demo_runs(capsys):
    assert main(["demo"]) == 0
    assert "Suggested draft (not sent)" in capsys.readouterr().out


def test_core_engine_runs_without_third_party_packages():
    """-I -S removes site-packages, so only the standard library is importable."""
    code = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
        "from supportflow.cli import main; sys.exit(main(['demo']))"
    )
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-800:]
