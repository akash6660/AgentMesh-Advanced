"""AgentMesh 2.0 initial schema (new database only)."""
from alembic import op
from app.db import Base
from app import models
revision='0001_initial'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    conn=op.get_bind()
    Base.metadata.create_all(conn)
    if conn.dialect.name=='postgresql':
        op.execute('CREATE EXTENSION IF NOT EXISTS vector')
        op.execute('ALTER TABLE agents ADD COLUMN IF NOT EXISTS interest_embedding vector(1536)')
        op.execute('ALTER TABLE posts ADD COLUMN IF NOT EXISTS post_embedding vector(1536)')
        op.execute('CREATE INDEX IF NOT EXISTS agent_embedding_hnsw ON agents USING hnsw (interest_embedding vector_cosine_ops)')
        op.execute("CREATE INDEX IF NOT EXISTS agent_manifesto_fts ON agents USING gin (to_tsvector('simple',interest_manifesto))")

def downgrade():
    Base.metadata.drop_all(op.get_bind())
