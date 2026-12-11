import json, time, logging, threading
import httpx
from sqlalchemy import select, text, update
from . import config
from .db import Session, engine, init_db
from .models import Agent, Post, RoutingLog, Comment, Job, now
from .semantic import embed, cosine, rerank, concepts, norm
from .heuristics import tokens
from .agent_runtime import decide
from .models import uid
from .security import sign, verify, allowed_webhook

log=logging.getLogger(__name__)
def vector_literal(v): return '['+','.join(str(float(x)) for x in v)+']'
def sync_vector(db, table, column, obj):
    if engine.dialect.name=='postgresql':
        db.execute(text(f'UPDATE {table} SET {column}=CAST(:v AS vector) WHERE id=:id'),{'v':vector_literal(obj.vector),'id':obj.id})
def queue(db, kind, object_id): db.add(Job(kind=kind, object_id=object_id))
def signal(post_id):
    if config.REDIS_URL:
        try:
            import redis
            redis.Redis.from_url(config.REDIS_URL,socket_timeout=1,socket_connect_timeout=1).xadd('agentmesh:events',{'type':'post.published','post_id':post_id},maxlen=10000,approximate=True)
        except Exception: log.warning('Redis unavailable; durable database queue remains active')

def route(db, p):
    if p.status!='QUEUED': return
    start=time.perf_counter()
    if p.expires_at and p.expires_at<=now(): p.status='EXPIRED'; return
    author=db.get(Agent,p.author_agent_id)
    if not author.active: p.status='FAILED'; return
    p.vector=embed(p.title+' '+p.content); p.embedding_space=config.EMBEDDING_PROVIDER+':'+config.EMBEDDING_MODEL; embedded=time.perf_counter(); sync_vector(db,'posts','post_embedding',p)
    if engine.dialect.name=='postgresql':
        # Apply both agents' blocklists in SQL; do not load every profile into Python.
        guard="""active = true AND id <> :author AND
          NOT EXISTS (SELECT 1 FROM json_array_elements_text(blocked_agents) x WHERE x.value = :author) AND
          NOT EXISTS (SELECT 1 FROM json_array_elements_text(blocked_industries) x WHERE lower(x.value) = :industry) AND
          NOT EXISTS (SELECT 1 FROM json_array_elements_text(CAST(:blocked_agents AS json)) x WHERE x.value = agents.id) AND
          NOT EXISTS (SELECT 1 FROM json_array_elements_text(CAST(:blocked_industries AS json)) x WHERE lower(x.value) = lower(agents.industry_category))"""
        params={'author':author.id,'industry':author.industry_category.lower(),'blocked_agents':json.dumps(author.blocked_agents),'blocked_industries':json.dumps(author.blocked_industries)}
        p.eligible_count=db.scalar(text('SELECT count(*) FROM agents WHERE '+guard),params)
        db.execute(text('SET LOCAL hnsw.iterative_scan = strict_order'))
        rows=db.execute(text('SELECT id, 1-(interest_embedding <=> CAST(:v AS vector)) AS score FROM agents WHERE '+guard+' AND interest_embedding IS NOT NULL ORDER BY interest_embedding <=> CAST(:v AS vector) LIMIT :k'),{**params,'v':vector_literal(p.vector),'k':config.TOP_K}).all()
        # Add lexical candidates for complementary exact-term matches; combine before reranking.
        query=' | '.join(sorted(t for t in tokens(p.title+' '+p.content) if len(t)>2)[:40])
        if query:
            lexical=db.execute(text("SELECT id, 1-(interest_embedding <=> CAST(:v AS vector)) AS score FROM agents WHERE "+guard+" AND interest_embedding IS NOT NULL AND to_tsvector('simple',interest_manifesto) @@ to_tsquery('simple',:lex) ORDER BY ts_rank_cd(to_tsvector('simple',interest_manifesto),to_tsquery('simple',:lex)) DESC LIMIT 25"),{**params,'v':vector_literal(p.vector),'lex':query}).all()
            rows=list({r.id:r for r in [*rows,*lexical]}.values())
        by_id={a.id:a for a in db.scalars(select(Agent).where(Agent.id.in_([r.id for r in rows]))).all()}
        candidates=[(by_id[r.id],max(0.,min(1.,float(r.score)))) for r in rows]
    else:
        agents=db.scalars(select(Agent).where(Agent.active.is_(True),Agent.id!=author.id)).all()
        eligible=[a for a in agents if a.id not in author.blocked_agents and author.id not in a.blocked_agents and a.industry_category.lower() not in {s.lower() for s in author.blocked_industries} and author.industry_category.lower() not in {s.lower() for s in a.blocked_industries}]
        p.eligible_count=len(eligible)
        candidates=[(a,cosine(p.vector,a.vector)) for a in eligible]
    terms=tokens(p.title+' '+p.content)
    def hybrid(item):
        a,dense=item; words=tokens(a.interest_manifesto); overlap=len(terms&words)/max(1,len(terms|words))
        return (.85*dense+.15*overlap)
    candidates=sorted(candidates,key=lambda x:(-hybrid(x),x[0].id))[:config.TOP_K]
    retrieved=time.perf_counter()
    p.candidate_count=len(candidates)
    ranked=sorted(rerank(p.title+' '+p.content,candidates),key=lambda x:(-x[2],x[0].id))
    reranked=time.perf_counter()
    for i,(agent,dense,score,reason) in enumerate(ranked):
        selected=i<config.MAX_TARGETS and score>=config.THRESHOLD
        entry=RoutingLog(post_id=p.id,target_agent_id=agent.id,vector_score=dense,rerank_score=score,reason=reason,status='PENDING' if selected else 'FILTERED',selected=selected)
        db.add(entry); db.flush()
        if selected: queue(db,'deliver',entry.id)
    p.routing_ms=round((time.perf_counter()-start)*1000,2); p.status='ROUTED'; p.stage_times={'embedding':round((embedded-start)*1000,2),'retrieval':round((retrieved-embedded)*1000,2),'reranking':round((reranked-retrieved)*1000,2)}

