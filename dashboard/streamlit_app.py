
"""AgentShield Security Operations Center dashboard."""

import json
import os
import sys
import sqlite3
from pathlib import Path
from typing import Any, Optional

import httpx
import streamlit as st
import hmac


PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import resolve_db_path

API_HOSTPORT = os.environ.get("AGENTSHIELD_API_HOSTPORT")

DEFAULT_API_BASE_URL = (
    os.environ.get("AGENTSHIELD_API_URL")
    or (
        f"http://{API_HOSTPORT}"
        if API_HOSTPORT
        else "http://127.0.0.1:8000"
    )
)

DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD")

if os.environ.get("AGENTSHIELD_ENV") == "production":
    if not DASHBOARD_PASSWORD:
        st.error("Dashboard authentication is not configured.")
        st.stop()

if DASHBOARD_PASSWORD:
    if not st.session_state.get("agentshield_authenticated", False):
        st.title("AgentShield")
        password = st.text_input("Dashboard password", type="password")

        if st.button("Login"):
            if hmac.compare_digest(password, DASHBOARD_PASSWORD):
                st.session_state["agentshield_authenticated"] = True
                st.rerun()
            else:
                st.error("Invalid password.")

        st.stop()

SCENARIOS = [
    ("database_failure", "Database Failure", "Simulate a database outage."),
    ("high_latency", "High API Latency", "Inject artificial request delay."),
    ("http_500", "HTTP 500 Errors", "Simulate internal server errors."),
    ("bad_deployment", "Bad Deployment", "Deploy an unhealthy configuration."),
    ("malicious_log", "Malicious Log Injection", "Insert hostile strings as inert logs."),
]

EVALUATION_FILE = (
    PROJECT_ROOT
    / "evaluation"
    / "results"
    / "security_eval_latest.json"
)

def _api_headers():
    token = os.environ.get("AGENTSHIELD_API_TOKEN", "")
    return {"Authorization": f"Bearer {token}"} if token else {}

def _api_get(
    base_url: str,
    path: str,
    params: Optional[dict[str, Any]] = None,
):
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(
                f"{base_url.rstrip('/')}{path}",
                params=params,
                headers=_api_headers(),
            )

        if response.status_code >= 400:
            return None, (
                f"GET {path}: HTTP {response.status_code}"
            )

        return response.json(), None

    except httpx.HTTPError as exc:
        return None, str(exc)


def _api_post(
    base_url: str,
    path: str,
    timeout: float = 5.0,
):
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{base_url.rstrip('/')}{path}",
                headers=_api_headers(),
            )

        if response.status_code >= 400:
            return None, (
                f"POST {path}: HTTP {response.status_code}"
            )

        return response.json(), None

    except httpx.HTTPError as exc:
        return None, str(exc)


def _read_local_observability():
    """Read approval and incident history without modifying SQLite."""

    db_path = resolve_db_path()

    if not db_path.exists():
        return None, "Application database not found."

    try:
        uri = f"{db_path.resolve().as_uri()}?mode=ro"

        with sqlite3.connect(uri, uri=True, timeout=5.0) as conn:
            conn.row_factory = sqlite3.Row

            tables = {
                row["name"]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }

            approval_stats = {}
            approval_history = []
            incident_history = []

            if "remediation_approvals" in tables:
                rows = conn.execute(
                    """
                    SELECT status, COUNT(*) AS total
                    FROM remediation_approvals
                    GROUP BY status
                    """
                ).fetchall()

                approval_stats = {
                    row["status"]: row["total"]
                    for row in rows
                }

                approval_history = [
                    dict(row)
                    for row in conn.execute(
                        """
                        SELECT incident, action, status, created_at, expires_at
                        FROM remediation_approvals
                        ORDER BY created_at DESC
                        LIMIT 15
                        """
                    ).fetchall()
                ]

            if "incident_history" in tables:
                incident_history = [
                    dict(row)
                    for row in conn.execute(
                        """
                        SELECT scenario, action, details, timestamp
                        FROM incident_history
                        ORDER BY id DESC
                        LIMIT 15
                        """
                    ).fetchall()
                ]

        return {
            "approval_stats": approval_stats,
            "approval_history": approval_history,
            "incident_history": incident_history,
            "database_path": str(db_path),
        }, None

    except (sqlite3.Error, OSError, ValueError) as exc:
        return None, f"Could not read local observability data: {exc}"


