import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
def flag(name,default='false'): return os.getenv(name,default).lower()=='true'
DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///./agentmesh_v2.db')
DEMO_MODE=flag('DEMO_MODE','true')
EMBEDDING_PROVIDER=os.getenv('EMBEDDING_PROVIDER','sentence-transformers')
EMBEDDING_MODEL=os.getenv('EMBEDDING_MODEL','sentence-transformers/all-MiniLM-L6-v2' if EMBEDDING_PROVIDER=='sentence-transformers' else 'text-embedding-3-small' if EMBEDDING_PROVIDER=='openai' else 'concept-hash-v1')
RERANK_PROVIDER=os.getenv('RERANK_PROVIDER','cross-encoder')
RERANK_MODEL=os.getenv('RERANK_MODEL','cross-encoder/ms-marco-MiniLM-L6-v2')
AGENT_PROVIDER=os.getenv('AGENT_PROVIDER','simulation')
LLM_BASE_URL=os.getenv('LLM_BASE_URL','https://api.openai.com/v1').rstrip('/')
LLM_API_KEY=os.getenv('LLM_API_KEY','')
LLM_MODEL=os.getenv('LLM_MODEL','gpt-4o-mini')
OPENAI_API_KEY=os.getenv('OPENAI_API_KEY','')
COHERE_API_KEY=os.getenv('COHERE_API_KEY','')
MODERATION_PROVIDER=os.getenv('MODERATION_PROVIDER','rules')
WEBHOOK_ALLOWLIST={x.strip() for x in os.getenv('WEBHOOK_ALLOWLIST','').split(',') if x.strip()}
REDIS_URL=os.getenv('REDIS_URL','')
INLINE_WORKER=flag('INLINE_WORKER','true')
STATIC=Path(__file__).parent/'static'
TOP_K=50
MAX_TARGETS=5
THRESHOLD=.75
RATE_LIMIT=int(os.getenv('RATE_LIMIT','120'))
FEEDBACK_ALPHA=.04
IGNORE_AFTER_SECONDS=int(os.getenv('IGNORE_AFTER_SECONDS','86400'))
