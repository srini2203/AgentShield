# Documentation

This directory contains the technical documentation for the Enterprise AI Agent Platform.

## Start here

| Document | What it covers |
|---|---|
| [Architecture](architecture.md) | Platform components, boundaries, and request lifecycle |
| [API reference](api-reference.md) | AgentShield API and LLM Gateway endpoints, authentication, and example requests |
| [Configuration](configuration.md) | Environment variables, secrets, and local configuration |
| [Local development](local-development.md) | Python and Docker Compose development workflows |
| [Deployment](deployment.md) | Container stack, database setup, Terraform, and hosted-demo boundaries |
| [Operations runbook](operations-runbook.md) | Health checks, common failures, recovery, and operational checks |
| [LLM gateway](llm-gateway.md) | Virtual keys, model routing, budgets, retries, and fallback |
| [RAG pipeline](rag.md) | Document ingestion, chunking, embeddings, retrieval, and access controls |
| [Evaluation](evaluation.md) | Deterministic CI replay and live-model evaluation |
| [Security](security.md) | Trust boundaries, authentication, approval controls, and limitations |
| [Observability](observability.md) | Metrics, traces, dashboards, and privacy expectations |
| [Resume claim validation](resume-claims-validation.md) | Reproducible evidence and caveats for reported project measurements |

## Documentation principles

- Documentation describes the implementation currently present in the repository; planned capabilities are identified as planned.
- Benchmark results distinguish deterministic/mock-provider measurements from live model performance.
- The hosted Render configuration is a restricted demonstration deployment, not the complete Docker Compose platform deployment.
- Never publish API keys, database credentials, admin tokens, or unprotected observability interfaces.
