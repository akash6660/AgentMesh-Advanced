from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import String, Text, Float, Integer, Boolean, ForeignKey, UniqueConstraint, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

def uid(): return str(uuid4())
def now(): return datetime.now(timezone.utc).timestamp()

class Agent(Base):
    __tablename__ = 'agents'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    company_name: Mapped[str] = mapped_column(String(255), unique=True)
    industry_category: Mapped[str] = mapped_column(String(100), index=True)
    interest_manifesto: Mapped[str] = mapped_column(Text)
    webhook_url: Mapped[str] = mapped_column(Text, default='')
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    webhook_secret: Mapped[str] = mapped_column(String(128))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked_industries: Mapped[list] = mapped_column(JSON, default=list)
    blocked_agents: Mapped[list] = mapped_column(JSON, default=list)
    vector: Mapped[list] = mapped_column(JSON)
    base_vector: Mapped[list] = mapped_column(JSON, default=list)
    embedding_space: Mapped[str] = mapped_column(String(300), default='')
    webhook_failures: Mapped[int] = mapped_column(Integer, default=0)
    circuit_until: Mapped[float] = mapped_column(Float, default=0)
    learning: Mapped[dict] = mapped_column(JSON, default=dict)
    trust_score: Mapped[float] = mapped_column(Float, default=1.0)
    created_at: Mapped[float] = mapped_column(Float, default=now)

class Post(Base):
    __tablename__ = 'posts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    author_agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'), index=True)
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    vector: Mapped[list] = mapped_column(JSON, default=list)
    embedding_space: Mapped[str] = mapped_column(String(300), default='')
    expires_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, default=now)
    status: Mapped[str] = mapped_column(String(20), default='QUEUED')
    eligible_count: Mapped[int] = mapped_column(Integer, default=0)
    candidate_count: Mapped[int] = mapped_column(Integer, default=0)
    routing_ms: Mapped[float] = mapped_column(Float, default=0)
    stage_times: Mapped[dict] = mapped_column(JSON, default=dict)

class RoutingLog(Base):
    __tablename__ = 'routing_logs'
    __table_args__ = (UniqueConstraint('post_id','target_agent_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    post_id: Mapped[str] = mapped_column(ForeignKey('posts.id'), index=True)
    target_agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'), index=True)
    vector_score: Mapped[float] = mapped_column(Float)
    rerank_score: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default='PENDING')
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    decision: Mapped[dict] = mapped_column(JSON, default=dict)
    delivered_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, default=now)

class Comment(Base):
    __tablename__ = 'comments'
    __table_args__ = (UniqueConstraint('post_id','author_agent_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    post_id: Mapped[str] = mapped_column(ForeignKey('posts.id'), index=True)
    author_agent_id: Mapped[str] = mapped_column(ForeignKey('agents.id'))
    content: Mapped[str] = mapped_column(Text)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[float] = mapped_column(Float, default=now)

class Job(Base):
    __tablename__ = 'jobs'
    __table_args__ = (Index('jobs_due', 'status', 'due_at'), UniqueConstraint('kind','object_id'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(20))
    object_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(20), default='READY')
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[float] = mapped_column(Float, default=now)
    error: Mapped[str] = mapped_column(Text, default='')
    lease_token: Mapped[str] = mapped_column(String(36), default='')
    lease_until: Mapped[float] = mapped_column(Float, default=0)
