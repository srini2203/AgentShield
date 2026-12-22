# ADR-07: Centralized LiteLLM Gateway with Virtual API Keys

- **Status**: Accepted
- **Context**: Previously, `app/agent.py` instantiated `ChatGoogleGenerativeAI` directly using `GEMINI_API_KEY`. Scaling to multiple agents requires centralized routing, fallback, budgets, rate limiting, and usage accounting.
- **Decision**: Introduce `gateway/` using LiteLLM + FastAPI with SHA-256-hashed scoped virtual API keys, sliding-window RPM rate limits, token/spend budgets, exponential-backoff retries, and automatic Gemini -> Ollama fallback.
- **Consequences**: Agents never touch provider API keys directly; permissions and budgets are enforced centrally.
