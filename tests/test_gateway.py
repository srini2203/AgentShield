"""Tests for the centralized LLM Gateway: auth, budgets, rate limits, retries, fallback, and metrics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from gateway.app import create_gateway_app
from gateway.auth import issue_virtual_key
from gateway.config import ModelSpec
from gateway.providers import ProviderResult
from platform_db.models import VirtualApiKey
from platform_db.session import init_platform_db, session_scope


class _MockProviderAdapter:
    """Deterministic mock provider adapter for gateway tests."""

    def __init__(self, *, fail_primary_times: int = 0, always_fail_primary: bool = False) -> None:
        self.calls: list[str] = []
        self.fail_primary_times = fail_primary_times
        self.always_fail_primary = always_fail_primary

    async def complete(
        self,
        spec: ModelSpec,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        timeout_seconds: float = 20.0,
    ) -> ProviderResult:
        self.calls.append(spec.model_id)
        if spec.provider == "gemini":
            if self.always_fail_primary:
                raise TimeoutError("Primary Gemini unavailable")
            if len([c for c in self.calls if "gemini" in c]) <= self.fail_primary_times:
                raise ConnectionError("Transient primary failure")
        return ProviderResult(
            content='{"ok": true}',
            model=spec.model_id,
            provider=spec.provider,
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
        )


def _make_gateway_client(tmp_path: Path, adapter: _MockProviderAdapter, monkeypatch) -> tuple[TestClient, object]:
    monkeypatch.setenv("GATEWAY_ADMIN_TOKEN", "test-admin-secret")
    db_url = f"sqlite:///{(tmp_path / 'gw_test.db').as_posix()}"
    engine = init_platform_db(database_url=db_url)
    app = create_gateway_app(engine=engine, provider_adapter=adapter)
    return TestClient(app), engine


def test_gateway_admin_auth_and_virtual_key_lifecycle(tmp_path: Path, monkeypatch) -> None:
    client, engine = _make_gateway_client(tmp_path, _MockProviderAdapter(), monkeypatch)
    with client:
        # Unauthenticated admin call rejected
        assert client.get("/admin/keys").status_code == 401

        # Issue key with admin token
        issue_resp = client.post(
            "/admin/keys",
            headers={"Authorization": "Bearer test-admin-secret"},
            json={
                "name": "agent-a",
                "agent_id": "agent-a",
                "allowed_models": ["gemini-3.5-flash-lite"],
                "rate_limit_rpm": 60,
                "token_budget": 1000,
            },
        )
        assert issue_resp.status_code == 200
        body = issue_resp.json()
        secret = body["secret"]
        key_id = body["key"]["id"]
        assert secret.startswith("agsh_")

        # List keys never exposes secret or hash
        keys_resp = client.get("/admin/keys", headers={"Authorization": "Bearer test-admin-secret"})
        assert keys_resp.status_code == 200
        listed = keys_resp.json()["keys"]
        assert len(listed) == 1
        assert "key_hash" not in listed[0]
        assert secret not in str(listed)

        # Inference succeeds with valid virtual key
        comp_resp = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hello"}]},
        )
        assert comp_resp.status_code == 200
        assert comp_resp.json()["usage"]["total_tokens"] == 150

        # Disallowed model rejected (403)
        denied_resp = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-2.5-flash", "messages": [{"role": "user", "content": "hello"}]},
        )
        assert denied_resp.status_code == 403

        # Revoke key and verify subsequent call fails (403)
        revoke_resp = client.post(
            f"/admin/keys/{key_id}/revoke",
            headers={"Authorization": "Bearer test-admin-secret"},
        )
        assert revoke_resp.status_code == 200
        after_revoke = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hello"}]},
        )
        assert after_revoke.status_code == 403
    engine.dispose()


def test_gateway_rate_limit_and_token_budget_enforcement(tmp_path: Path, monkeypatch) -> None:
    client, engine = _make_gateway_client(tmp_path, _MockProviderAdapter(), monkeypatch)
    with client:
        _, rl_secret = issue_virtual_key(
            engine,
            name="rl-key",
            agent_id="rl-agent",
            allowed_models=["gemini-3.5-flash-lite"],
            rate_limit_rpm=2,
        )
        for _ in range(2):
            assert client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {rl_secret}"},
                json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hi"}]},
            ).status_code == 200

        assert client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {rl_secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hi"}]},
        ).status_code == 429

        # Token budget enforcement
        _, budget_secret = issue_virtual_key(
            engine,
            name="budget-key",
            agent_id="budget-agent",
            allowed_models=["gemini-3.5-flash-lite"],
            rate_limit_rpm=100,
            token_budget=150,
        )
        assert client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {budget_secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "1"}]},
        ).status_code == 200
        assert client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {budget_secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "2"}]},
        ).status_code == 429
    engine.dispose()


def test_gateway_expired_key_rejected(tmp_path: Path, monkeypatch) -> None:
    client, engine = _make_gateway_client(tmp_path, _MockProviderAdapter(), monkeypatch)
    with client:
        meta, secret = issue_virtual_key(
            engine,
            name="exp-key",
            agent_id="exp-agent",
            allowed_models=["gemini-3.5-flash-lite"],
        )
        with session_scope(engine) as session:
            k = session.get(VirtualApiKey, meta["id"])
            assert k is not None
            k.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)

        resp = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert resp.status_code == 403
    engine.dispose()


def test_gateway_retries_and_fallback_to_ollama(tmp_path: Path, monkeypatch) -> None:
    # 1. Retry succeeds after 2 transient primary errors
    retry_adapter = _MockProviderAdapter(fail_primary_times=2)
    client, engine = _make_gateway_client(tmp_path, retry_adapter, monkeypatch)
    with client:
        _, secret = issue_virtual_key(
            engine,
            name="resilient-key",
            agent_id="resilient-agent",
            allowed_models=["gemini-3.5-flash-lite", "ollama/llama3.2"],
        )
        resp = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "retry"}]},
        )
        assert resp.status_code == 200
        assert resp.json()["retry_count"] == 2
        assert resp.json()["fallback_used"] is False
    engine.dispose()

    # 2. Automatic fallback to Ollama when primary is down
    fb_adapter = _MockProviderAdapter(always_fail_primary=True)
    db_url2 = f"sqlite:///{(tmp_path / 'gw_fb.db').as_posix()}"
    engine2 = init_platform_db(database_url=db_url2)
    app2 = create_gateway_app(engine=engine2, provider_adapter=fb_adapter)
    with TestClient(app2) as client2:
        _, secret2 = issue_virtual_key(
            engine2,
            name="fb-key",
            agent_id="fb-agent",
            allowed_models=["gemini-3.5-flash-lite", "ollama/llama3.2"],
        )
        fb_resp = client2.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret2}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "fallback"}]},
        )
        assert fb_resp.status_code == 200
        data = fb_resp.json()
        assert data["fallback_used"] is True
        assert data["provider"] == "ollama"

        metrics_resp = client2.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "agentshield_gateway_requests_total" in metrics_resp.text
    engine2.dispose()


def test_gateway_benchmark_measures_controlled_fallback_reliability() -> None:
    """Benchmark reports deterministic fallback outcomes, not live provider uptime."""
    import asyncio

    from gateway.benchmark import run_gateway_benchmark

    report = asyncio.run(run_gateway_benchmark(iterations=20, fallback_trials=5))
    assert report["benchmark_type"] == "deterministic_mock_provider_no_live_generation"
    assert report["fallback_trials"] == 5
    assert report["fallback_successes"] == 5
    assert report["fallback_success_rate"] == 1.0
    assert report["fallback_verified"] is True
    assert report["overhead_ms"]["p95"] >= 0


def test_fallback_respects_key_allowlist_and_hides_provider_errors(tmp_path, monkeypatch) -> None:
    adapter = _MockProviderAdapter(always_fail_primary=True)
    client, engine = _make_gateway_client(tmp_path, adapter, monkeypatch)
    with client:
        _, secret = issue_virtual_key(
            engine, name="restricted", agent_id="restricted",
            allowed_models=["gemini-3.5-flash-lite"],
        )
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"model": "gemini-3.5-flash-lite", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert response.status_code == 502
        assert "Primary Gemini unavailable" not in response.text
        assert "ollama/llama3.2" not in adapter.calls
    engine.dispose()


def test_admin_fails_closed_in_production_without_configuration(tmp_path, monkeypatch) -> None:
    client, engine = _make_gateway_client(tmp_path, _MockProviderAdapter(), monkeypatch)
    monkeypatch.setenv("AGENTSHIELD_ENV", "production")
    monkeypatch.delenv("GATEWAY_ADMIN_TOKEN")
    with client:
        assert client.get("/admin/keys").status_code == 503
        monkeypatch.setenv("GATEWAY_ADMIN_TOKEN", "test-admin-secret")
        assert client.get("/admin/keys", headers={"Authorization": "Bearer incorrect"}).status_code == 401
    engine.dispose()


def test_disabled_ollama_and_empty_allowlist_are_rejected(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_ENABLED", raising=False)
    client, engine = _make_gateway_client(tmp_path, _MockProviderAdapter(), monkeypatch)
    with client:
        _, secret = issue_virtual_key(
            engine, name="ollama", agent_id="ollama", allowed_models=["ollama/llama3.2"],
        )
        response = client.post(
            "/v1/chat/completions", headers={"Authorization": f"Bearer {secret}"},
            json={"model": "ollama/llama3.2", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert response.status_code == 403
        assert client.post(
            "/admin/keys", headers={"Authorization": "Bearer test-admin-secret"},
            json={"name": "empty", "agent_id": "empty", "allowed_models": []},
        ).status_code == 422
    engine.dispose()


def test_litellm_provider_omits_unsupported_temperature_param(monkeypatch) -> None:
    """LiteLLMProviderAdapter omits temperature for models that do not support it (e.g. gemini-3.5-flash-lite)."""
    import asyncio
    import types
    import litellm

    from gateway.config import resolve_model_spec
    from gateway.providers import LiteLLMProviderAdapter

    captured_kwargs: dict = {}

    async def fake_acompletion(**kwargs):
        captured_kwargs.update(kwargs)
        msg = types.SimpleNamespace(content='{"ok": true}')
        choice = types.SimpleNamespace(message=msg)
        usage = types.SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        return types.SimpleNamespace(choices=[choice], usage=usage)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(litellm, "acompletion", fake_acompletion)
    monkeypatch.setattr(
        litellm,
        "get_supported_openai_params",
        lambda model: ["max_tokens", "response_format"],
    )

    spec = resolve_model_spec("gemini-3.5-flash-lite")
    adapter = LiteLLMProviderAdapter()
    result = asyncio.run(
        adapter.complete(spec, [{"role": "user", "content": "hi"}], temperature=0.0)
    )
    assert result.content == '{"ok": true}'
    assert "temperature" not in captured_kwargs