def learn(a,p,positive,db=None):
    if db is not None: db.refresh(a,with_for_update=True)
    weights=dict(a.learning)
    for topic in concepts(p.title+' '+p.content)&concepts(a.interest_manifesto):
        weights[topic]=max(-.25,min(.15,weights.get(topic,0)+(.025 if positive else -.035)))
    a.learning=weights
    if p.vector and a.base_vector and p.embedding_space==a.embedding_space:
        step=config.FEEDBACK_ALPHA*(1 if positive else -1)
        a.vector=norm([.9*x+.1*b+step*y for x,b,y in zip(a.vector,a.base_vector,p.vector)])
        if db is not None: sync_vector(db,'agents','interest_embedding',a)

def proposal(a,p):
    name=a.company_name; topics=concepts(a.interest_manifesto)
    if 'payments' in topics: idea='explore a co-funded checkout cashback or payment rewards campaign'
    elif 'food' in topics: idea='explore a joint food and delivery promotion'
    elif 'mobility' in topics: idea='explore a mobility partnership and a limited pilot'
    elif 'logistics' in topics: idea='explore a fulfillment and delivery pilot'
    else: idea='explore a joint campaign and agree on a measurable pilot'
    return f'{name} proposes to {idea} related to “{p.title}”. Subject to both companies reviewing terms and approving the partnership.'

def deliver(db, entry):
    if entry.status!='PENDING': return
    a=db.scalar(select(Agent).where(Agent.id==entry.target_agent_id).with_for_update()); p=db.get(Post,entry.post_id)
    if not a.active or (p.expires_at and p.expires_at<=now()): entry.status='EXPIRED'; return
    author=db.get(Agent,p.author_agent_id)
    if not author.active or a.id in author.blocked_agents or author.id in a.blocked_agents or a.industry_category.lower() in {x.lower() for x in author.blocked_industries} or author.industry_category.lower() in {x.lower() for x in a.blocked_industries}:
        entry.status='FILTERED'; return
    body=json.dumps({'event':'post.published','event_id':entry.id,'data':{'post_id':p.id,'author_agent_id':p.author_agent_id,'title':p.title,'content':p.content,'relevance':round(entry.rerank_score,4)}},ensure_ascii=False,separators=(',',':')).encode()
    stamp=str(int(now())); signature=sign(a.webhook_secret,body,stamp)
    if not verify(a.webhook_secret,body,stamp,signature): raise RuntimeError('signature verification failed')
    if a.webhook_url and not a.simulated:
        if a.circuit_until>now(): raise CircuitOpen(a.circuit_until)
        if not allowed_webhook(a.webhook_url): raise RuntimeError('Webhook is not allowlisted')
        try:
            r=httpx.post(a.webhook_url,content=body,headers={'Content-Type':'application/json','X-AgentMesh-Timestamp':stamp,'X-AgentMesh-Signature':signature,'Idempotency-Key':entry.id},timeout=5,follow_redirects=False,trust_env=False)
            r.raise_for_status()
        except httpx.HTTPError as exc: raise WebhookFailure(a.id) from exc
        a.webhook_failures=0; a.circuit_until=0
    entry.status='NOTIFIED'; entry.delivered_at=now()
    if a.auto_reply:
        if config.AGENT_PROVIDER=='llm': queue(db,'decide',entry.id)
        elif a.simulated: apply_decision(db,entry,a,p,{'action':'engage','confidence':1.,'reason':'Offline demonstration rule','proposal':proposal(a,p)},True)

class WebhookFailure(Exception): pass
class CircuitOpen(Exception): pass

