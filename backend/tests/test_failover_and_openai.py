import json
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.fallback import (
    AllProvidersFailedError,
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    FallbackStrategy,
    get_circuit_breaker,
)
from app.services.providers import ProviderResponse, is_demo_response, resolve_provider_name


@pytest.fixture(autouse=True)
def reset_breaker():
    get_circuit_breaker().reset()
    yield
    get_circuit_breaker().reset()


def test_is_demo_response_filters_mock_and_empty():
    assert is_demo_response("[Cloudflare Workers AI] (Demo Mode - No API Key Configured)\n...")
    assert is_demo_response("No API Key Configured for this provider")
    assert is_demo_response(ProviderResponse("hello", "m", 1, 0.0, is_demo=True))
    assert not is_demo_response(ProviderResponse("Real response", "m", 5, 0.0, is_demo=False))


def test_provider_alias_resolution():
    assert resolve_provider_name("google_ai") == "google_ai_studio"
    assert resolve_provider_name("openrouter") == "openrouter_free"
    assert resolve_provider_name("nvidia") == "nvidia_nim"
    assert resolve_provider_name("groq") == "groq"


def test_circuit_breaker_opens_on_429_and_recovers():
    cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, rate_limit_cooldown=10.0))
    assert cb.can_execute("groq")
    cb.record_failure("groq", "HTTP 429", status_code=429)
    assert cb.get_status()["groq"]["state"] == CircuitState.OPEN.value
    assert not cb.can_execute("groq")
    cb.record_success("groq")
    assert cb.get_status()["groq"]["state"] == CircuitState.CLOSED.value
    assert cb.can_execute("groq")


@pytest.mark.asyncio
async def test_fallback_strategy_skips_demo_and_429():
    cb = CircuitBreaker()
    strategy = FallbackStrategy(circuit_breaker=cb)

    async def runner(name: str) -> ProviderResponse:
        if name == "cloudflare_workers_ai":
            return ProviderResponse(
                "[Cloudflare Workers AI] (Demo Mode - No API Key Configured)",
                "@cf/meta/llama-3.1-8b-instruct",
                10,
                0.0,
                provider=name,
                is_demo=True,
            )
        if name == "groq":
            req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            resp = httpx.Response(429, request=req)
            raise httpx.HTTPStatusError("rate limited", request=req, response=resp)
        return ProviderResponse("ok from nvidia", "nvidia/nemotron", 12, 0.0, provider=name)

    resp, used, errors = await strategy.execute_with_fallback(
        ["cloudflare_workers_ai", "groq", "nvidia_nim"], runner
    )
    assert used == "nvidia_nim"
    assert resp.content == "ok from nvidia"
    assert len(errors) == 2


@pytest.mark.asyncio
async def test_fallback_strategy_raises_when_all_fail():
    strategy = FallbackStrategy(circuit_breaker=CircuitBreaker())

    async def runner(name: str) -> ProviderResponse:
        return ProviderResponse("[X] (Demo Mode - No API Key Configured)", "m", 1, 0.0, is_demo=True)

    with pytest.raises(AllProvidersFailedError):
        await strategy.execute_with_fallback(["groq", "ollama"], runner)


class _DemoProvider:
    model = "demo-model"
    def is_configured(self):
        return False
    def estimate_cost(self, tokens):
        return 0.0
    async def execute(self, q):
        return ProviderResponse("[Demo] (Demo Mode - No API Key Configured)", self.model, 5, 0.0, is_demo=True)
    async def execute_chat(self, messages, **kwargs):
        return await self.execute("q")


class _RateLimitProvider:
    model = "rl-model"
    def is_configured(self):
        return True
    def estimate_cost(self, tokens):
        return 0.0
    async def execute(self, q):
        req = httpx.Request("POST", "https://example.com")
        raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req))
    async def execute_chat(self, messages, **kwargs):
        return await self.execute("q")
    async def stream_chat(self, messages, **kwargs):
        req = httpx.Request("POST", "https://example.com")
        raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req))
        yield {}


