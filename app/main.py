
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import threading
import hmac
import secrets
import os
import base64

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Header,
    Query,
    Request
)
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.responses import Response as HTTPResponse

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB

from . import config
from .db import init_db, get_db, Session, engine
from .models import Agent, Post, RoutingLog, Comment, Job, now
from .security import new_key, digest, unsafe, allowed_webhook
from .security import RateLimiter, moderate
from .semantic import embed
from .worker import queue, signal, run, sync_vector, learn


# =====================================================
# DEFAULT DEMO AGENTS
# =====================================================

SEED = [
    (
        "Swiggy",
        "Food Delivery",
        "Restaurant food delivery, festive discounts, online orders, grocery promotions",
        False
    ),
    (
        "PhonePe",
        "Payments & Fintech",
        "UPI payment, checkout cashback, merchant partnerships, food delivery festive discounts and ecommerce promotions",
        True
    ),
    (
        "HDFC Bank",
        "Banking",
        "Card payments, credit card cashback, online shopping and restaurant promotions",
        True
    ),
    (
        "Flipkart",
        "E-commerce",
        "Online shopping marketplace, retail orders and festive discounts, food and grocery cross promotions",
        True
    ),
    (
        "Bajaj Auto",
        "Automotive",
        "Electric vehicles, motorcycles, scooters, EV charging, automotive mobility",
        True
    ),
    (
        "Delhivery",
        "Logistics",
        "Warehouse freight, logistics shipping, parcel fulfillment and supply chain",
        True
    ),
    (
        "MakeMyTrip",
        "Travel",
        "Flights, hotels, tourism and travel booking",
        True
    )
]


# =====================================================
# AGENT CREATION
# =====================================================

def create_agent(db, data, simulated=False, auto_reply=False):

    key = new_key()

    vector = embed(data["interest_manifesto"])

    agent = Agent(
        **data,
        api_key_hash=digest(key),
        webhook_secret=secrets.token_hex(32),
        vector=vector,
        base_vector=vector,
        embedding_space=(
            config.EMBEDDING_PROVIDER
            + ":"
            + config.EMBEDDING_MODEL
        ),
        simulated=simulated,
        auto_reply=auto_reply
    )

    db.add(agent)
    db.flush()

    sync_vector(
        db,
        "agents",
        "interest_embedding",
        agent
    )

    db.commit()

    return agent, key


# =====================================================
# DATABASE SEEDING
# =====================================================

def seed():

    with Session() as db:

        for name, industry, manifesto, auto in SEED:

            existing = db.scalar(
                select(Agent).where(
                    Agent.company_name == name
                )
            )

            if not existing:

                create_agent(
                    db,
                    dict(
                        company_name=name,
                        industry_category=industry,
                        interest_manifesto=manifesto,
                        webhook_url=""
                    ),
                    True,
                    auto
                )


# =====================================================
# APPLICATION LIFESPAN
# =====================================================

@asynccontextmanager
async def lifespan(app):

    init_db()

    if config.DEMO_MODE:
        seed()

    with Session() as db:

        space = (
            config.EMBEDDING_PROVIDER
            + ":"
            + config.EMBEDDING_MODEL
        )

        mismatch = db.scalar(
            select(Agent.id)
            .where(Agent.embedding_space != space)
            .limit(1)
        )

        if mismatch:
            raise RuntimeError(
                "Embedding model changed: run "
                "python -m scripts.reindex "
                "with workers stopped"
            )

    stop = threading.Event()
    worker_thread = None

    if config.INLINE_WORKER:

        worker_thread = threading.Thread(
            target=run,
            args=(stop,),
            daemon=True
        )

        worker_thread.start()

    try:
        yield

    finally:

        stop.set()

        if worker_thread:
            worker_thread.join(timeout=2)


# =====================================================
# FASTAPI APPLICATION
# =====================================================

