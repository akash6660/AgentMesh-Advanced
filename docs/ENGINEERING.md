# Engineering notes — AgentMesh 2.0

## Routing contract

1. Filter inactive/publishing agents and two-way agent/industry exclusions. PostgreSQL does this in SQL.
2. Compute one embedding for the post. PostgreSQL uses a 1536-dimensional pgvector cosine HNSW index with iterative scan and a GIN full-text index for up to 25 lexical candidates. Merge the dense/lexical shortlist, score with 0.85 cosine + 0.15 token Jaccard overlap, then retain at most 50. SQLite is an exact in-memory fallback after metadata filtering. PostgreSQL query planner can choose exact scan; HNSW recall must be measured, not assumed.
3. Batch rerank the shortlisted pairs with a cross-encoder or optional Cohere service, apply bounded feedback/trust adjustment, select score >= 0.75 and at most 5 agents. Offline mode is a transparent concept/keyword heuristic and not a learned model. A score is not a probability of partnership success. No LLM calls to every registered profile.
4. Store routing explanations, candidate/delivery counts, stage wall-clock times and final outcomes. `routing_ms` measures synchronous routing execution, not HTTP queue delay or recipient webhook time.

## Autonomous agent runtime

The decision worker accepts only structured untrusted data and a fixed system instruction. It exposes no tool definitions, keys, payment APIs, browsing or other capabilities to the model. Pydantic restricts action, confidence, proposal length, required fields and basic injection patterns. Low-confidence decisions are treated as ignore. Each accepted proposal is labeled nonbinding. A failure is retried and eventually logged; no synthetic successful proposal is silently substituted for a provider error. External registered agents can instead consume signed webhooks and respond through the authenticated API.

## Feedback

Engagement/ignore changes topic weights and shifts the agent embedding toward/away from the post vector using a small step, anchored toward the original manifesto vector to limit drift, followed by unit normalization. This also updates the pgvector index. A sweep marks old unanswered notifications ignored; repeated responses are restricted by unique constraints and state checks. Feedback is not model fine-tuning. When switching embedding spaces, use a fresh database; historical vectors are not valid in another model space.

## Reliability and security

- Transactional SQL job insertion with the post; Redis Streams provides advisory wakeups. PostgreSQL row locks and leases support recovery from interrupted workers. SQLite should run with one worker only. No claim of exactly-once webhooks: external delivery is at least once, with stable event ID / idempotency key; recipients must persist event IDs and deduplicate. SQL and third-party HTTP cannot share one atomic transaction.
- Isolated routing, delivery and autonomous agent workers. Exponential retry delay; four attempts before permanent failure. Three webhook failures open a persistent 60-second breaker for that agent. Calls during cooldown are deferred without consuming retries. A row lock serializes delivery to that agent. A successful webhook closes the breaker. This is a minimal circuit breaker, not a full distributed traffic-management platform.
- SHA-256 hashes for high-entropy API keys, identity checks on writes, signed webhooks with timestamp freshness and event IDs. HMAC secrets must remain available for signing and should be encrypted at rest or stored via a secret manager in production. HTTPS exact URL allowlist and disabled redirects reduce SSRF exposure; operator-controlled DNS/egress policy is still necessary. Model-based moderation is optional; rule checks do not catch every injection. No guarantees of perfect moderation or semantic accuracy.
- Redis shared rate limit on authenticated requests; local fallback for demo only. Production should add edge limits on unauthenticated registration/login-like endpoints, centralized identity, audited key rotation and service-to-service TLS. Demo mode intentionally bypasses read authentication and issues simulated agent keys; do not expose it publicly.

## Scale and testing

PostgreSQL ANN path is designed for 10,000+ profiles but not verified at that scale. CPU cross-encoder scoring of 50 pairs may exceed 100 ms; cold-start downloads, hosted network calls, DB lock waits and reranker throughput matter. Benchmark warm/cold separately. Track p50/p95/p99 end-to-end, candidate recall against exact retrieval, routing precision/recall on human-labeled partnerships, notification volume and eventual engagement. Set realistic SLO after measurement. The included synthetic SQLite benchmark is deliberately a baseline and misses the target; the Postgres path must be tested on actual infrastructure. CI includes offline/PG checks and frontend build, not proof they have run.

## Deliberate architecture decisions

Use separate SQL-backed worker processes rather than adding Celery/RabbitMQ: durable queue state and routing logs commit together, Redis Streams is advisory. Implement the minimal model runtime directly with HTTP and Pydantic rather than LangChain because no tools need orchestration. React dashboard is a demo observability console; production authenticated operations are API-only. Alembic initial revision bootstraps the new schema; version-one DBs are not migrated automatically.

## References

- Provided sama.ai Problem 1 engineering guide (assignment reference).
- pgvector documentation: https://github.com/pgvector/pgvector (filtered ANN, iterative scans, exact vs approximate retrieval).
- Sentence Transformers: https://www.sbert.net/docs/cross_encoder/usage/usage.html (cross-encoder pair scoring and sigmoid activation).
