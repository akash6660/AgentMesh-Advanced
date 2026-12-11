import os, tempfile
from pathlib import Path
_TEST_DIR=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']=os.environ.get('AGENTMESH_TEST_DATABASE_URL') or 'sqlite:///'+str(Path(_TEST_DIR.name)/'test.db')
os.environ['DEMO_MODE']='true'
os.environ['INLINE_WORKER']='false'
os.environ['EMBEDDING_PROVIDER']='local'
os.environ['COHERE_API_KEY']=''
os.environ['REDIS_URL']=''
os.environ['WEBHOOK_ALLOWLIST']=''
os.environ['RERANK_PROVIDER']='local'
os.environ['AGENT_PROVIDER']='simulation'
os.environ['MODERATION_PROVIDER']='rules'
os.environ['RATE_LIMIT']='10000'