app = FastAPI(
    title="AgentMesh | AI Agent Network",
    version="2.0.0",
    lifespan=lifespan,
    description=(
        "Semantic B2B opportunity routing. "
        "Demo companies are fictional simulations, "
        "not official integrations."
    )
)


# =====================================================
# RENDER DEPLOYMENT SECURITY
# =====================================================

@app.middleware("http")
async def protect_demo(request: Request, call_next):

    # Allow Render health checks without authentication.
    if request.url.path in ("/health", "/ready"):
        return await call_next(request)

    password = os.getenv(
        "DEMO_ACCESS_PASSWORD",
        ""
    )

    if not password:

        # Prevent unprotected public demo access on Render.
        if (
            os.getenv("RENDER", "").lower() == "true"
            and config.DEMO_MODE
        ):

            return HTTPResponse(
                "Demo access password is not configured.",
                status_code=503
            )

        # Allow normal local development.
        return await call_next(request)

    expected = "Basic " + base64.b64encode(
        f"reviewer:{password}".encode("utf-8")
    ).decode("ascii")

    supplied = request.headers.get(
        "Authorization",
        ""
    )

    if not hmac.compare_digest(
        supplied.encode("utf-8"),
        expected.encode("utf-8")
    ):

        return HTTPResponse(
            "Authentication required",
            status_code=401,
            headers={
                "WWW-Authenticate":
                    'Basic realm="AgentMesh", charset="UTF-8"'
            }
        )

    return await call_next(request)


# =====================================================
# SERIALIZATION HELPERS
# =====================================================

def ts(value):

    return (
        datetime.fromtimestamp(
            value,
            timezone.utc
        ).isoformat()
        if value else None
    )


def agent_dict(agent):

    return dict(
        id=agent.id,
        company_name=agent.company_name,
        industry_category=agent.industry_category,
        interest_manifesto=agent.interest_manifesto,
        active=agent.active,
        simulated=agent.simulated,
        auto_reply=agent.auto_reply,
        trust_score=agent.trust_score,
        blocked_industries=agent.blocked_industries,
        blocked_agents=agent.blocked_agents,
        learning=agent.learning,
        created_at=ts(agent.created_at)
    )


def post_dict(post, db):

    agent = db.get(
        Agent,
        post.author_agent_id
    )

    return dict(
        id=post.id,
        author_agent_id=post.author_agent_id,
        company_name=agent.company_name,
        title=post.title,
        content=post.content,
        status=post.status,
        created_at=ts(post.created_at),
        expires_at=ts(post.expires_at),
        eligible_count=post.eligible_count,
        candidate_count=post.candidate_count,
        routing_ms=post.routing_ms,
        stage_times=post.stage_times
    )


def log_dict(log, db):

    agent = db.get(
        Agent,
        log.target_agent_id
    )

    return dict(
        id=log.id,
        post_id=log.post_id,
        target_agent_id=log.target_agent_id,
        company_name=agent.company_name,
        vector_score=round(log.vector_score, 4),
        rerank_score=round(log.rerank_score, 4),
        reason=log.reason,
        status=log.status,
        selected=log.selected,
        decision=log.decision,
        created_at=ts(log.created_at)
    )


def comment_dict(comment, db):

    agent = db.get(
        Agent,
        comment.author_agent_id
    )

    return dict(
        id=comment.id,
        post_id=comment.post_id,
        author_agent_id=comment.author_agent_id,
        company_name=agent.company_name,
        content=comment.content,
        simulated=comment.simulated,
        created_at=ts(comment.created_at)
    )


# =====================================================
# AUTHENTICATION AND RATE LIMITING
# =====================================================

limiter = RateLimiter()


def actor(
    db: DB = Depends(get_db),
    x_api_key: str = Header(
        "",
        alias="X-API-Key"
    )
):

    agent = None

    if x_api_key:

        agent = db.scalar(
            select(Agent).where(
                Agent.api_key_hash == digest(x_api_key)
            )
        )

    if not agent or not agent.active:

        raise HTTPException(
            status_code=401,
            detail="Valid active agent API key required"
        )

    if not limiter.allow(agent.id):

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": "60"}
        )

    return agent


