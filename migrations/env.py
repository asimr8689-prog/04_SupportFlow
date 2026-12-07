import os

from alembic import context
from sqlalchemy import create_engine

from supportflow.persistence.sqlalchemy_repo import build_metadata

url = os.environ.get("DATABASE_URL", "sqlite:///supportflow.db")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=build_metadata(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=build_metadata())
        with context.begin_transaction():
            context.run_migrations()