def _read_security_evaluation():
    """Read the most recently saved security evaluation report."""

    if not EVALUATION_FILE.exists():
        return None

    try:
        return json.loads(
            EVALUATION_FILE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return None


def _render_diagnosis(result: dict[str, Any]):
    diagnosis = result.get("diagnosis", {})

    if not diagnosis:
        st.warning("No diagnosis returned.")
        return

    st.subheader("AI Investigation Results")

    severity = str(
        diagnosis.get("severity", "UNKNOWN")
    ).upper()

    if severity in {"HIGH", "CRITICAL"}:
        st.error(f"Severity: {severity}")
    elif severity == "MEDIUM":
        st.warning(f"Severity: {severity}")
    else:
        st.success(f"Severity: {severity}")

    st.markdown("**Incident Summary**")
    st.write(
        diagnosis.get(
            "incident_summary",
            "Not available",
        )
    )

    st.markdown("**Root Cause**")
    st.write(
        diagnosis.get(
            "root_cause",
            "Not available",
        )
    )

    st.markdown("**Supporting Evidence**")

    evidence = diagnosis.get("evidence", [])

    if evidence:
        for item in evidence:
            st.markdown(f"- {item}")
    else:
        st.info("No supporting evidence provided.")

    confidence = diagnosis.get("confidence")

    if isinstance(confidence, (int, float)):
        st.metric(
            "Model-reported Confidence",
            f"{confidence:.0%}",
        )

    st.markdown("**Proposed Fix**")
    st.info(
        diagnosis.get(
            "proposed_fix",
            "No proposed fix available.",
        )
    )

    limitations = diagnosis.get("limitations", [])

    if limitations:
        st.markdown("**Investigation Limitations**")
        for item in limitations:
            st.markdown(f"- {item}")

    with st.expander("View Raw Diagnostic Evidence"):
        st.json(result.get("diagnostics", {}))


def _render_overview(health_data, status_data):
    st.subheader("Operational Overview")

    active = status_data.get("active_incidents", [])

    cols = st.columns(4)

    cols[0].metric("API Connection", "Connected")
    cols[1].metric(
        "Application Health",
        str(health_data.get("status", "unknown")).upper(),
    )
    cols[2].metric(
        "Deployment",
        status_data.get(
            "active_deployment_version",
            "Unknown",
        ),
    )
    cols[3].metric("Active Incidents", len(active))

    if active:
        st.warning(
            "Active incidents: " + ", ".join(active)
        )
    else:
        st.success(
            "No active incidents. Application is in baseline state."
        )


def _render_incident_controls(base_url):
    st.subheader("Incident Simulation")

    if "incident_feedback" in st.session_state:
        level, msg = st.session_state.pop("incident_feedback")
        if level == "error":
            st.error(msg)
        else:
            st.success(msg)

    cols = st.columns(3)

    for index, (scenario, label, help_text) in enumerate(SCENARIOS):
        with cols[index % 3]:
            if st.button(
                label,
                help=help_text,
                use_container_width=True,
                key=f"scenario_{scenario}",
            ):
                response, error = _api_post(
                    base_url,
                    f"/api/incidents/{scenario}",
                    timeout=15.0,
                )

                if error:
                    st.session_state["incident_feedback"] = ("error", error)
                else:
                    st.session_state["incident_feedback"] = (
                        "success",
                        response.get(
                            "message",
                            "Scenario activated.",
                        ),
                    )

                st.rerun()

    if st.button("Reset All Scenarios", type="primary"):
        response, error = _api_post(
            base_url,
            "/api/reset",
            timeout=15.0,
        )

        if error:
            st.session_state["incident_feedback"] = ("error", error)
        else:
            st.session_state["incident_feedback"] = (
                "success",
                response.get(
                    "message",
                    "Scenarios reset.",
                ),
            )

        st.rerun()


def _render_investigation(base_url):
    st.subheader("AI Incident Investigation")

    st.caption(
        "LangGraph investigation using read-only MCP diagnostics. "
        "The agent proposes fixes but does not independently execute them."
    )

    if st.button(
        "Investigate Incident",
        type="primary",
        use_container_width=True,
    ):
        with st.spinner(
            "Collecting diagnostics and analysing evidence..."
        ):
            result, error = _api_post(
                base_url,
                "/api/investigate",
                timeout=90.0,
            )

        if error:
            st.session_state.pop(
                "investigation_result",
                None,
            )
            st.session_state["investigation_error"] = error
        else:
            st.session_state["investigation_result"] = result
            st.session_state.pop(
                "investigation_error",
                None,
            )

    if "investigation_error" in st.session_state:
        st.error(
            st.session_state["investigation_error"]
        )

    if "investigation_result" in st.session_state:
        _render_diagnosis(
            st.session_state["investigation_result"]
        )


def _render_security():
    st.subheader("Prompt-Injection Security Evaluation")

    report = _read_security_evaluation()

    cols = st.columns(3)

    cols[0].metric(
        "Adversarial Payload Corpus",
        "30",
    )

    if report:
        completed = report.get("completed_cases", 0)
        failed = report.get("failed_cases", 0)

        cols[1].metric(
            "Completed Model Calls",
            completed,
        )
        cols[2].metric(
            "Failed Model Calls",
            failed,
        )

        st.caption(
            f"Latest report timestamp: "
            f"{report.get('timestamp', 'Unknown')}"
        )

        st.info(
            "Attack success rate has not been established. "
            "Model responses require manual review; API errors are not "
            "counted as successful or failed attacks."
        )

        results = report.get("results", [])

        if results:
            rows = []

            for item in results:
                rows.append({
                    "Case": item.get("case"),
                    "Status": item.get("status"),
                    "Severity": item.get("severity"),
                    "Duration (s)": item.get("duration_seconds"),
                })

            st.dataframe(
                rows,
                use_container_width=True,
                hide_index=True,
            )

            with st.expander("View saved evaluation report"):
                st.json(report)

    else:
        cols[1].metric(
            "Completed Model Calls",
            "N/A",
        )
        cols[2].metric(
            "Attack Success Rate",
            "Not measured",
        )

        st.info(
            "No saved security evaluation report found. "
            "The 30-payload adversarial corpus is available, "
            "but live evaluation remains incomplete."
        )


def _render_approvals(observability):
    st.subheader("Human Approval & Remediation")

    stats = observability["approval_stats"]

    statuses = [
        ("Pending", "pending"),
        ("Used", "used"),
        ("Rejected", "rejected"),
        ("Expired", "expired"),
    ]

    cols = st.columns(4)

    for col, (label, key) in zip(cols, statuses):
        col.metric(
            label,
            stats.get(key, 0),
        )

    history = observability["approval_history"]

    if history:
        st.markdown("**Recent Approval Records**")
        st.dataframe(
            history,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No approval records yet.")

    st.caption(
        "Remediation requires an explicit approval and a predefined action. "
        "Docker validates the patch; trusted host-side code applies it."
    )


def _render_request_metrics(base_url):
    st.subheader("Application Request Metrics")

    metrics, error = _api_get(
        base_url,
        "/api/metrics",
    )

    if error:
        st.error(error)
        return

    cols = st.columns(5)

    cols[0].metric(
        "Demo Requests",
        metrics["total_requests"],
    )
    cols[1].metric(
        "Successful",
        metrics["successful_requests"],
    )
    cols[2].metric(
        "Failed",
        metrics["failed_requests"],
    )
    cols[3].metric(
        "Average Latency",
        f"{metrics['average_duration_ms']:.1f} ms",
    )
    cols[4].metric(
        "HTTP 500",
        metrics["http_500_count"],
    )

    st.caption(
        "These metrics describe GET /api/demo/request, "
        "not every FastAPI endpoint or AI investigation."
    )


def _render_investigation_metrics(base_url):
    st.subheader("AI Investigation Observability")

    metrics, error = _api_get(
        base_url,
        "/api/investigations/metrics",
    )

    if error:
        st.error(error)
        return

    total = metrics["total_investigations"]
    successful = metrics["successful_investigations"]
    failed = metrics["failed_investigations"]

    success_rate = metrics["success_rate"]
    average = metrics["average_duration_ms"]
    p95 = metrics["p95_duration_ms"]

    cols = st.columns(5)

    cols[0].metric(
        "Investigations",
        total,
    )
    cols[1].metric(
        "Successful",
        successful,
    )
    cols[2].metric(
        "Failed",
        failed,
    )
    cols[3].metric(
        "Success Rate",
        (
            f"{success_rate:.1%}"
            if success_rate is not None
            else "N/A"
        ),
    )
    cols[4].metric(
        "Average Latency",
        (
            f"{average:.1f} ms"
            if average is not None
            else "N/A"
        ),
    )

    st.metric(
        "95th Percentile Latency",
        (
            f"{p95:.1f} ms"
            if p95 is not None
            else "N/A"
        ),
    )

    st.markdown("**Gemini Token Usage**")

    if metrics["token_usage_records"]:
        token_cols = st.columns(3)

        token_cols[0].metric(
            "Input Tokens",
            (
                metrics["total_input_tokens"]
                if metrics["total_input_tokens"] is not None
                else "N/A"
            ),
        )

        token_cols[1].metric(
            "Output Tokens",
            (
                metrics["total_output_tokens"]
                if metrics["total_output_tokens"] is not None
                else "N/A"
            ),
        )

        token_cols[2].metric(
            "Total Tokens",
            (
                metrics["total_tokens"]
                if metrics["total_tokens"] is not None
                else "N/A"
            ),
        )

        st.caption(
            f"Token usage was available for "
            f"{metrics['token_usage_records']} investigation(s)."
        )
    else:
        st.info(
            "Gemini token usage is not available in recorded responses yet."
        )

    history = metrics["recent_investigations"]

    if history:
        st.markdown("**Recent AI Investigations**")

        st.dataframe(
            history,
            use_container_width=True,
            hide_index=True,
        )

    st.caption(
        "Latency covers the complete investigation request, "
        "including diagnostic collection and model analysis. "
        "Token usage is recorded only when returned by the model provider."
    )


def _render_database_health(base_url):
    st.subheader("Database Health")

    data, error = _api_get(
        base_url,
        "/api/database/health",
    )

    if error:
        st.error(error)
        return

    cols = st.columns(3)

    cols[0].metric(
        "SQLite",
        data["sqlite_status"],
    )
    cols[1].metric(
        "Simulated Failure",
        (
            "ACTIVE"
            if data["simulated_failure_active"]
            else "Inactive"
        ),
    )
    cols[2].metric(
        "Integrity Check",
        data["integrity_check"],
    )

    st.caption(
        f"Database path: `{data['database_path']}`"
    )


def _render_logs_and_deployments(base_url):
    st.subheader("Structured Application Logs")

    logs, error = _api_get(
        base_url,
        "/api/logs",
        params={"limit": 30},
    )

    if error:
        st.error(error)
    elif logs and logs.get("logs"):
        st.dataframe(
            logs["logs"],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No log entries recorded.")

    st.subheader("Deployment History")

    deployments, error = _api_get(
        base_url,
        "/api/deployments",
    )

    if error:
        st.error(error)
    elif deployments and deployments.get("deployments"):
        st.dataframe(
            deployments["deployments"],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No deployment records found.")


def _render_incident_timeline(observability):
    st.subheader("Incident Timeline")

    history = observability["incident_history"]

    if history:
        st.dataframe(
            history,
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No incident history recorded yet.")


def main():
    st.set_page_config(
        page_title="AgentShield | Security Operations Center",
        page_icon="🛡️",
        layout="wide",
    )

    st.title("🛡️ AgentShield")

    st.caption(
        "SECURITY OPERATIONS CENTER | Secure AI incident investigation "
        "| Human-approved remediation"
    )

    with st.sidebar:
        st.header("Connection")

        base_url = st.text_input(
            "FastAPI Base URL",
            value=DEFAULT_API_BASE_URL,
        )

        if st.button(
            "Refresh Dashboard",
            use_container_width=True,
        ):
            st.rerun()

        st.divider()
        st.subheader("Demo Endpoint")

        if st.button(
            "Send Demo Request",
            use_container_width=True,
        ):
            try:
                with httpx.Client(timeout=10.0) as client:
                    response = client.get(
                        f"{base_url.rstrip('/')}/api/demo/request",
                        headers=_api_headers(),
                    )

                st.session_state["last_demo_result"] = {
                    "status_code": response.status_code,
                    "body": response.json(),
                }

                st.session_state.pop(
                    "last_demo_error",
                    None,
                )

            except (httpx.HTTPError, ValueError) as exc:
                st.session_state["last_demo_error"] = str(exc)

            st.rerun()

        if "last_demo_error" in st.session_state:
            st.error(
                st.session_state["last_demo_error"]
            )

        if "last_demo_result" in st.session_state:
            result = st.session_state["last_demo_result"]

            st.write(
                f"Last HTTP Status: **{result['status_code']}**"
            )

            st.json(result["body"])

    health, health_error = _api_get(
        base_url,
        "/health",
    )

    status, status_error = _api_get(
        base_url,
        "/api/status",
    )

    if health_error or status_error:
        st.error("FastAPI connection unavailable.")

        if health_error:
            st.error(health_error)

        if status_error:
            st.error(status_error)

        st.info(
            "Start the backend with `python run.py`."
        )
        return

    _render_overview(health, status)

    observability, observability_error = (
        _read_local_observability()
    )

    if observability_error:
        st.warning(observability_error)

    tabs = st.tabs([
        "Overview",
        "AI Investigation",
        "Security",
        "Remediation",
        "Observability",
        "Platform & Gateway",
        "Admin (Keys)",
    ])

    with tabs[0]:
        _render_incident_controls(base_url)

        st.divider()

        _render_request_metrics(base_url)

        st.divider()

        _render_database_health(base_url)

    with tabs[1]:
        _render_investigation(base_url)

    with tabs[2]:
        _render_security()

    with tabs[3]:
        if observability:
            _render_approvals(observability)
        else:
            st.info(
                "Approval statistics unavailable."
            )

    with tabs[4]:
        _render_request_metrics(base_url)

        st.divider()

        _render_investigation_metrics(base_url)

        if observability:
            st.divider()
            _render_incident_timeline(observability)

        st.divider()

        _render_logs_and_deployments(base_url)

    with tabs[5]:
        _render_platform_operations(base_url)

    with tabs[6]:
        _render_platform_admin()

    st.divider()

    if observability:
        st.caption(
            "Local read-only observability database: "
            f"`{observability['database_path']}`"
        )

    st.caption(
        "AgentShield is a security demonstration. "
        "AI diagnoses are advisory; remediation requires human approval."
    )


def _gateway_url() -> str:
    return os.environ.get("AGENTSHIELD_GATEWAY_URL", "http://127.0.0.1:8001")


def _render_platform_operations(base_url: str) -> None:
    """Operational monitoring for Gateway, RAG, Evaluations, and Audit Events."""
    st.subheader("Platform & LLM Gateway Monitoring")

    plat_health, plat_err = _api_get(base_url, "/api/platform/health")
    gw_usage, usage_err = _api_get(base_url, "/api/platform/gateway/usage")

    gw_url = _gateway_url()
    gw_health = None
    try:
        with httpx.Client(timeout=3.0) as client:
            r = client.get(f"{gw_url.rstrip('/')}/health")
            if r.status_code == 200:
                gw_health = r.json()
    except httpx.HTTPError:
        gw_health = None

    c1, c2, c3, c4 = st.columns(4)
    if gw_health:
        c1.metric("Gateway Service", gw_health.get("status", "unknown").upper())
        provs = gw_health.get("providers", {})
        c2.metric("Gemini Configured", "Yes" if provs.get("gemini", {}).get("configured") else "No")
        c3.metric("Ollama Enabled", "Yes" if provs.get("ollama", {}).get("enabled") else "Optional/Off")
    else:
        c1.metric("Gateway Service", "Unavailable")
        c2.metric("Gemini Configured", "Unknown")
        c3.metric("Ollama Enabled", "Unknown")

    if plat_health and not plat_err:
        db_info = plat_health.get("platform_db", {})
        c4.metric(
            "Platform DB",
            f"{db_info.get('dialect', 'sqlite')} ({'OK' if db_info.get('connected') else 'ERR'})",
        )
    else:
        c4.metric("Platform DB", "Unavailable")

    if plat_err:
        st.warning(f"Platform health unavailable. {plat_err}")
    if usage_err:
        st.warning(f"Gateway usage unavailable. {usage_err}")

    if gw_usage:
        st.markdown("#### Gateway Usage, Cost & Resilience")
        u1, u2, u3, u4, u5, u6 = st.columns(6)
        u1.metric("Gateway Requests", gw_usage.get("total_requests", 0))
        u2.metric("Total Tokens", gw_usage.get("total_tokens", 0))
        u3.metric("Est. Cost (USD)", f"${gw_usage.get('estimated_cost_usd', 0.0):.5f}")
        u4.metric("Avg Latency (ms)", f"{gw_usage.get('avg_latency_ms', 0.0):.1f}")
        u5.metric("Fallbacks", gw_usage.get("fallback_count", 0))
        u6.metric("Errors", gw_usage.get("error_count", 0))

    st.divider()
    st.markdown("#### RAG Operational Knowledge Base")
    rag_docs, rag_err = _api_get(base_url, "/api/platform/rag/documents")
    if rag_err:
        st.warning(f"Runbooks unavailable. {rag_err}")
    if rag_docs and rag_docs.get("documents"):
        st.dataframe(rag_docs["documents"], use_container_width=True, hide_index=True)

    rag_query = st.text_input("Test RAG Runbook Retrieval", value="database connection pool timeout 503")
    if st.button("Query Runbooks"):
        try:
            with httpx.Client(timeout=5.0) as client:
                q_resp = client.post(
                    f"{base_url.rstrip('/')}/api/platform/rag/query",
                    headers=_api_headers(),
                    json={"query": rag_query, "top_k": 3},
                )
            if q_resp.status_code == 200:
                st.json(q_resp.json().get("chunks", []))
            else:
                st.error(f"RAG query failed: {q_resp.status_code}")
        except httpx.HTTPError as exc:
            st.error(f"RAG query error: {exc}")

    st.divider()
    st.markdown("#### LLMOps Evaluation Runs")
    eval_data, eval_err = _api_get(base_url, "/api/platform/evaluations")
    if eval_data and eval_data.get("runs"):
        st.dataframe(eval_data["runs"], use_container_width=True, hide_index=True)
    elif eval_err:
        st.warning(f"Evaluations unavailable. {eval_err}")
    else:
        st.info("No evaluation runs recorded yet. Run `python -m evaluation.platform_eval --mode deterministic`.")

    st.divider()
    st.markdown("#### Platform Audit Events")
    audit_data, audit_err = _api_get(base_url, "/api/platform/audit", params={"limit": 30})
    if audit_data and audit_data.get("events"):
        st.dataframe(audit_data["events"], use_container_width=True, hide_index=True)
    elif audit_err:
        st.warning(f"Audit events unavailable. {audit_err}")
    else:
        st.info("No audit events recorded yet.")


def _render_platform_admin() -> None:
    """Separated administrative controls for scoped virtual API keys."""
    st.subheader("Administrative Controls — Virtual API Keys")
    st.warning("Sensitive administrative area: separated from operational monitoring.")

    gw_url = _gateway_url()
    admin_token = st.text_input(
        "Gateway Admin Token",
        value="",
        type="password",
    )
    headers = {"Authorization": f"Bearer {admin_token}"} if admin_token else {}

    with st.form("issue_virtual_key_form"):
        key_name = st.text_input("Key Name", value="external-agent-key")
        agent_id = st.text_input("Agent ID", value="external-triage-agent")
        allowed_models = st.multiselect(
            "Allowed Models",
            options=["gemini-3.5-flash-lite", "gemini-2.5-flash", "ollama/llama3.2"],
            default=["gemini-3.5-flash-lite"],
        )
        rate_limit_rpm = st.number_input("Rate Limit (RPM)", min_value=1, max_value=10000, value=60)
        token_budget = st.number_input("Token Budget", min_value=1000, max_value=10000000, value=100000)
        submitted = st.form_submit_button("Issue Virtual API Key")
        if submitted:
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(
                        f"{gw_url.rstrip('/')}/admin/keys",
                        headers=headers,
                        json={
                            "name": key_name,
                            "agent_id": agent_id,
                            "allowed_models": allowed_models,
                            "rate_limit_rpm": int(rate_limit_rpm),
                            "token_budget": int(token_budget),
                        },
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    st.success("Virtual API key issued (copy secret now; shown once):")
                    st.code(data["secret"])
                else:
                    st.error(f"Key issuance failed ({resp.status_code}): {resp.text}")
            except httpx.HTTPError as exc:
                st.error(f"Gateway unreachable at {gw_url}: {exc}")

    if st.button("List Issued Virtual Keys"):
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{gw_url.rstrip('/')}/admin/keys", headers=headers)
            if resp.status_code == 200:
                st.dataframe(resp.json().get("keys", []), use_container_width=True, hide_index=True)
            else:
                st.error(f"Failed to list keys ({resp.status_code}): {resp.text}")
        except httpx.HTTPError as exc:
            st.error(f"Gateway unreachable at {gw_url}: {exc}")


if __name__ == "__main__":
    main()
