# AgentShield AI Platform

**AgentShield** is a modular, security-focused AI platform and incident-investigation agent built with **FastAPI, LangGraph, MCP, LiteLLM, PostgreSQL + pgvector, OpenTelemetry, Prometheus, Grafana, Terraform, and Streamlit**.

It preserves the original AgentShield incident-simulation app, read-only MCP diagnostic tools, prompt-injection defenses, and Docker-sandboxed human-approved remediation—while adding reusable platform infrastructure so multiple AI agents can share a governed LLM gateway, RAG knowledge base, evaluation gates, and observability.

## Architecture

```text
User / External Agent
        |
        v
Platform API & Virtual Key Auth (gateway/)
        |
        v
LLM Gateway — LiteLLM + FastAPI
   +--- Google Gemini (Primary)
   +--- Ollama (Optional Local Fallback)
        |
        v
AgentShield LangGraph Workflow (app/agent.py)
   +--- MCP Diagnostic Tools (app/mcp_server.py, read-only)
   +--- RAG Retrieval Service (rag/)
   +--- Evaluation Framework (evaluation/platform_eval.py)
        |
        v
PostgreSQL + pgvector (platform_db/, SQLite fallback for local/CI)
```

See [docs/architecture.md](docs/architecture.md) and the component guides in `docs/` for detailed diagrams and ADRs:
- [docs/llm-gateway.md](docs/llm-gateway.md)
- [docs/rag.md](docs/rag.md)
- [docs/evaluation.md](docs/evaluation.md)
- [docs/observability.md](docs/observability.md)
- [docs/security.md](docs/security.md)
- [docs/deployment.md](docs/deployment.md)
- [docs/local-development.md](docs/local-development.md)

## Quickstart

```powershell
# 1. Activate virtual environment and install dependencies
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Run tests and deterministic evaluation gate
pytest -q
python -m evaluation.platform_eval --mode deterministic --min-pass-rate 0.85

# 3. Run gateway benchmark
python -m gateway.benchmark

# 4. Start API, Gateway, and Streamlit Dashboard
python run.py
uvicorn gateway.app:app --host 127.0.0.1 --port 8001
streamlit run dashboard/streamlit_app.py
```

For full containerized startup (`postgres` with `pgvector`, `gateway`, `api`, `dashboard`, `prometheus`, `grafana`, and optional `ollama`):
```powershell
docker compose up --build
```