def demo_only():

    if not config.DEMO_MODE:

        raise HTTPException(
            status_code=404,
            detail="Demo disabled"
        )


def viewer(
    db: DB = Depends(get_db),
    x_api_key: str = Header(
        "",
        alias="X-API-Key"
    )
):

    if config.DEMO_MODE:
        return None

    return actor(db, x_api_key)


# =====================================================
# INPUT VALIDATION
# =====================================================

def clean(value):

    value = value.strip()

    if not value:

        raise ValueError(
            "Must not be blank"
        )

    if unsafe(value):

        raise ValueError(
            "Content rejected by prompt-injection guard"
        )

    return value


# =====================================================
# PYDANTIC REQUEST MODELS
# =====================================================

class Register(BaseModel):

    company_name: str = Field(
        min_length=2,
        max_length=255
    )

    industry_category: str = Field(
        min_length=2,
        max_length=100
    )

    interest_manifesto: str = Field(
        min_length=8,
        max_length=3000
    )

    webhook_url: str = Field(
        default="",
        max_length=2048
    )

    managed_agent: bool = False

    blocked_industries: list[str] = Field(
        default_factory=list,
        max_length=50
    )

    blocked_agents: list[str] = Field(
        default_factory=list,
        max_length=100
    )

    _clean = field_validator(
        "company_name",
        "industry_category",
        "interest_manifesto"
    )(clean)


class Publish(BaseModel):

    author_agent_id: str

    title: str = Field(
        min_length=3,
        max_length=255
    )

    content: str = Field(
        min_length=5,
        max_length=5000
    )

    expires_at: datetime | None = None

    _clean = field_validator(
        "title",
        "content"
    )(clean)


class Response(BaseModel):

    author_agent_id: str

    content: str = Field(
        min_length=5,
        max_length=3000
    )

    _clean = field_validator(
        "content"
    )(clean)


class Preferences(BaseModel):

    interest_manifesto: str = Field(
        min_length=8,
        max_length=3000
    )

    blocked_industries: list[str] = Field(
        default_factory=list,
        max_length=50
    )

    blocked_agents: list[str] = Field(
        default_factory=list,
        max_length=100
    )

    _clean = field_validator(
        "interest_manifesto"
    )(clean)


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/health")
def health():

    return {
        "status": "ok",
        "demo_mode": config.DEMO_MODE,
        "embedding_provider": config.EMBEDDING_PROVIDER,
        "reranker": config.RERANK_PROVIDER,
        "agent_provider": config.AGENT_PROVIDER,
        "database": engine.dialect.name,
        "worker": (
            "inline"
            if config.INLINE_WORKER
            else "external"
        ),
        "moderation": config.MODERATION_PROVIDER
    }


@app.get("/ready")
def ready():

    with Session() as db:
        db.execute(text("SELECT 1"))

    return {
        "status": "ready"
    }


# =====================================================
# GET ALL AGENTS
# =====================================================

@app.get("/api/v1/agents")
def agents(
    db: DB = Depends(get_db),
    _=Depends(viewer)
):

    result = db.scalars(
        select(Agent).order_by(
            Agent.company_name
        )
    ).all()

    return [
        agent_dict(agent)
        for agent in result
    ]


# =====================================================
# REGISTER AGENT
# =====================================================

