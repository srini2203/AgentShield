"""Prometheus metrics for LLM Gateway, AgentShield Agent, and RAG."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# Gateway metrics
GATEWAY_REQUESTS_TOTAL = Counter(
    "agentshield_gateway_requests_total",
    "Total LLM gateway inference requests",
    ["agent_id", "model", "provider", "status"],
)
GATEWAY_REQUEST_DURATION_SECONDS = Histogram(
    "agentshield_gateway_request_duration_seconds",
    "LLM gateway request latency in seconds",
    ["model", "provider"],
)
GATEWAY_PROVIDER_ERRORS_TOTAL = Counter(
    "agentshield_gateway_provider_errors_total",
    "Total provider errors encountered by the LLM gateway",
    ["provider", "error_type"],
)
GATEWAY_RETRIES_TOTAL = Counter(
    "agentshield_gateway_retries_total",
    "Total provider retries executed by the LLM gateway",
    ["provider", "model"],
)
GATEWAY_FALLBACKS_TOTAL = Counter(
    "agentshield_gateway_fallbacks_total",
    "Total automatic model/provider fallback events",
    ["primary_model", "fallback_model"],
)
GATEWAY_RATE_LIMIT_REJECTIONS_TOTAL = Counter(
    "agentshield_gateway_rate_limit_rejections_total",
    "Total requests rejected due to virtual key rate limits or budgets",
    ["agent_id", "reason"],
)
GATEWAY_TOKENS_TOTAL = Counter(
    "agentshield_gateway_tokens_total",
    "Total tokens consumed through the LLM gateway",
    ["agent_id", "model", "token_type"],
)
GATEWAY_ESTIMATED_COST_USD_TOTAL = Counter(
    "agentshield_gateway_estimated_cost_usd_total",
    "Total estimated inference cost in USD",
    ["agent_id", "model"],
)

# Agent metrics
AGENT_INVESTIGATIONS_TOTAL = Counter(
    "agentshield_agent_investigations_total",
    "Total incident investigations run by AgentShield",
    ["status"],
)
AGENT_INVESTIGATION_DURATION_SECONDS = Histogram(
    "agentshield_agent_investigation_duration_seconds",
    "End-to-end incident investigation duration in seconds",
    ["status"],
)
AGENT_MCP_TOOL_CALLS_TOTAL = Counter(
    "agentshield_agent_mcp_tool_calls_total",
    "Total MCP diagnostic tool invocations",
    ["tool_name", "status"],
)

# RAG metrics
RAG_RETRIEVAL_DURATION_SECONDS = Histogram(
    "agentshield_rag_retrieval_duration_seconds",
    "RAG vector similarity retrieval latency in seconds",
    ["backend"],
)
RAG_RETRIEVED_CHUNKS_COUNT = Histogram(
    "agentshield_rag_retrieved_chunks_count",
    "Number of chunks returned per RAG retrieval query",
    buckets=(0, 1, 2, 3, 5, 10, 20),
)
RAG_RETRIEVAL_FAILURES_TOTAL = Counter(
    "agentshield_rag_retrieval_failures_total",
    "Total RAG retrieval failures",
    ["backend"],
)


def metrics_response_bytes() -> tuple[bytes, str]:
    """Return Prometheus exposition payload and content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
