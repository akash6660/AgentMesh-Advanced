"""Check actual routing and LLM outcomes against a running DEMO_MODE instance."""
import argparse, time, json, httpx

def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://localhost:8000');p.add_argument('--timeout',type=int,default=180);p.add_argument('--require-neural',action='store_true');p.add_argument('--require-llm',action='store_true');args=p.parse_args()
    with httpx.Client(base_url=args.url,timeout=30) as c:
        def get(path): r=c.get(path);r.raise_for_status();return r.json()
        h=get('/health');assert h['demo_mode'],'Run only against a demo network'
        if args.require_neural: assert h['embedding_provider']!='local' and h['reranker']!='local',h
        if args.require_llm: assert h['agent_provider']=='llm',h
        a=next(a for a in get('/api/v1/agents') if a['company_name']=='Swiggy')
        r=c.post('/api/v1/demo/agents/'+a['id']+'/key');r.raise_for_status();key=r.json()['api_key']
        r=c.post('/api/v1/posts',headers={'X-API-Key':key},json={'author_agent_id':a['id'],'title':'Diwali food delivery discount','content':'Swiggy is offering flat 5% off on all restaurant delivery orders above ₹300 during Diwali week.'});r.raise_for_status();pid=r.json()['id'];deadline=time.monotonic()+args.timeout
        while time.monotonic()<deadline:
            d=get('/api/v1/posts/'+pid)
            if d['status']=='FAILED': raise RuntimeError('Routing failed. See event logs.')
            if d['status']=='ROUTED' and not any(x['status']=='PENDING' for x in d['routing']):
                if not args.require_llm or all(x['status']!='NOTIFIED' for x in d['routing'] if x['selected']): break
            time.sleep(1)
        else: raise RuntimeError('Acceptance timeout')
        print(json.dumps({'health':h,'result':d},indent=2,ensure_ascii=False));selected={x['company_name'] for x in d['routing'] if x['selected']};assert len(selected)<=5 and all(x['rerank_score']>=.75 for x in d['routing'] if x['selected']);assert 'PhonePe' in selected,'PhonePe not selected: evaluate model quality / threshold calibration';assert 'Bajaj Auto' not in selected,'Bajaj Auto selected: evaluate precision';
        if args.require_llm: assert any(x['decision'].get('provider')=='llm' for x in d['routing']),'No completed LLM decision'
        print('Acceptance checks passed.')
if __name__=='__main__':main()