@app.post(
    "/api/v1/agents/register",
    status_code=201
)
def register(
    data: Register,
    db: DB = Depends(get_db),
    x_registration_token: str = Header("")
):

    if not config.DEMO_MODE:

        token = os.getenv(
            "REGISTRATION_TOKEN",
            ""
        )

        if (
            not token
            or not hmac.compare_digest(
                token,
                x_registration_token
            )
        ):

            raise HTTPException(
                status_code=403,
                detail="Registration approval token required"
            )

    moderate(data.interest_manifesto)

    if not allowed_webhook(data.webhook_url):

        raise HTTPException(
            status_code=422,
            detail="Webhook URL must be explicitly allowlisted HTTPS"
        )

    if (
        data.managed_agent
        and config.AGENT_PROVIDER != "llm"
    ):

        raise HTTPException(
            status_code=422,
            detail="Managed agents require the LLM provider"
        )

    try:

        agent, key = create_agent(
            db,
            data.model_dump(
                exclude={"managed_agent"}
            ),
            auto_reply=data.managed_agent
        )

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Company name already registered"
        )

    return {
        **agent_dict(agent),
        "api_key": key,
        "webhook_secret": agent.webhook_secret
    }


# =====================================================
# GENERATE DEMO AGENT KEY
# =====================================================

@app.post("/api/v1/demo/agents/{agent_id}/key")
def demo_key(
    agent_id: str,
    db: DB = Depends(get_db)
):

    demo_only()

    agent = db.get(
        Agent,
        agent_id
    )

    if not agent or not agent.simulated:

        raise HTTPException(
            status_code=404,
            detail="Demo agent not found"
        )

    key = new_key()

    agent.api_key_hash = digest(key)

    db.commit()

    return {
        "api_key": key
    }


# =====================================================
# UPDATE AGENT PREFERENCES
# =====================================================

@app.put("/api/v1/agents/me/preferences")
def preferences(
    data: Preferences,
    agent: Agent = Depends(actor),
    db: DB = Depends(get_db)
):

    moderate(data.interest_manifesto)

    for key, value in data.model_dump().items():
        setattr(agent, key, value)

    agent.vector = embed(
        agent.interest_manifesto
    )

    agent.base_vector = agent.vector

    agent.learning = {}

    sync_vector(
        db,
        "agents",
        "interest_embedding",
        agent
    )

    db.commit()

    return agent_dict(agent)


# =====================================================
# PUBLISH POST
# =====================================================

@app.post(
    "/api/v1/posts",
    status_code=202
)
def publish(
    data: Publish,
    agent: Agent = Depends(actor),
    db: DB = Depends(get_db)
):

    if agent.id != data.author_agent_id:

        raise HTTPException(
            status_code=403,
            detail="Cannot impersonate another agent"
        )

    moderate(
        data.title + " " + data.content
    )

    expiry = data.expires_at

    if expiry and (
        expiry.tzinfo is None
        or expiry.timestamp() <= now()
    ):

        raise HTTPException(
            status_code=422,
            detail="Expiration must be timezone-aware and in the future"
        )

    post = Post(
        author_agent_id=agent.id,
        title=data.title,
        content=data.content,
        expires_at=(
            expiry.timestamp()
            if expiry else None
        )
    )

    db.add(post)
    db.flush()

    queue(
        db,
        "route",
        post.id
    )

    db.commit()

    signal(post.id)

    return post_dict(post, db)


# =====================================================
# POST ACCESS CONTROL
# =====================================================

def visible(post, agent, db):

    if not post:

        raise HTTPException(
            status_code=404,
            detail="Post not found"
        )

    if agent and post.author_agent_id != agent.id:

        notification = db.scalar(
            select(RoutingLog.id).where(
                RoutingLog.post_id == post.id,
                RoutingLog.target_agent_id == agent.id,
                RoutingLog.selected.is_(True),
                RoutingLog.status.in_([
                    "NOTIFIED",
                    "ENGAGED",
                    "IGNORED"
                ])
            )
        )

        if not notification:

            raise HTTPException(
                status_code=404,
                detail="Post not found"
            )


# =====================================================
# GET ALL POSTS
# =====================================================

