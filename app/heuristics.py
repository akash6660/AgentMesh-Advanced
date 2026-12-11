"""Explicitly offline concept/hash demo engine; no neural inference."""
import math, re, hashlib

CONCEPTS = {
 'payments': 'upi payment payments fintech card cards cashback wallet checkout transaction merchant banking bank digital payment',
 'commerce': 'ecommerce e-commerce shopping retail marketplace seller sales order orders purchase consumer online store',
 'food': 'food meals restaurant dining delivery swiggy groceries grocery takeaway kitchen',
 'promotion': 'discount discounts offer offers festival festive diwali promotion promotions coupon loyalty cashback reward rewards deal sale campaign',
 'mobility': 'vehicle vehicles automotive automobile electric ev car cars scooter motorcycle bike mobility charging fleet',
 'logistics': 'shipping logistics warehouse courier parcel freight fulfillment distribution supply chain',
 'credit': 'credit lending loan loans finance financing emi insurance mortgage',
 'technology': 'software cloud api saas cybersecurity infrastructure ai data analytics enterprise technology',
 'travel': 'travel flight flights hotel hotels tourism holiday booking hospitality',
 'health': 'health healthcare medicine hospital pharmacy wellness diagnostics',
 'energy': 'energy solar electricity power battery renewable sustainability',
}
KEYS=list(CONCEPTS)
WORDS={k:set(re.findall(r'[a-z0-9]+',v)) for k,v in CONCEPTS.items()}
def tokens(s): return set(re.findall(r'[a-z0-9]+',s.lower()))
def concepts(s):
    t=tokens(s); return {k for k,w in WORDS.items() if t&w}
def norm(v):
    d=math.sqrt(sum(x*x for x in v)) or 1
    return [x/d for x in v]
def embed(s):
    v=[0.0]*1536
    for k in concepts(s): v[KEYS.index(k)]=3.0
    for w in tokens(s):
        if len(w)>2: v[len(KEYS)+int(hashlib.sha256(w.encode()).hexdigest()[:8],16)%(1536-len(KEYS))]+=0.35
    return norm(v)
def cosine(a,b): return max(0.,min(1.,sum(x*y for x,y in zip(a,b))))

def rerank(post, candidates):
    p=concepts(post); out=[]
    for a,dense in candidates:
        q=concepts(a.interest_manifesto); shared=p&q
        # Complementary payment/merchant and food/commerce promotions count as a partnership signal.
        complement=('payments' in q and bool(p&{'food','commerce'}) and 'promotion' in p)
        coverage=len(shared)/max(1,min(len(p),len(q)))
        substantive=bool(shared-{'promotion'})
        score=(0.49+0.30*coverage+0.18*dense+ (0.09 if complement else 0)) if (substantive or complement) else min(0.64,0.18+0.50*dense+0.12*coverage)
        if not shared and not complement: score=min(score,0.49)
        if shared: score+=sum(a.learning.get(k,0) for k in shared)/len(shared)
        score=max(0.,min(1.,score*a.trust_score))
        reason='Shared topics: '+(', '.join(sorted(shared)) or 'none')+ ('; complementary payment partnership' if complement else '')
        out.append((a,dense,score,reason))
    return out