class _WorkingToolProvider:
    model = "live-model"
    def is_configured(self):
        return True
    def estimate_cost(self, tokens):
        return 0.0
    async def execute(self, q):
        return ProviderResponse("Live response!", self.model, 15, 0.0, provider="nvidia_nim")
    async def execute_chat(self, messages, tools=None, tool_choice=None, **kwargs):
        if not tools and not any(m.get("role") == "tool" for m in messages):
            return ProviderResponse("Live response!", self.model, 15, 0.0, provider="nvidia_nim")
        if tools and any(m.get("role") == "user" for m in messages) and not any(m.get("role") == "tool" for m in messages):
            return ProviderResponse(
                content="",
                model=self.model,
                tokens_used=20,
                cost=0.0,
                provider="nvidia_nim",
                tool_calls=[{"id": "call_1", "type": "function", "function": {"name": "read_file", "arguments": "{\"path\":\"a.txt\"}"}}],
                finish_reason="tool_calls",
                prompt_tokens=10,
                completion_tokens=10,
            )
        return ProviderResponse("Tool completed successfully", self.model, 22, 0.0, provider="nvidia_nim", prompt_tokens=12, completion_tokens=10)
    async def stream_chat(self, messages, **kwargs):
        yield {"content": "Hello ", "tool_calls": None, "finish_reason": None, "model": self.model, "usage": None}
        yield {"content": "opencode!", "tool_calls": None, "finish_reason": "stop", "model": self.model, "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}


def test_openai_compat_failover_and_opencode_tools_and_stream(monkeypatch):
    import app.api.openai_compat as compat_mod

    mapping = {
        "cloudflare_workers_ai": _DemoProvider(),
        "groq": _RateLimitProvider(),
        "nvidia_nim": _WorkingToolProvider(),
    }
    monkeypatch.setattr(compat_mod, "get_provider", lambda name: mapping.get(name, _DemoProvider()))
    monkeypatch.setattr(
        compat_mod,
        "_build_candidates",
        lambda req, text: (["cloudflare_workers_ai", "groq", "nvidia_nim"], None, None),
    )

    client = TestClient(app)

    # 1. Tool-calling request fails over across Demo Mode + 429 to nvidia_nim
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "Read a.txt"}],
            "tools": [{"type": "function", "function": {"name": "read_file", "parameters": {"type": "object"}}}],
            "tool_choice": "auto",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "nvidia_nim/live-model"
    assert body["choices"][0]["finish_reason"] == "tool_calls"
    assert body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "read_file"

    # 2. Tool result message (role='tool') round-trip
    r2 = client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [
                {"role": "user", "content": "Read a.txt"},
                body["choices"][0]["message"],
                {"role": "tool", "tool_call_id": "call_1", "name": "read_file", "content": "file contents"},
            ],
        },
    )
    assert r2.status_code == 200
    assert r2.json()["choices"][0]["message"]["content"] == "Tool completed successfully"

    # 3. SSE streaming failover
    get_circuit_breaker().reset()
    r3 = client.post(
        "/v1/chat/completions",
        json={"model": "auto", "stream": True, "messages": [{"role": "user", "content": "Stream hi"}]},
    )
    assert r3.status_code == 200
    lines = [ln for ln in r3.text.splitlines() if ln.startswith("data: ")]
    assert lines[-1] == "data: [DONE]"
    payloads = [json.loads(ln[6:]) for ln in lines[:-1]]
    combined = "".join(p["choices"][0]["delta"].get("content", "") for p in payloads)
    assert combined == "Hello opencode!"


def test_api_query_recovers_from_429(tmp_path, monkeypatch):
    import app.api.query as query_mod
    from app.services.fallback import FallbackStrategy
    from app.services.memory_store import MemoryStore
    from app.services.skill_forge import SkillForge

    tmp_store = MemoryStore(
        db_path=tmp_path / "failover_test.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    monkeypatch.setattr(query_mod, "get_memory_store", lambda: tmp_store)
    monkeypatch.setattr(query_mod, "get_skill_forge", lambda: SkillForge(store=tmp_store))

    mapping = {
        "groq": _RateLimitProvider(),
        "nvidia_nim": _WorkingToolProvider(),
    }
    monkeypatch.setattr(query_mod, "get_provider", lambda name: mapping.get(name, _DemoProvider()))
    monkeypatch.setattr(
        FallbackStrategy,
        "build_candidate_list",
        lambda self, primary_or_preferred=None, **kw: ["groq", "nvidia_nim"],
    )

    client = TestClient(app)
    r = client.post("/api/query", json={"query": "Unique failover test query 9991"})
    assert r.status_code == 200
    data = r.json()
    assert data["provider"] == "nvidia_nim"
    assert data["response"] == "Live response!"
