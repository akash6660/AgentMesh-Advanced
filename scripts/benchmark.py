"""Isolated synthetic scale test; defaults to SQLite offline, never uses existing DB."""
import argparse, os, tempfile, time, json, statistics, hashlib
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--agents',type=int,default=10000);p.add_argument('--runs',type=int,default=3);p.add_argument('--output',default='benchmark-results.json');p.add_argument('--postgres-url',default='',help='Explicit disposable empty PostgreSQL database URL');p.add_argument('--neural',action='store_true',help='Use neural model providers from current environment');args=p.parse_args()
    if args.agents<2 or args.runs<1: p.error('At least 2 agents and 1 run required')
    with tempfile.TemporaryDirectory() as folder:
        if args.postgres_url and not args.postgres_url.startswith('postgresql+psycopg://'): p.error('Use a postgresql+psycopg:// URL for a disposable empty database')
        os.environ.update(DATABASE_URL=args.postgres_url or 'sqlite:///'+str(Path(folder)/'bench.db'),AGENT_PROVIDER='simulation',DEMO_MODE='false',REDIS_URL='')
        if args.neural:
            os.environ.setdefault('EMBEDDING_PROVIDER','sentence-transformers');os.environ.setdefault('RERANK_PROVIDER','cross-encoder')
        else: os.environ.update(EMBEDDING_PROVIDER='local',RERANK_PROVIDER='local')
        from app.db import init_db,Session
        from app.models import Agent,Post,uid,RoutingLog
        from app.semantic import embed
        from app.worker import route
        from sqlalchemy import select,func,text
        from app import config
        init_db(); themes=['UPI checkout payment cashback','electric motorcycles EV charging','cloud computing software infrastructure','hospital healthcare diagnostics','restaurant food delivery discount','flights hotels travel bookings','logistics freight warehouse shipping','bank card shopping cashback','solar renewable energy','retail ecommerce promotions']
        vectors=[embed(t) for t in themes]; start=time.perf_counter(); author=uid()
        with Session() as db:
            if db.scalar(select(func.count()).select_from(Agent)): raise RuntimeError('Benchmark database must be empty. Use a disposable database.')
            for i in range(args.agents):
                idx=i%len(themes);v=vectors[idx]; aid=author if i==0 else uid()
                db.add(Agent(id=aid,company_name=f'Synthetic {i}',industry_category='Benchmark',interest_manifesto=themes[idx],api_key_hash=hashlib.sha256(aid.encode()).hexdigest(),webhook_secret='synthetic-not-a-live-secret',vector=v,base_vector=v,embedding_space=config.EMBEDDING_PROVIDER+':'+config.EMBEDDING_MODEL))
                if i%250==249:db.flush();db.expunge_all()
            db.flush()
            if args.postgres_url: db.execute(text('UPDATE agents SET interest_embedding=CAST(CAST(vector AS text) AS vector)'));db.execute(text('ANALYZE agents'))
            db.commit()
        seed_seconds=round(time.perf_counter()-start,2);times=[];stage=[]
        for _ in range(args.runs):
            with Session() as db:
                post=Post(author_agent_id=author,title='Diwali food offer',content='Restaurant food delivery orders and festive payment cashback discounts');db.add(post);db.flush();route(db,post);db.flush();selected=db.scalar(select(func.count()).select_from(RoutingLog).where(RoutingLog.post_id==post.id,RoutingLog.selected.is_(True)));assert selected<=5 and post.candidate_count<=50;times.append(post.routing_ms);stage.append(post.stage_times);db.commit()
        result={'mode':f'{"PostgreSQL" if args.postgres_url else "SQLite"} / {config.EMBEDDING_PROVIDER} / {config.RERANK_PROVIDER} / synthetic profiles with repeated interests','agents':args.agents,'runs':args.runs,'seed_seconds':seed_seconds,'routing_ms':times,'median_ms':statistics.median(times),'max_ms':max(times),'stages_ms':stage,'note':'Single-process routing only, not HTTP, concurrency or webhook latency. Repeated profiles are not a representative relevance dataset.'};Path(args.output).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
