from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.fallback import FallbackStrategy, get_circuit_breaker
from app.services.job_monitor import JobMonitor, JobStatus
from app.services.key_watchdog import KeyStatus, KeyWatchdog, get_key_watchdog
from app.services.provider_selector import ProviderSelector
from app.services.providers import ProviderResponse
from app.services.query_classifier import QueryClassifier
from app.services.workspace_agent import resolve_safe_path, run_workspace_agent


@pytest.fixture(autouse=True)
def reset_state():
    get_circuit_breaker().reset()
    yield
    get_circuit_breaker().reset()


def test_complexity_aware_routing_simple_vs_complex():
    classifier = QueryClassifier()
    selector = ProviderSelector()

    simple_q = "Hello there"
    simple_plan = selector.get_routing_plan(simple_q, classifier.classify(simple_q))
    assert simple_plan["complexity_tier"] == "SIMPLE"
    assert simple_plan["providers"][:2] == ["groq", "google_ai_studio"]
    assert simple_plan["model_hints"]["ollama"] == "qwen2.5:14b"

    complex_q = "Design a distributed microservices architecture and implement a sorting algorithm in Python"
    complex_plan = selector.get_routing_plan(complex_q, classifier.classify(complex_q))
    assert complex_plan["complexity_tier"] == "COMPLEX"
    assert complex_plan["providers"][:4] == [
        "google_vertex_adc",
        "google_ai_pro",
        "nvidia_nim",
        "openrouter_free",
    ]
    assert complex_plan["model_hints"]["google_vertex_adc"] == "gemini-2.5-pro"
    assert complex_plan["model_hints"]["google_ai_pro"] == "gemini-2.5-pro"
    assert complex_plan["model_hints"]["ollama"] == "qwen2.5:32b"