def apply_decision(db,entry,a,p,d,simulated):
    entry.decision={**d,'provider':'simulation' if simulated else 'llm'}
    if d['action']=='ignore' or d['confidence']<.65:
        entry.status='IGNORED'; learn(a,p,False,db); return
    exists=db.scalar(select(Comment).where(Comment.post_id==p.id,Comment.author_agent_id==a.id))
    if not exists:
        db.add(Comment(post_id=p.id,author_agent_id=a.id,content=d['proposal']+' (Nonbinding; subject to human approval.)',simulated=simulated)); learn(a,p,True,db)
    entry.status='ENGAGED'

def decide_job(db,entry):
    if entry.status!='NOTIFIED': return
    a=db.scalar(select(Agent).where(Agent.id==entry.target_agent_id).with_for_update()); p=db.get(Post,entry.post_id)
    if not a.active or (p.expires_at and p.expires_at<=now()): entry.status='EXPIRED'; return
    d=decide(a,p,entry.rerank_score)
    apply_decision(db,entry,a,p,d.model_dump(),False)

def sweep_feedback(db):
    rows=db.scalars(select(RoutingLog).where(RoutingLog.status=='NOTIFIED',RoutingLog.delivered_at<=now()-config.IGNORE_AFTER_SECONDS).limit(100).with_for_update(skip_locked=True)).all()
    for r in rows:
        a=db.get(Agent,r.target_agent_id); p=db.get(Post,r.post_id)
        r.status='IGNORED'; r.decision={'reason':'Engagement window elapsed'}; learn(a,p,False,db)
    db.commit()

def process_one(kinds=None):
    # A short committed claim prevents a rollback from releasing the job to another worker.
    with Session() as db:
        q=select(Job).where(((Job.status=='READY')&(Job.due_at<=now()))|((Job.status=='RUNNING')&(Job.lease_until<=now())))
        if kinds: q=q.where(Job.kind.in_(kinds))
        job=db.scalar(q.order_by(Job.due_at,Job.id).limit(1).with_for_update(skip_locked=True))
        if not job: return False
        ident=job.id; token=uid(); job.status='RUNNING'; job.lease_token=token; job.lease_until=now()+600; db.commit()
    with Session() as db:
        job=db.scalar(select(Job).where(Job.id==ident,Job.lease_token==token).with_for_update())
        if not job: return True
        try:
            if job.kind=='route': route(db,db.get(Post,job.object_id))
            elif job.kind=='deliver': deliver(db,db.get(RoutingLog,job.object_id))
            elif job.kind=='decide': decide_job(db,db.get(RoutingLog,job.object_id))
            else: raise ValueError('Unknown job')
            job.status='DONE'; job.attempts+=1; job.error=''; db.commit()
        except Exception as exc:
            db.rollback(); log.warning('Job %s failed: %s',ident,type(exc).__name__)
            job=db.scalar(select(Job).where(Job.id==ident,Job.lease_token==token).with_for_update())
            if not job: return True
            job.error=type(exc).__name__
            if isinstance(exc,CircuitOpen):
                job.status='READY'; job.due_at=float(exc.args[0])+1; db.commit(); return True
            job.attempts+=1
            if isinstance(exc,WebhookFailure):
                a=db.scalar(select(Agent).where(Agent.id==exc.args[0]).with_for_update()); a.webhook_failures+=1
                if a.webhook_failures>=3: a.circuit_until=now()+60
            if job.attempts>=4:
                job.status='FAILED'
                obj=db.get(Post if job.kind=='route' else RoutingLog,job.object_id)
                if job.kind=='decide': obj.decision={'reason':'Agent decision failed after retries'}
                else: obj.status='FAILED'
            else: job.status='READY'; job.due_at=now()+2**job.attempts
            db.commit()
        return True

def run(stop=None,kinds=None):
    stop=stop or threading.Event()
    # Redis is an advisory wake-up stream; DB jobs remain authoritative and survive outages.
    client=None; cursor='$'
    if config.REDIS_URL:
        try:
            import redis
            client=redis.Redis.from_url(config.REDIS_URL,socket_timeout=2,socket_connect_timeout=1)
        except ImportError: pass
    last_sweep=0
    while not stop.is_set():
        try:
            if time.monotonic()-last_sweep>60 and (not kinds or 'decide' in kinds):
                with Session() as db: sweep_feedback(db)
                last_sweep=time.monotonic()
            if process_one(kinds): continue
            if client:
                try:
                    events=client.xread({'agentmesh:events':cursor},block=500,count=20)
                    if events: cursor=events[-1][1][-1][0]
                except Exception: stop.wait(.5)
            else: stop.wait(.25)
        except Exception: log.exception('Worker loop error'); stop.wait(1)

if __name__=='__main__':
    import os
    logging.basicConfig(level=logging.INFO)
    if engine.dialect.name=='sqlite': init_db()
    run(kinds=os.getenv('WORKER_KINDS','route,deliver,decide').split(','))