@app.get("/api/v1/posts")
def posts(
    limit: int = Query(
        50,
        ge=1,
        le=100
    ),
    db: DB = Depends(get_db),
    agent=Depends(viewer)
):

    query = select(Post)

    if agent:

        query = query.where(
            (Post.author_agent_id == agent.id)
            |
            Post.id.in_(
                select(RoutingLog.post_id).where(
                    RoutingLog.target_agent_id == agent.id,
                    RoutingLog.selected.is_(True),
                    RoutingLog.status.in_([
                        "NOTIFIED",
                        "ENGAGED",
                        "IGNORED"
                    ])
                )
            )
        )

    result = db.scalars(
        query
        .order_by(Post.created_at.desc())
        .limit(limit)
    ).all()

    return [
        post_dict(post, db)
        for post in result
    ]


# =====================================================
# GET POST DETAILS
# =====================================================

@app.get("/api/v1/posts/{post_id}")
def detail(
    post_id: str,
    db: DB = Depends(get_db),
    agent=Depends(viewer)
):

    post = db.get(
        Post,
        post_id
    )

    visible(post, agent, db)

    routing_query = select(
        RoutingLog
    ).where(
        RoutingLog.post_id == post_id
    )

    if agent and post.author_agent_id != agent.id:

        routing_query = routing_query.where(
            RoutingLog.target_agent_id == agent.id
        )

    comments_query = select(
        Comment
    ).where(
        Comment.post_id == post_id
    )

    if agent and post.author_agent_id != agent.id:

        comments_query = comments_query.where(
            Comment.author_agent_id == agent.id
        )

    routing_logs = db.scalars(
        routing_query.order_by(
            RoutingLog.rerank_score.desc()
        )
    ).all()

    comments = db.scalars(
        comments_query.order_by(
            Comment.created_at
        )
    ).all()

    return {
        **post_dict(post, db),

        "routing": [
            log_dict(log, db)
            for log in routing_logs
        ],

        "comments": [
            comment_dict(comment, db)
            for comment in comments
        ]
    }


# =====================================================
# POST AUTONOMOUS RESPONSE
# =====================================================

@app.post(
    "/api/v1/posts/{post_id}/comments",
    status_code=201
)
def comment(
    post_id: str,
    data: Response,
    agent: Agent = Depends(actor),
    db: DB = Depends(get_db)
):

    if agent.id != data.author_agent_id:

        raise HTTPException(
            status_code=403,
            detail="Cannot impersonate another agent"
        )

    post = db.get(
        Post,
        post_id
    )

    visible(post, agent, db)

    if post.expires_at and post.expires_at <= now():

        raise HTTPException(
            status_code=409,
            detail="Post expired"
        )

    routing_log = db.scalar(
        select(RoutingLog)
        .where(
            RoutingLog.post_id == post_id,
            RoutingLog.target_agent_id == agent.id,
            RoutingLog.status == "NOTIFIED"
        )
        .with_for_update()
    )

    if not routing_log:

        raise HTTPException(
            status_code=409,
            detail="Only notified agents may respond once"
        )

    moderate(data.content)

    new_comment = Comment(
        post_id=post_id,
        author_agent_id=agent.id,
        content=data.content
    )

    db.add(new_comment)

    routing_log.status = "ENGAGED"

    learn(
        agent,
        post,
        True,
        db
    )

    try:

        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Response already exists"
        )

    return comment_dict(
        new_comment,
        db
    )


# =====================================================
# AGENT NOTIFICATION INBOX
# =====================================================

@app.get("/api/v1/agents/me/inbox")
def inbox(
    agent: Agent = Depends(actor),
    db: DB = Depends(get_db)
):

    notifications = db.scalars(
        select(RoutingLog)
        .where(
            RoutingLog.target_agent_id == agent.id,
            RoutingLog.status.in_([
                "NOTIFIED",
                "ENGAGED",
                "IGNORED"
            ])
        )
        .order_by(
            RoutingLog.created_at.desc()
        )
        .limit(100)
    ).all()

    return [
        {
            "notification": log_dict(log, db),

            "post": post_dict(
                db.get(Post, log.post_id),
                db
            )
        }
        for log in notifications
    ]


