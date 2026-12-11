from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import DATABASE_URL

engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False, 'timeout': 30} if DATABASE_URL.startswith('sqlite') else {}, pool_pre_ping=True)
if engine.dialect.name == 'sqlite':
    @event.listens_for(engine, 'connect')
    def sqlite_setup(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
Session = sessionmaker(bind=engine, expire_on_commit=False)
class Base(DeclarativeBase): pass

def init_db():
    from . import models
    Base.metadata.create_all(engine)
    if engine.dialect.name == 'postgresql':
        with engine.begin() as conn:
            conn.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))
            conn.execute(text('ALTER TABLE agents ADD COLUMN IF NOT EXISTS interest_embedding vector(1536)'))
            conn.execute(text('ALTER TABLE posts ADD COLUMN IF NOT EXISTS post_embedding vector(1536)'))
            conn.execute(text('CREATE INDEX IF NOT EXISTS agent_embedding_hnsw ON agents USING hnsw (interest_embedding vector_cosine_ops)'))
            conn.execute(text("CREATE INDEX IF NOT EXISTS agent_manifesto_fts ON agents USING gin (to_tsvector('simple',interest_manifesto))"))

def get_db():
    with Session() as db: yield db
