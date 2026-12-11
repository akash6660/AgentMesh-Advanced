# Verification report

## Executed locally

- `python -m pytest -q`: **16 passed**. Offline default test configuration uses SQLite, no external providers. Tests include original nine scenarios, plus neural adapter shape using a fake encoder, structured LLM JSON using mocked HTTP, end-to-end decision job using a mocked decision, vector feedback shift, rate limiting, abandoned lease recovery and persistent circuit breaker with simulated transport errors.
- Python `compileall`, legacy JavaScript `node --check`, Vite config JavaScript syntax check: passed.
- React JSX transpilation with locally installed TypeScript compiler: passed without dependency resolution. This does not establish build or browser success.
- Alembic initial migration on fresh SQLite: passed.
- Compose YAML parsed successfully; Docker Compose execution not available.
- Actual 10,000 synthetic SQLite profiles with offline concept/hash matching, 3 sequential runs: 5121.69, 3691.94, 5207.35 ms; median 5121.69 ms. **Sub-second target not met in this baseline.** See `benchmark-offline.json`. This does not test PostgreSQL HNSW, neural inference, network delivery, concurrency or real-world relevance.

## Not executed / blockers

- npm install failed due to DNS resolution of registry.npmjs.org (EAI_AGAIN). No package lock generated and no Vite production bundle or real browser interaction verified. Run `npm install && npm run build` yourself or through CI.
- No Docker executable / PostgreSQL / Redis server in this environment. Compose services and real HNSW/GIN query path remain unverified; a CI job and disposable DB benchmark are included.
- No model weights, neural dependency installation, hosted AI credentials or verified live inference. Neural and LLM adapter tests use mocks. Use `scripts.acceptance` with actual providers. Real reranker performance/threshold and PhonePe precision must be confirmed before submission.
- No public hosting or official enterprise webhooks tested. Webhook retries and HMAC checked locally with synthetic data.
- No load/concurrency or penetration-test results. Locust sample and benchmark are tools to obtain measurements, not evidence of results.

## Submission verification

Run the full AI acceptance check, Docker/PG CI, React build and manual UI flow. Capture actual screenshots and timing from your machine; report unsuccessful acceptance checks and remediate with calibrated relevance data/model selection. Keep the ZIP's claims aligned with what you personally verify.