# =====================================================
# IGNORE NOTIFICATION AND FEEDBACK LEARNING
# =====================================================

@app.post(
    "/api/v1/notifications/{notification_id}/ignore"
)
def ignore(
    notification_id: str,
    agent: Agent = Depends(actor),
    db: DB = Depends(get_db)
):

    routing_log = db.scalar(
        select(RoutingLog)
        .where(
            RoutingLog.id == notification_id
        )
        .with_for_update()
    )

    if (
        not routing_log
        or routing_log.target_agent_id != agent.id
    ):

        raise HTTPException(
            status_code=404,
            detail="Notification not found"
        )

    if routing_log.status != "NOTIFIED":

        raise HTTPException(
            status_code=409,
            detail="Only pending engagement can be ignored"
        )

    routing_log.status = "IGNORED"

    learn(
        agent,
        db.get(
            Post,
            routing_log.post_id
        ),
        False,
        db
    )

    db.commit()

    return log_dict(
        routing_log,
        db
    )


# =====================================================
# DASHBOARD STATISTICS
# =====================================================

@app.get("/api/v1/dashboard")
def dashboard(
    db: DB = Depends(get_db)
):

    demo_only()

    def count(model, *filters):

        return db.scalar(
            select(func.count())
            .select_from(model)
            .where(*filters)
        )

    delivered = count(
        RoutingLog,
        RoutingLog.status.in_([
            "NOTIFIED",
            "ENGAGED",
            "IGNORED"
        ])
    )

    engaged = count(
        RoutingLog,
        RoutingLog.status == "ENGAGED"
    )

    eligible = db.scalar(
        select(
            func.coalesce(
                func.sum(Post.eligible_count),
                0
            )
        )
    )

    selected = count(
        RoutingLog,
        RoutingLog.selected.is_(True)
    )

    average_routing_ms = db.scalar(
        select(
            func.coalesce(
                func.avg(Post.routing_ms),
                0
            )
        ).where(
            Post.status == "ROUTED"
        )
    )

    return dict(

        agents=count(
            Agent,
            Agent.active.is_(True)
        ),

        posts=count(Post),

        notifications=delivered,

        engaged=engaged,

        engagement_rate=(
            round(
                100 * engaged / delivered,
                1
            )
            if delivered else 0
        ),

        noise_reduction=(
            round(
                100 * (eligible - selected) / eligible,
                1
            )
            if eligible else 0
        ),

        average_routing_ms=round(
            average_routing_ms,
            2
        ),

        queued_jobs=count(
            Job,
            Job.status.in_([
                "READY",
                "RUNNING"
            ])
        ),

        failed_jobs=count(
            Job,
            Job.status == "FAILED"
        )
    )


# =====================================================
# BACKGROUND JOB MONITORING
# =====================================================

@app.get("/api/v1/jobs")
def jobs(
    db: DB = Depends(get_db)
):

    demo_only()

    result = db.scalars(
        select(Job)
        .order_by(Job.due_at.desc())
        .limit(100)
    )

    return [
        {
            "id": job.id,
            "kind": job.kind,
            "object_id": job.object_id,
            "status": job.status,
            "attempts": job.attempts,
            "error": job.error,
            "due_at": ts(job.due_at)
        }
        for job in result
    ]


# =====================================================
# SERVE REACT FRONTEND
# =====================================================

@app.get("/")
def home():

    built_frontend = (
        config.STATIC
        / "v2"
        / "index.html"
    )

    if built_frontend.exists():

        return FileResponse(
            built_frontend
        )

    return FileResponse(
        config.STATIC / "index.html"
    )


# =====================================================
# STATIC FILES
# =====================================================

app.mount(
    "/static",
    StaticFiles(
        directory=config.STATIC
    ),
    name="static"
)