@pytest.mark.asyncio
async def test_key_watchdog_spend_lock_and_env_update(tmp_path: Path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("MISTRAL_API_KEY=old_mistral_key_1234\nGROQ_API_KEY=gsk_test_1234567890\n")
    monkeypatch.setenv("MISTRAL_API_KEY", "old_mistral_key_1234")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_1234567890")

    class _FakeMistral:
        model = "codestral-latest"
        def is_configured(self):
            return True
        async def execute(self, q):
            req = httpx.Request("POST", "https://api.mistral.ai/v1/chat/completions")
            raise httpx.HTTPStatusError("402", request=req, response=httpx.Response(402, request=req, text="billing required"))

    class _FakeGroq:
        model = "openai/gpt-oss-120b"
        def is_configured(self):
            return True
        async def execute(self, q):
            return ProviderResponse("OK", self.model, 4, 0.0, provider="groq")

    class _FakeUnconf:
        model = "m"
        def is_configured(self):
            return False

    import app.services.key_watchdog as kw_mod
    fake_map = {"mistral": _FakeMistral(), "groq": _FakeGroq()}
    monkeypatch.setattr(kw_mod, "get_provider", lambda name: fake_map.get(name, _FakeUnconf()))

    wd = KeyWatchdog(env_path=env_file)
    report_mistral = await wd.probe_provider("mistral")
    report_groq = await wd.probe_provider("groq")

    assert report_mistral.status == KeyStatus.EXPIRED_OR_PAID_ONLY
    assert report_mistral.disabled_by_spend_lock is True
    assert not wd.is_provider_allowed("mistral")
    assert report_groq.status == KeyStatus.ACTIVE_FREE
    assert wd.is_provider_allowed("groq")
    # Never expose raw secrets in masked key
    assert "old_mistral_key_1234" not in report_mistral.masked_key
    assert "****" in report_mistral.masked_key

    # Test 1-click update clears/writes .env and re-probes
    fake_map["mistral"] = _FakeGroq()
    updated = await wd.update_env_key("mistral", "new_key_abcd9999")
    assert "MISTRAL_API_KEY=new_key_abcd9999" in env_file.read_text()
    assert updated.status == KeyStatus.ACTIVE_FREE
    assert updated.disabled_by_spend_lock is False

    # Test clearing key removes it from .env
    fake_map["mistral"] = _FakeUnconf()
    cleared = await wd.update_env_key("mistral", "")
    assert "MISTRAL_API_KEY=" not in env_file.read_text()
    assert cleared.status == KeyStatus.UNCONFIGURED


def test_keys_api_endpoints(monkeypatch):
    from app.services.providers import PROVIDER_REGISTRY
    wd = get_key_watchdog()
    client = TestClient(app)

    r = client.get("/api/keys/status")
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["total"] == len(PROVIDER_REGISTRY)
    assert body["spend_lock_enabled"] is True

    async def _fake_probe_all():
        return wd.get_status_dict()

    monkeypatch.setattr(wd, "probe_all_providers", _fake_probe_all)
    r2 = client.post("/api/keys/probe", json={})
    assert r2.status_code == 200
    assert len(r2.json()["providers"]) == len(PROVIDER_REGISTRY)


def test_workspace_agent_path_containment_and_tool_loop(tmp_path: Path, monkeypatch):
    ws = tmp_path / "proj"
    ws.mkdir()
    (ws / "hello.txt").write_text("line1\nneedle here\nline3\n")

    with pytest.raises(ValueError):
        resolve_safe_path(str(ws), "../outside.txt")

    class _AgentMockProvider:
        model = "mock-coder"
        def __init__(self):
            self.calls = 0
        def is_configured(self):
            return True
        def estimate_cost(self, tokens):
            return 0.0
        async def execute_chat(self, messages, tools=None, tool_choice=None, **kw):
            self.calls += 1
            if self.calls == 1:
                return ProviderResponse(
                    content="",
                    model=self.model,
                    tokens_used=20,
                    cost=0.0,
                    provider="nvidia_nim",
                    tool_calls=[
                        {"id": "tc1", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"hello.txt"}'}},
                        {"id": "tc2", "type": "function", "function": {"name": "write_file", "arguments": '{"path":"out.txt","content":"done"}'}} ,
                    ],
                    finish_reason="tool_calls",
                )
            return ProviderResponse(
                content="Created out.txt after reading hello.txt.",
                model=self.model,
                tokens_used=25,
                cost=0.0,
                provider="nvidia_nim",
            )

    import app.services.workspace_agent as wa_mod
    mock_prov = _AgentMockProvider()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))
    monkeypatch.setattr(wa_mod, "get_provider", lambda name: mock_prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["nvidia_nim"])

    client = TestClient(app)
    r = client.post(
        "/api/agent/run",
        json={"prompt": "Read hello.txt and write out.txt", "workspace_dir": str(ws), "auto_approve_safe": True},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["cost"] == 0.0
    assert data["files_modified"] == ["out.txt"]
    assert [s["tool_name"] for s in data["steps"]] == ["read_file", "write_file"]
    assert (ws / "out.txt").read_text() == "done"


@pytest.mark.asyncio
async def test_job_monitor_progress_and_stall_detection(tmp_path: Path):
    log_file = tmp_path / "worker.log"
    log_file.write_text("init\n")

    jm = JobMonitor(check_interval_seconds=300)
    jid = jm.register_job(
        name="Test Worker",
        kind="agent",
        log_path=str(log_file),
        stall_threshold_seconds=5.0,
    )

    # Simulate log growth -> PROGRESSING
    log_file.write_text("init\nmore progress output\n")
    await jm.evaluate_job(jm._jobs[jid])
    assert jm._jobs[jid].status == JobStatus.PROGRESSING

    # Simulate idle time exceeding stall_threshold without progress -> STALLED
    jm._jobs[jid].last_progress_ts -= 10.0
    await jm.evaluate_job(jm._jobs[jid])
    assert jm._jobs[jid].status == JobStatus.STALLED
    assert "No progress" in jm._jobs[jid].stall_reason

    # Heartbeat restores PROGRESSING cleanly
    jm.heartbeat(jid, "Step 2 finished", increment=1)
    assert jm._jobs[jid].status == JobStatus.PROGRESSING


def test_jobs_api_endpoints():
    client = TestClient(app)
    r = client.get("/api/jobs/status")
    assert r.status_code == 200
    body = r.json()
    assert body["check_interval_seconds"] == 300
    assert any(j["job_id"] == "daemon_backend" for j in body["jobs"])

    r2 = client.post("/api/jobs/check")
    assert r2.status_code == 200
    assert len(r2.json()["check_history"]) >= 1
