"""Real neural retrieval and reranking, plus explicitly selected offline mode."""
from functools import lru_cache
import math
import httpx
from . import config, heuristics
from .heuristics import concepts, norm, cosine

@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBEDDING_MODEL, trust_remote_code=False, device='cpu')

@lru_cache(maxsize=1)
def cross_encoder():
    import torch
    from sentence_transformers import CrossEncoder
    return CrossEncoder(config.RERANK_MODEL, activation_fn=torch.nn.Sigmoid(), device='cpu', max_length=512)

def validate_vector(v):
    v=[float(x) for x in v]
    if not v or len(v)>1536 or not any(v) or not all(math.isfinite(x) for x in v): raise ValueError('Invalid embedding')
    return norm(v+[0.]*(1536-len(v)))

def embed_many(texts):
    if not texts: return []
    if config.EMBEDDING_PROVIDER=='sentence-transformers':
        return [validate_vector(v) for v in encoder().encode(texts,normalize_embeddings=True,batch_size=32,show_progress_bar=False)]
    if config.EMBEDDING_PROVIDER=='openai':
        if not config.OPENAI_API_KEY: raise RuntimeError('OPENAI_API_KEY required')
        response=httpx.post('https://api.openai.com/v1/embeddings',headers={'Authorization':'Bearer '+config.OPENAI_API_KEY},json={'model':config.EMBEDDING_MODEL,'input':texts,'dimensions':1536},timeout=30)
        response.raise_for_status(); return [validate_vector(x['embedding']) for x in sorted(response.json()['data'],key=lambda x:x['index'])]
    if config.EMBEDDING_PROVIDER=='local': return [heuristics.embed(t) for t in texts]
    raise ValueError('Unknown embedding provider')

def embed(text): return embed_many([text])[0]

def rerank(post,candidates):
    if not candidates: return []
    if config.RERANK_PROVIDER=='local': return heuristics.rerank(post,candidates)
    if config.RERANK_PROVIDER=='cross-encoder':
        pairs=[(post, a.interest_manifesto) for a,_ in candidates]
        scores=list(cross_encoder().predict(pairs,batch_size=16,show_progress_bar=False))
    elif config.RERANK_PROVIDER=='cohere':
        if not config.COHERE_API_KEY: raise RuntimeError('COHERE_API_KEY required')
        r=httpx.post('https://api.cohere.com/v2/rerank',headers={'Authorization':'Bearer '+config.COHERE_API_KEY},json={'model':'rerank-v3.5','query':post,'documents':[a.interest_manifesto for a,_ in candidates],'top_n':len(candidates)},timeout=30)
        r.raise_for_status(); scores=[0.]*len(candidates)
        for x in r.json()['results']: scores[x['index']]=x['relevance_score']
    else: raise ValueError('Unknown rerank provider')
    result=[]
    for (a,dense),raw in zip(candidates,scores,strict=True):
        shared=concepts(post)&concepts(a.interest_manifesto)
        adjustment=sum(a.learning.get(k,0) for k in shared)/max(1,len(shared))
        score=max(0.,min(1.,(float(raw)+adjustment)*a.trust_score))
        result.append((a,dense,score,f'{config.RERANK_PROVIDER} score {float(raw):.3f}; preference adjustment {adjustment:+.3f}'))
    return result
