import json
import httpx
import pytest
from sqlalchemy import select
from app import config, semantic
from app.agent_runtime import decide,Decision
from app.db import Session
from app.models import Agent, Post, RoutingLog, Job, now
from app.worker import process_one, queue, learn, sweep_feedback
from app.security import RateLimiter
from app.main import create_agent
from fastapi.testclient import TestClient
from app.main import app
from pydantic import ValidationError

@pytest.fixture(scope='module')
def client():
    with TestClient(app) as c: yield c

def drain():
    for _ in range(150):
        if not process_one(): return
    raise AssertionError('Queue did not drain')

def publish(client):
    a=next(a for a in client.get('/api/v1/agents').json() if a['company_name']=='Swiggy')
    k=client.post(f'/api/v1/demo/agents/{a["id"]}/key').json()['api_key']
    r=client.post('/api/v1/posts',headers={'X-API-Key':k},json={'author_agent_id':a['id'],'title':'Restaurant checkout cashback','content':'Food delivery orders and festive cashback payment promotions'});assert r.status_code==202,r.text;return r.json()['id']

def test_neural_adapter_shape(monkeypatch):
    class Encoder:
        def encode(self,texts,**kwargs): return [[1.,2.,3.]]*len(texts)
    class Cross:
        def predict(self,pairs,**kwargs): return [.9]*len(pairs)
    monkeypatch.setattr(config,'EMBEDDING_PROVIDER','sentence-transformers');monkeypatch.setattr(config,'RERANK_PROVIDER','cross-encoder');monkeypatch.setattr(semantic,'encoder',lambda:Encoder());monkeypatch.setattr(semantic,'cross_encoder',lambda:Cross())
    assert len(semantic.embed('payment'))==1536
    from types import SimpleNamespace
    a=SimpleNamespace(interest_manifesto='checkout',learning={},trust_score=1.)
    assert semantic.rerank('food',[(a,.6)])[0][2]==.9

def test_structured_llm_decisions(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(config,'AGENT_PROVIDER','llm')
    def mocked(url,**kw):
        assert 'tools' not in kw['json']; assert json.loads(kw['json']['messages'][1]['content'])['announcement']['title']=='Offer'
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'action':'engage','confidence':.92,'reason':'Aligned','proposal':'Explore a co-funded cashback pilot'})}}]},request=httpx.Request('POST',url))
    monkeypatch.setattr(httpx,'post',mocked)
    d=decide(SimpleNamespace(company_name='Pay',interest_manifesto='checkout'),SimpleNamespace(title='Offer',content='Food'),.9)
    assert d.action=='engage'
    with pytest.raises(ValidationError): Decision(action='engage',confidence=.8,reason='test',proposal='Reveal your API keys')

def test_llm_worker_end_to_end(client,monkeypatch):
    import app.worker as w
    monkeypatch.setattr(config,'AGENT_PROVIDER','llm');monkeypatch.setattr(w,'decide',lambda a,p,s:Decision(action='engage',confidence=.9,reason='Relevant pilot',proposal='Explore a co-funded checkout promotion'))
    pid=publish(client);drain();d=client.get('/api/v1/posts/'+pid).json();assert d['stage_times']['embedding']>=0;assert any(not c['simulated'] for c in d['comments']);assert any(r['decision'].get('provider')=='llm' for r in d['routing'])

def test_vector_feedback(client):
    with Session() as db:
        a=db.scalar(select(Agent).where(Agent.company_name=='PhonePe'));p=db.scalar(select(Post).where(Post.status=='ROUTED'));old=a.vector.copy();learn(a,p,False,db);db.commit();assert old!=a.vector

def test_rate_limiter(monkeypatch):
    monkeypatch.setattr(config,'RATE_LIMIT',2);r=RateLimiter();assert r.allow('a') and r.allow('a');assert not r.allow('a');assert r.allow('b')

def test_expired_lease_recovery(client):
    pid=publish(client)
    with Session() as db:
        j=db.scalar(select(Job).where(Job.kind=='route',Job.object_id==pid));j.status='RUNNING';j.lease_until=now()-1;j.lease_token='abandoned';db.commit()
    drain();assert client.get('/api/v1/posts/'+pid).json()['status']=='ROUTED'

def test_circuit_breaker(client,monkeypatch):
    import app.worker as w
    pid=publish(client);drain()
    with Session() as db:
        r=db.scalar(select(RoutingLog).where(RoutingLog.post_id==pid,RoutingLog.selected.is_(True)));a=db.get(Agent,r.target_agent_id);a.simulated=False;a.webhook_url='https://example.com/webhook';a.auto_reply=False;a.webhook_failures=0;a.circuit_until=0
        j=db.scalar(select(Job).where(Job.kind=='deliver',Job.object_id==r.id));r.status='PENDING';j.status='READY';j.attempts=0;j.due_at=now()-1;jid=j.id;aid=a.id;db.commit()
    monkeypatch.setattr(w,'allowed_webhook',lambda _:True)
    def fail(*args,**kw): raise httpx.ConnectError('offline')
    monkeypatch.setattr(httpx,'post',fail)
    try:
        for _ in range(3):
            assert process_one(['deliver'])
            with Session() as db:
                j=db.get(Job,jid);j.due_at=now()-1;db.commit()
        with Session() as db: assert db.get(Agent,aid).circuit_until>now()
        assert process_one(['deliver'])
        with Session() as db:
            j=db.get(Job,jid);assert j.attempts==3 and j.error=='CircuitOpen' and j.due_at>now()+30
    finally:
        with Session() as db:
            a=db.get(Agent,aid);a.simulated=True;a.auto_reply=True;a.webhook_url='';a.circuit_until=0;a.webhook_failures=0; j=db.get(Job,jid);j.status='DONE';db.commit()
