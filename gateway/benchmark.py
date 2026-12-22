"""Reproducible benchmark for the AgentShield LLM Gateway (excludes live model generation)."""

from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import statistics
import tempfile
import time
from typing import Any

from gateway.auth import GatewayAuthError, issue_virtual_key
from gateway.config import ModelSpec
from gateway.providers import ProviderResult
from gateway.service import GatewayService
from platform_db.session import init_platform_db


class _DeterministicBenchmarkAdapter:
    """In-memory provider adapter for measuring pure gateway overhead, retries, and fallback."""

    def __init__(self) -> None:
        self.calls = 0
        self.fail_primary_first_n = 0
        self.always_fail_primary = False

    async def complete(
        self,
        spec: ModelSpec,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        timeout_seconds: float = 20.0,
    ) -> ProviderResult:
        self.calls += 1
        if spec.provider == "gemini":
            if self.always_fail_primary:
                raise TimeoutError("Simulated primary provider outage")
            if self.calls <= self.fail_primary_first_n:
                raise ConnectionError("Simulated transient primary error")
        return ProviderResult(
            content='{"ok": true}',
            model=spec.model_id,
            provider=spec.provider,
            input_tokens=120,
            output_tokens=40,
            total_tokens=160,
        )


async def run_gateway_benchmark(
    iterations: int = 100,
    fallback_trials: int = 20,
) -> dict[str, Any]:
    """Measure deterministic gateway overhead and controlled fallback reliability.

    Uses a mock adapter and excludes live model generation. It measures gateway
    control-plane overhead, not real-provider availability or production SLOs.
    """
    if iterations < 20 or fallback_trials < 1:
        raise ValueError("Use at least 20 latency iterations and one fallback trial.")
    with tempfile.TemporaryDirectory() as tmpdir:
        db_url = f"sqlite:///{(Path(tmpdir) / 'bench.db').as_posix()}"
        engine = init_platform_db(database_url=db_url)
        adapter = _DeterministicBenchmarkAdapter()
        service = GatewayService(engine, provider_adapter=adapter, max_retries=2, base_backoff_seconds=0.005)

        _, raw_key = issue_virtual_key(
            engine,
            name="bench-key",
            agent_id="bench-agent",
            allowed_models=["gemini-3.5-flash-lite", "ollama/llama3.2"],
            rate_limit_rpm=500,
            token_budget=100_000,
        )

        latencies: list[float] = []
        for _ in range(iterations):
            t0 = time.perf_counter()
            await service.chat_completion(
                raw_key=raw_key,
                model="gemini-3.5-flash-lite",
                messages=[{"role": "user", "content": "ping"}],
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)

        # Retry test
        adapter.calls = 0
        adapter.fail_primary_first_n = 2
        retry_res = await service.chat_completion(
            raw_key=raw_key,
            model="gemini-3.5-flash-lite",
            messages=[{"role": "user", "content": "retry-test"}],
        )

        # Repeated controlled fallback trials: primary fails, secondary is healthy.
        adapter.fail_primary_first_n = 0
        adapter.always_fail_primary = True
        fallback_successes = 0
        fallback_latencies: list[float] = []
        for trial in range(fallback_trials):
            fallback_started = time.perf_counter()
            try:
                fallback_res = await service.chat_completion(
                    raw_key=raw_key,
                    model="gemini-3.5-flash-lite",
                    messages=[{"role": "user", "content": f"fallback-test-{trial}"}],
                )
                if fallback_res["fallback_used"] and fallback_res["provider"] == "ollama":
                    fallback_successes += 1
            except RuntimeError:
                pass
            fallback_latencies.append((time.perf_counter() - fallback_started) * 1000.0)

        # Rate-limit test
        _, limited_key = issue_virtual_key(
            engine,
            name="rl-key",
            agent_id="rl-agent",
            allowed_models=["gemini-3.5-flash-lite"],
            rate_limit_rpm=2,
        )
        adapter.always_fail_primary = False
        rl_blocked = False
        for _ in range(3):
            try:
                await service.chat_completion(
                    raw_key=limited_key,
                    model="gemini-3.5-flash-lite",
                    messages=[{"role": "user", "content": "rl"}],
                )
            except GatewayAuthError as exc:
                if exc.status_code == 429:
                    rl_blocked = True

        usage = service.get_usage_summary("bench-agent")
        engine.dispose()

        return {
            "benchmark_type": "deterministic_mock_provider_no_live_generation",
            "iterations": iterations,
            "overhead_ms": {
                "mean": round(statistics.mean(latencies), 3),
                "p50": round(statistics.median(latencies), 3),
                "p95": round(sorted(latencies)[max(0, math.ceil(0.95 * len(latencies)) - 1)], 3),
                "min": round(min(latencies), 3),
                "max": round(max(latencies), 3),
            },
            "retry_verified": retry_res["retry_count"] == 2,
            "fallback_trials": fallback_trials,
            "fallback_successes": fallback_successes,
            "fallback_success_rate": round(fallback_successes / fallback_trials, 4),
            "fallback_verified": fallback_successes == fallback_trials,
            "fallback_latency_ms": {
                "p95": round(sorted(fallback_latencies)[max(0, math.ceil(0.95 * len(fallback_latencies)) - 1)], 3),
            },
            "rate_limit_enforced": rl_blocked,
            "token_accounting": usage,
        }


if __name__ == "__main__":
    results = asyncio.run(run_gateway_benchmark())
    print(json.dumps(results, indent=2))
