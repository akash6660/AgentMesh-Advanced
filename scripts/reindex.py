"""Stop API/workers before changing model configuration; then run this command."""
from sqlalchemy import select
from app.db import Session, init_db
from app.models import Agent
from app.semantic import embed_many
from app.worker import sync_vector
from app import config

def main():
    init_db()
    with Session() as db:
        agents=db.scalars(select(Agent).order_by(Agent.id)).all()
        for start in range(0,len(agents),32):
            batch=agents[start:start+32]
            for a,v in zip(batch,embed_many([a.interest_manifesto for a in batch]),strict=True):
                a.vector=v;a.base_vector=v;a.learning={};a.embedding_space=config.EMBEDDING_PROVIDER+':'+config.EMBEDDING_MODEL
                sync_vector(db,'agents','interest_embedding',a)
        db.commit()
        print(f'Reindexed {len(agents)} profiles; historical scores unchanged.')
if __name__=='__main__': main()
