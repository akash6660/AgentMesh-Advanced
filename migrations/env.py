from alembic import context
from app.db import Base, engine
from app import models
if context.is_offline_mode():
    raise RuntimeError('Run migrations online; PostgreSQL vector DDL depends on the dialect')
with engine.connect() as conn:
    context.configure(connection=conn,target_metadata=Base.metadata)
    with context.begin_transaction(): context.run_migrations()
