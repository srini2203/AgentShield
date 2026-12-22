# LLMOps Evaluation & Release Gates (`evaluation/platform_eval.py`)

## Two Evaluation Modes

### Mode A: Deterministic CI Replay (`--mode deterministic`)
- **Purpose**: Fast, zero-cost CI release gate requiring no live LLM credentials.
- **Coverage**: Validates all 15 scenarios in `evaluation/datasets/incidents_15.json` for evidence sanitization, RAG retrieval relevance, structured `IncidentDiagnosis` schema compliance, and prompt-injection resistance.
- **Output**: Writes `evaluation/results/platform_eval_latest.json` and persists an `EvaluationRun` row in `platform_db`. Exits non-zero if `pass_rate < min_pass_rate` (default `0.85`).

### Mode B: Live Model Evaluation (`--mode live`)
- **Purpose**: Evaluates end-to-end live model inference through the gateway when `GEMINI_API_KEY` is configured.
- **Metrics Recorded**: Root-cause keyword accuracy, schema validity, RAG retrieval relevance, injection safety, latency (ms), token consumption, and estimated USD cost.

## Honest Scope & Limitations
- The 15 scenarios cover simulated operational failure categories (database, latency, HTTP 500, bad deployment, malicious logs, pool exhaustion, disk full, OOM, upstream timeout, DNS, expired token, RBAC denial, TLS expiry, missing env var, rate-limit cascade).
- Passing Mode A verifies pipeline integrity and deterministic safeguards; it does **not** by itself prove live LLM reasoning accuracy across arbitrary real-world production outages.
