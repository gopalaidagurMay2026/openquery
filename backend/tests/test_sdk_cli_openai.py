import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SDK_DIR = Path(__file__).resolve().parents[2] / "sdk"
if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

from openquery import OpenQueryClient, OpenQueryError  # noqa: E402
import oq_cli  # noqa: E402

import app.api.openai_compat as compat_mod  # noqa: E402
import app.api.query as query_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.services.fallback import get_circuit_breaker  # noqa: E402
from app.services.providers import ProviderResponse  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_cb():
    get_circuit_breaker().reset()
    yield
    get_circuit_breaker().reset()


class _FakeOkProvider:
    def __init__(self, provider_name: str, model: str):
        self.provider_name = provider_name
        self.model = model

    def is_configured(self):
        return True

    def estimate_cost(self, tokens):
        return 0.0

    async def execute(self, q, **kwargs):
        return ProviderResponse(
            content=f"answered by {self.provider_name}",
            model=self.model,
            tokens_used=18,
            cost=0.0,
            provider=self.provider_name,
            prompt_tokens=10,
            completion_tokens=8,
        )

    async def execute_chat(self, messages, **kwargs):
        return await self.execute(messages[-1].get("content", ""))


class _MockUrllibResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_openquery_sdk_retries_on_5xx_and_supports_ask_text_batch(monkeypatch):
    calls = {"count": 0}
    sleeps = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))

    def fake_urlopen(req, timeout=45.0):
        calls["count"] += 1
        assert req.full_url == "http://localhost:8000/api/query"
        payload = json.loads(req.data.decode("utf-8"))
        if calls["count"] == 1:
            raise urllib.error.HTTPError(
                req.full_url,
                503,
                "Service Unavailable",
                hdrs=None,
                fp=io.BytesIO(b'{"detail":"busy"}'),
            )
        return _MockUrllibResponse(
            {
                "query": payload["query"],
                "response": f"echo:{payload['query']}",
                "provider": "groq",
                "model": "openai/gpt-oss-120b",
                "latency": 0.12,
                "tokens_used": 25,
                "complexity_tier": payload.get("complexity") or "SIMPLE",
                "cached_memory": False,
                "workspace": payload.get("workspace"),
            }
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OpenQueryClient(
        base_url="http://localhost:8000",
        workspace="automation",
        max_attempts=3,
        backoff_base=0.01,
    )

    res = client.ask("Hello SDK", complexity="COMPLEX")
    assert calls["count"] == 2
    assert len(sleeps) == 1
    assert res["provider"] == "groq"
    assert res["complexity_tier"] == "COMPLEX"
    assert res["workspace"] == "automation"

    assert client.text("Second call") == "echo:Second call"

    batch_out = client.batch(["one", "two"])
    assert [item["response"] for item in batch_out] == ["echo:one", "echo:two"]


def test_openquery_sdk_raises_after_max_attempts(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)

    def fake_urlopen(req, timeout=45.0):
        raise urllib.error.HTTPError(
            req.full_url,
            502,
            "Bad Gateway",
            hdrs=None,
            fp=io.BytesIO(b"bad gateway"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OpenQueryClient(max_attempts=2, backoff_base=0.01)
    with pytest.raises(OpenQueryError):
        client.ask("fail me")


def test_oq_cli_stdin_file_complexity_workspace_and_json(tmp_path: Path):
    sample_file = tmp_path / "trace.log"
    sample_file.write_text("ERR_TIMEOUT at cycle 42\n", encoding="utf-8")

    captured = {}

    class _StubClient:
        def ask(self, query, complexity=None, workspace=None, **_kwargs):
            captured["query"] = query
            captured["complexity"] = complexity
            captured["workspace"] = workspace
            return {
                "response": "Timeout caused by stalled handshake",
                "provider": "google_vertex_adc",
                "model": "gemini-2.5-pro",
                "latency": 0.42,
                "tokens_used": 64,
                "complexity_tier": complexity or "SIMPLE",
                "cached_memory": False,
            }

    code, out = oq_cli.run_cli(
        [
            "--file",
            str(sample_file),
            "--complexity",
            "COMPLEX",
            "--workspace",
            "general",
            "--json",
            "Diagnose this",
        ],
        stdin_text="additional stdin line",
        client=_StubClient(),
    )
    assert code == 0
    assert captured["complexity"] == "COMPLEX"
    assert captured["workspace"] == "general"
    assert "Diagnose this" in captured["query"]
    assert "ERR_TIMEOUT at cycle 42" in captured["query"]
    assert "additional stdin line" in captured["query"]

    parsed = json.loads(out)
    assert parsed["provider"] == "google_vertex_adc"
    assert parsed["model"] == "gemini-2.5-pro"
    assert parsed["latency"] == 0.42
    assert parsed["tokens_used"] == 64

    code2, text_out = oq_cli.run_cli(["Quick ping"], client=_StubClient())
    assert code2 == 0
    assert text_out == "Timeout caused by stalled handshake"


def test_openai_models_and_openquery_aliases(monkeypatch):
    client = TestClient(app)

    models_resp = client.get("/v1/models")
    assert models_resp.status_code == 200
    model_ids = {item["id"] for item in models_resp.json()["data"]}
    assert {"openquery-auto", "openquery-complex", "openquery-fast"}.issubset(model_ids)

    complex_plan = compat_mod._resolve_routing_plan(
        compat_mod.ChatCompletionRequest(
            model="openquery-complex",
            messages=[compat_mod.ChatMessage(role="user", content="hi")],
        ),
        "hi",
    )
    assert complex_plan["complexity_tier"] == "COMPLEX"
    assert complex_plan["providers"][0] == "google_vertex_adc"

    fast_plan = compat_mod._resolve_routing_plan(
        compat_mod.ChatCompletionRequest(
            model="openquery-fast",
            messages=[compat_mod.ChatMessage(role="user", content="Write a distributed lock-free ring buffer in C++")],
        ),
        "Write a distributed lock-free ring buffer in C++",
    )
    assert fast_plan["complexity_tier"] == "SIMPLE"
    assert fast_plan["providers"][0] == "groq"

    fake_vertex = _FakeOkProvider("google_vertex_adc", "gemini-2.5-pro")
    fake_groq = _FakeOkProvider("groq", "openai/gpt-oss-120b")
    monkeypatch.setattr(
        compat_mod,
        "get_provider",
        lambda name: fake_vertex if name == "google_vertex_adc" else fake_groq,
    )
    monkeypatch.setattr(
        compat_mod,
        "_build_candidates",
        lambda req, _text: (
            ["google_vertex_adc"] if req.model == "openquery-complex" else ["groq"],
            None,
            None,
        ),
    )

    for alias, expected_model in [
        ("openquery-complex", "google_vertex_adc/gemini-2.5-pro"),
        ("openquery-fast", "groq/openai/gpt-oss-120b"),
        ("openquery-auto", "groq/openai/gpt-oss-120b"),
    ]:
        r = client.post(
            "/v1/chat/completions",
            json={"model": alias, "messages": [{"role": "user", "content": "Hello"}]},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["object"] == "chat.completion"
        assert body["model"] == expected_model
        assert body["choices"][0]["message"]["role"] == "assistant"
        assert body["choices"][0]["message"]["content"]


def test_api_query_honors_explicit_complexity_override(monkeypatch):
    fake_vertex = _FakeOkProvider("google_vertex_adc", "gemini-2.5-pro")
    monkeypatch.setattr(query_mod, "get_provider", lambda _name: fake_vertex)

    class _FakeMem:
        def prelookup(self, *_args, **_kwargs):
            return {"mode": "miss", "exact_hit": None, "context_prompt": ""}

        def store_query_summary(self, **_kwargs):
            return 1

    class _FakeForge:
        def try_intercept(self, *_args, **_kwargs):
            return None

        def observe_and_maybe_forge(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr(query_mod, "get_memory_store", lambda: _FakeMem())
    monkeypatch.setattr(query_mod, "get_skill_forge", lambda: _FakeForge())

    client = TestClient(app)
    r = client.post(
        "/api/query",
        json={"query": "hi", "workspace": "test_sdk", "complexity": "COMPLEX"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["complexity_tier"] == "COMPLEX"
    assert data["provider"] == "google_vertex_adc"


def test_oq_cli_modes_flags_and_at_file_expansion(tmp_path: Path):
    code_file = tmp_path / "rtl_bug.sv"
    code_file.write_text("module bug; wire x = 1'b0; endmodule\n", encoding="utf-8")

    # @file expansion attaches local files and ignores missing files
    expanded, attached = oq_cli.expand_at_files("Check @rtl_bug.sv and @nonexistent.txt", base_dir=str(tmp_path))
    assert attached == ["rtl_bug.sv"]
    assert "module bug; wire x = 1'b0; endmodule" in expanded

    calls = {"ask": [], "agent": [], "gets": []}

    class _FullStubClient:
        def get_json(self, path, timeout=None):
            calls["gets"].append(path)
            if path == "/api/conversations":
                return {"conversations": [{"id": "conv_99"}]}
            if path == "/api/keys/status":
                return {"providers": [{"provider": "groq", "status": "ACTIVE", "remaining_tokens_day": 50000, "remaining_requests_day": 100, "default_model": "llama"}]}
            if path == "/v1/models":
                return {"data": [{"id": "openquery-auto"}, {"id": "openquery-complex"}]}
            return {}

        def post_json(self, path, payload=None, timeout=None):
            return {}

        def ask(self, query, **kwargs):
            calls["ask"].append((query, kwargs))
            return {
                "response": "Batch OK",
                "provider": kwargs.get("provider_preference") or "groq",
                "model": "llama",
                "latency": 0.15,
                "tokens_used": 12,
                "conversation_id": kwargs.get("conversation_id") or "conv_99",
            }

        def agent_run(self, prompt, **kwargs):
            calls["agent"].append((prompt, kwargs))
            return {
                "answer": "Agent completed edits.",
                "steps": [{"step_num": 1, "tool_name": "edit_file", "arguments": {"path": "rtl_bug.sv"}, "success": True, "duration_ms": 5.0}],
                "files_modified": ["rtl_bug.sv"],
                "provider": "google_vertex_adc",
                "model": "gemini-2.5-pro",
                "latency_ms": 210.0,
                "tokens_used": 44,
            }

    stub = _FullStubClient()

    # -b batch + -c continue + -m complex
    rc_b, out_b = oq_cli.run_cli(["-b", "Summarize @rtl_bug.sv", "-c", "-m", "complex", "--workspace-dir", str(tmp_path)], stdin_text="", client=stub)
    assert rc_b == 0
    assert "Batch OK" in out_b
    assert "[CHAT]" in out_b
    assert "$0.00" in out_b
    assert calls["ask"][0][1]["complexity"] == "COMPLEX"
    assert calls["ask"][0][1]["conversation_id"] == "conv_99"
    assert "module bug" in calls["ask"][0][0]

    # -p print flag passes clean response
    rc_p, out_p = oq_cli.run_cli(["-p", "One line reply", "-m", "nvidia_nim"], stdin_text="", client=stub)
    assert rc_p == 0
    assert out_p == "Batch OK"
    assert calls["ask"][1][1]["provider_preference"] == "nvidia_nim"

    # --agent mode runs agent_run with workspace_dir and step summary
    rc_a, out_a = oq_cli.run_cli(["--agent", "--workspace-dir", str(tmp_path), "Fix @rtl_bug.sv"], stdin_text="", client=stub)
    assert rc_a == 0
    assert "edit_file" in out_a
    assert "Agent completed edits." in out_a
    assert "[AGENT]" in out_a


def test_oq_cli_slash_commands_and_ctrl_c_cancel(tmp_path: Path):
    subprocess = __import__("subprocess")
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    (tmp_path / "demo.txt").write_text("hi\n", encoding="utf-8")

    class _SlashStub:
        def get_json(self, path, timeout=None):
            if path == "/api/keys/status":
                return {"providers": [{"provider": "groq", "status": "ACTIVE", "remaining_tokens_day": 1200, "remaining_requests_day": 30, "default_model": "llama"}]}
            if path == "/v1/models":
                return {"data": [{"id": "openquery-auto"}, {"id": "openquery-complex"}]}
            if path == "/health":
                return {"status": "healthy", "checks": {"database": "healthy"}}
            return {}

        def post_json(self, path, payload=None, timeout=None):
            return {}

        def ask(self, query, **kwargs):
            raise KeyboardInterrupt()

    state = oq_cli.SessionState(workspace_dir=str(tmp_path), total_tokens=42, total_turns=2)
    stub = _SlashStub()

    cont, usage_out = oq_cli.handle_slash_command("/usage", state, stub, render_rich=False)
    assert cont is True
    assert "$0.00" in usage_out
    assert "groq" in usage_out

    cont2, models_out = oq_cli.handle_slash_command("/models", state, stub, render_rich=False)
    assert cont2 is True
    assert "openquery-complex" in models_out

    cont3, diff_out = oq_cli.handle_slash_command("/diff", state, stub, render_rich=False)
    assert cont3 is True
    assert "demo.txt" in diff_out

    cont_exit, _ = oq_cli.handle_slash_command("/exit", state, stub, render_rich=False)
    assert cont_exit is False

    # Ctrl+C during active request cancels cleanly without crashing CLI loop
    rc_cancel, cancel_out = oq_cli.execute_prompt("slow query", state, stub, render_rich=False)
    assert rc_cancel == 130
    assert cancel_out == "[Cancelled]"


def test_oq_cli_cross_mode_session_resume_shell_and_live_quota_tables(tmp_path: Path):
    sub = tmp_path / "rtl"
    sub.mkdir()
    orig_sid = "sess_abc123"
    state = oq_cli.SessionState(session_id=orig_sid, workspace_dir=str(tmp_path), workspace="general")

    class _WorkstationStub:
        def get_json(self, path, timeout=None):
            if path.startswith("/api/sessions?"):
                return {
                    "sessions": [
                        {"session_id": "sess_old99", "title": "Fix arbiter WNS", "workspace": "general", "workspace_dir": str(tmp_path), "active_mode": "AGENT", "active_model": "google_ai_pro", "turn_count": 7, "updated_at": "2026-12-02T15:00:00Z"}
                    ]
                }
            if path == "/api/sessions/1" or path == "/api/sessions/sess_old99":
                return {
                    "session_id": "sess_old99",
                    "title": "Fix arbiter WNS",
                    "workspace": "general",
                    "workspace_dir": str(tmp_path),
                    "active_mode": "AGENT",
                    "active_model": "google_ai_pro",
                    "turn_count": 7,
                    "compacted_summary": "[Compacted Session Checkpoint]\n- Goal & Decisions: Cut mux depth",
                    "recent_turns": [{"turn_index": 7, "mode": "AGENT", "user_prompt": "Verify lint"}],
                }
            if path == "/api/keys/status":
                return {
                    "providers": [
                        {
                            "provider": "google_ai_pro",
                            "status": "ACTIVE_FREE",
                            "model": "gemini-2.5-pro",
                            "auth_type": "api_key",
                            "latency_ms": 320.0,
                            "quota_summary": {"tokens_left": 140000, "tokens_limit": 150000, "requests_left": 45, "requests_limit": 50},
                        },
                        {
                            "provider": "ollama",
                            "status": "ACTIVE_FREE",
                            "model": "qwen2.5:32b",
                            "auth_type": "local",
                            "latency_ms": 12.0,
                            "quota_summary": {"tokens_left": 999999, "tokens_limit": 999999, "requests_left": 999, "requests_limit": 999},
                        },
                    ]
                }
            if path == "/v1/models":
                return {"data": [{"id": "openquery-auto"}, {"id": "openquery-complex"}]}
            return {}

        def post_json(self, path, payload=None, timeout=None):
            if path.endswith("/compact"):
                return {"compacted_turns": 4, "chars_before": 5200, "chars_after": 320, "tokens_saved": 1220, "compacted_summary": "[Compacted Session Checkpoint]"}
            return {}

    stub = _WorkstationStub()

    # Switching mode, model, workspace, and !cd NEVER resets session_id
    oq_cli.handle_slash_command("/agent", state, stub, render_rich=False)
    oq_cli.handle_slash_command("/model google_ai_pro", state, stub, render_rich=False)
    oq_cli.handle_slash_command("/chat", state, stub, render_rich=False)
    assert state.session_id == orig_sid
    assert state.model == "google_ai_pro"

    rc_cd, _ = oq_cli.execute_shell_command(f"cd {sub}", state, render_rich=False)
    assert rc_cd == 0 and state.workspace_dir == str(sub)
    assert state.session_id == orig_sid

    rc_sh, sh_out = oq_cli.execute_shell_command("echo DIRECT_SHELL_OK", state, render_rich=False)
    assert rc_sh == 0 and "DIRECT_SHELL_OK" in sh_out and "[exit=0]" in sh_out

    # Real ACTIVE_FREE /usage & /models schema parsing
    _, usage_out = oq_cli.handle_slash_command("/usage", state, stub, render_rich=False)
    assert "google_ai_pro" in usage_out and "140000/150000" in usage_out and "45/50" in usage_out
    _, models_out = oq_cli.handle_slash_command("/models", state, stub, render_rich=False)
    assert "google_ai_pro:gemini-2.5-pro" in models_out and "ollama:qwen2.5:32b" in models_out

    # /sessions, /resume, /compact, and /help
    _, sess_out = oq_cli.handle_slash_command("/sessions", state, stub, render_rich=False)
    assert "sess_old99" in sess_out and "Fix arbiter WNS" in sess_out
    _, res_out = oq_cli.handle_slash_command("/resume 1", state, stub, render_rich=False)
    assert state.session_id == "sess_old99" and "Cut mux depth" in res_out
    _, cmp_out = oq_cli.handle_slash_command("/compact", state, stub, render_rich=False)
    assert "1220 tokens" in cmp_out
    _, help_out = oq_cli.handle_slash_command("/help", state, stub, render_rich=False)
    assert "/sessions" in help_out and "!<cmd>" in help_out


def test_canonical_lowercase_mode_agent_stream_dispatch_tab_and_cached_session_upsert(tmp_path: Path, monkeypatch):
    from app.services.memory import MemoryStore
    import app.services.memory_store as ms_mod
    import app.api.studio as st_mod
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    from prompt_toolkit.application import Application
    from prompt_toolkit.buffer import Buffer
    from prompt_toolkit.layout import Layout, Window
    from prompt_toolkit.layout.controls import BufferControl

    store = MemoryStore(
        db_path=tmp_path / "cli_sess.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    monkeypatch.setattr(ms_mod, "_store_instance", store)
    monkeypatch.setattr(query_mod, "get_memory_store", lambda: store)
    monkeypatch.setattr(st_mod, "get_memory_store", lambda: store)
    monkeypatch.setattr(query_mod, "get_provider", lambda _name: _FakeOkProvider("groq", "openai/gpt-oss-120b"))

    class _FakeMemMiss:
        def __getattr__(self, name):
            return getattr(store, name)

    monkeypatch.setattr(query_mod, "get_memory_store", lambda: _FakeMemMiss())

    client = TestClient(app)
    # 1. Startup session upsert + /sessions listing immediately non-empty
    up = client.post(
        "/api/sessions",
        json={"session_id": "s_live1", "title": "New Session", "workspace": "general", "workspace_dir": str(tmp_path), "mode": "chat", "model": "auto"},
    )
    assert up.status_code == 200
    assert len(client.get("/api/sessions").json()["sessions"]) == 1

    # 2. First query + second identical query (FTS5 prelookup cached hit) both record session turns
    r1 = client.post("/api/query", json={"query": "Unique ping latency question 9182", "workspace": "general", "session_id": "s_live1"})
    assert r1.status_code == 200
    r2 = client.post("/api/query", json={"query": "Unique ping latency question 9182", "workspace": "general", "session_id": "s_live1"})
    assert r2.status_code == 200 and r2.json()["cached_memory"] is True
    sess_after = client.get("/api/sessions/s_live1").json()
    assert sess_after["turn_count"] == 2

    # 3. Canonical lowercase state.mode (defaults to 'auto') + multiline AGENT SSE stream dispatch
    state = oq_cli.SessionState(session_id="s_live1", workspace_dir=str(tmp_path), workspace="general")
    assert state.mode == "auto"

    stream_calls = []

    class _StreamOnlyStub:
        def agent_stream(self, prompt, **kwargs):
            stream_calls.append((prompt, kwargs))
            return {"answer": "Streamed agent done", "steps": [], "provider": "google_vertex_adc", "model": "gemini-2.5-pro", "latency_ms": 10.0, "tokens_used": 9}

        def agent_run(self, prompt, **kwargs):
            raise AssertionError("Should stream when console + render_rich enabled")

        def ask(self, query, **kwargs):
            raise AssertionError("Should NEVER route [agent] mode to /api/query [CHAT]")

        def post_json(self, path, payload=None, timeout=None):
            return {}

    stub = _StreamOnlyStub()
    oq_cli.handle_slash_command("/agent", state, stub, render_rich=False)
    assert state.mode == "agent"
    console = oq_cli._make_console()
    rc, out = oq_cli.execute_prompt("line 1\n/tmp/example/foo line 2", state, stub, console=console, render_rich=True)
    assert rc == 0 and len(stream_calls) == 1
    assert "agent" == state.mode

    # 4. Empty-buffer Tab (c-i) 4-mode cycle: agent -> plan -> chat -> auto -> agent
    kb = oq_cli._build_key_bindings(state, client=stub, console=console)
    tab_bindings = kb.get_bindings_for_keys(("c-i",))
    assert any(b.eager() for b in tab_bindings)
    assert any(True for _ in kb.get_bindings_for_keys(("c-o",)))
    oq_cli.handle_slash_command("/auto", state, stub, render_rich=False)
    assert state.mode == "auto"
    assert [oq_cli._toggle_mode(state, stub) for _ in range(4)] == ["agent", "plan", "chat", "auto"]
    assert oq_cli._is_slash_command("/tmp/example/foo line 2") is False
    assert oq_cli._is_slash_command("/agent") is True


def test_auto_routing_plan_completer_undo_and_agents_md(tmp_path: Path, monkeypatch):
    from prompt_toolkit.document import Document
    import app.services.workspace_agent as wa_mod
    from app.services.fallback import FallbackStrategy

    # 1. resolve_execution_mode heuristic + explicit modes
    assert oq_cli.resolve_execution_mode("What is Ethernet?", "auto") == "chat"
    assert oq_cli.resolve_execution_mode("Fix bug in rtl/top.sv", "auto") == "agent"
    assert oq_cli.resolve_execution_mode("Inspect @sdk/oq_cli.py", "auto") == "agent"
    assert oq_cli.resolve_execution_mode("Run pytest now", "auto") == "agent"
    assert oq_cli.resolve_execution_mode("What is Ethernet?", "plan") == "plan"
    assert oq_cli.resolve_execution_mode("What is Ethernet?", "agent") == "agent"
    assert oq_cli.resolve_execution_mode("Fix bug in top.sv", "chat") == "chat"

    # 2. @file fuzzy completer skips .git/node_modules/__pycache__ and completes depth <= 3
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("x")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "x.pyc").write_text("x")
    sub = tmp_path / "rtl" / "sub"
    sub.mkdir(parents=True)
    (sub / "arbiter_core.sv").write_text("module a; endmodule\n")
    st = oq_cli.SessionState(workspace_dir=str(tmp_path))
    comp = oq_cli.SlashAndFileCompleter(st)
    got_fuzzy = [c.text for c in comp.get_completions(Document("check @arbcore"), None)]
    assert "rtl/sub/arbiter_core.sv" in got_fuzzy
    assert not any(".git" in g or "__pycache__" in g for g in got_fuzzy)

    # 3. AGENTS.md auto-loading + /undo checkpoint restore + expand_last_turn
    (tmp_path / "AGENTS.md").write_text("RULE: Always run pytest after edits.", encoding="utf-8")
    target_f = tmp_path / "app.py"
    target_f.write_text("v = 1\n", encoding="utf-8")
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    seen_agents_sys = []

    class _EditProv:
        model = "mock-pro"
        def __init__(self):
            self.n = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, **kw):
            self.n += 1
            if self.n == 1:
                seen_agents_sys.extend(m["content"] for m in messages if m.get("role") == "system" and "AGENTS.md" in m.get("content", ""))
                return ProviderResponse(
                    "Need to update v to 2.",
                    self.model, 10, 0.0, provider="google_ai_pro",
                    tool_calls=[
                        {"id": "e1", "type": "function", "function": {"name": "edit_file", "arguments": json.dumps({"path": "app.py", "old_text": "v = 1", "new_text": "v = 2"})}},
                        {"id": "e2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "created.txt", "content": "new\n"})}},
                    ],
                    finish_reason="tool_calls",
                )
            return ProviderResponse("Updated app.py cleanly.", self.model, 8, 0.0, provider="google_ai_pro")

    prov = _EditProv()
    monkeypatch.setattr(wa_mod, "get_provider", lambda _n: prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, *a, **kw: ["google_ai_pro"])

    api_client = TestClient(app)
    r = api_client.post("/api/agent/run", json={"prompt": "Update app.py", "workspace_dir": str(tmp_path)})
    assert r.status_code == 200
    body = r.json()
    assert seen_agents_sys and "Always run pytest" in seen_agents_sys[0]
    assert target_f.read_text() == "v = 2\n"
    assert (tmp_path / "created.txt").exists()

    # Feed snapshots into SessionState -> /undo restores app.py to "v = 1\n" and removes created.txt
    st.undo_history.append(body["file_snapshots"])
    st.last_turn_steps = body["steps"]
    cont_u, undo_msg = oq_cli.handle_slash_command("/undo", st, api_client, render_rich=False)
    assert cont_u is True
    assert "Restored 1 file" in undo_msg and "Removed 1 new file" in undo_msg
    assert target_f.read_text() == "v = 1\n"
    assert not (tmp_path / "created.txt").exists()

    exp_txt = oq_cli.expand_last_turn(st, render_rich=False)
    assert "edit_file" in exp_txt and "write_file" in exp_txt


def test_chat_live_spinner_elapsed_timer(tmp_path: Path, monkeypatch):
    import io
    import time
    from rich.console import Console
    from rich.spinner import Spinner as _OrigSpinner

    spinner_texts = []

    class _SpySpinner(_OrigSpinner):
        def __init__(self, name, text="", **kwargs):
            spinner_texts.append(str(text))
            super().__init__(name, text=text, **kwargs)

        def update(self, *, text="", **kwargs):
            spinner_texts.append(str(text))
            return super().update(text=text, **kwargs)

    monkeypatch.setattr(oq_cli, "Spinner", _SpySpinner)

    state = oq_cli.SessionState(session_id="s_spin1", workspace_dir=str(tmp_path), mode="chat", model="auto")
    buf = io.StringIO()
    console = Console(file=buf, force_terminal=True, force_interactive=True, width=120)

    class _SlowChatStub:
        def post_json(self, path, payload=None, timeout=None):
            return {}

        def ask(self, query, **kwargs):
            # Sleep slightly > 1.05s so background timer thread ticks Elapsed 0s -> Elapsed 1s
            time.sleep(1.1)
            return {
                "response": "Pong from chat",
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "latency_ms": 1100.0,
                "tokens_used": 14,
                "cached_memory": False,
                "conversation_id": "s_spin1",
            }

    rc, _ = oq_cli.execute_prompt("Explain AXI", state, _SlowChatStub(), console=console, render_rich=True)
    rendered = buf.getvalue()
    assert rc == 0
    assert state.total_turns == 1
    assert state.total_tokens == 14
    assert any("[CHAT] Thinking (tier=auto) • Elapsed 0s • Ctrl+C to cancel" in t for t in spinner_texts)
    assert any("[CHAT] Thinking (tier=auto) • Elapsed 1s • Ctrl+C to cancel" in t for t in spinner_texts)
    assert "Pong from chat" in rendered


def test_multiline_paste_keybindings_and_max_steps_120(tmp_path: Path, monkeypatch):
    import inspect
    import threading
    import time
    from prompt_toolkit import PromptSession
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    import app.services.workspace_agent as wa_mod
    from app.api.agent import AgentRunRequest
    from app.services.fallback import FallbackStrategy
    from openquery import OpenQueryClient

    # 1. Verify no broken is_pasting condition remains and PromptSession works cleanly
    assert not hasattr(oq_cli, "is_pasting")
    assert oq_cli.HAS_PROMPT_TOOLKIT and oq_cli.HAS_RICH
    st = oq_cli.SessionState(workspace_dir=str(tmp_path))
    kb = oq_cli._build_key_bindings(st)

    cases = [
        ("enter_submit", ["hello\r"], "hello"),
        ("backslash_continuation", ["line1\\\r", "line2\r"], "line1\nline2"),
        ("ctrl_j", ["a\n", "b\r"], "a\nb"),
        ("alt_enter", ["a\x1b\r", "b\r"], "a\nb"),
        ("shift_enter_csiu", ["a\x1b[13;2u", "b\r"], "a\nb"),
        ("shift_enter_modify_other", ["a\x1b[27;2;13~", "b\r"], "a\nb"),
        ("bracketed_paste", ["\x1b[200~p1\np2\r\np3\x1b[201~", "\r"], "p1\np2\np3"),
        ("rapid_unbracketed_paste", ["u1\ru2\r"], "u1\nu2"),
    ]
    for name, chunks, expected in cases:
        with create_pipe_input() as inp:
            sess = PromptSession(multiline=True, key_bindings=kb, input=inp, output=DummyOutput())

            def _feed(c=chunks, pipe=inp):
                for ch in c:
                    time.sleep(0.025)
                    pipe.send_text(ch)

            th = threading.Thread(target=_feed, daemon=True)
            th.start()
            got = sess.prompt("> ")
            th.join(timeout=1.5)
            assert got == expected, f"{name}: got {got!r} != {expected!r}"

    # 2. Verify max_steps=120 defaults across SDK, backend API, and workspace_agent without 32-step cap
    assert inspect.signature(OpenQueryClient.agent_run).parameters["max_steps"].default == 120
    assert inspect.signature(OpenQueryClient.agent_stream).parameters["max_steps"].default == 120
    assert inspect.signature(wa_mod.run_workspace_agent).parameters["max_steps"].default == 120
    assert AgentRunRequest(prompt="hi").max_steps == 120

    # Confirm >32 steps execute cleanly when requested (no stale min(..., 32) clamp)
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    class _ManyStepProv:
        model = "mock-120"
        def __init__(self):
            self.calls = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, **kw):
            self.calls += 1
            if self.calls <= 35:
                return ProviderResponse(
                    f"step {self.calls}",
                    self.model, 2, 0.0, provider="groq",
                    tool_calls=[{"id": f"c{self.calls}", "type": "function", "function": {"name": "list_dir", "arguments": json.dumps({"path": ".", "note": self.calls})}}],
                    finish_reason="tool_calls",
                )
            return ProviderResponse("Finished 35 steps.", self.model, 2, 0.0, provider="groq")

    prov = _ManyStepProv()
    monkeypatch.setattr(wa_mod, "get_provider", lambda _n: prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, *a, **kw: ["groq"])
    api_client = TestClient(app)
    r = api_client.post("/api/agent/run", json={"prompt": "Run 35 steps", "workspace_dir": str(tmp_path)})
    assert r.status_code == 200
    assert len(r.json()["steps"]) == 35


def test_cli_recommend_provider_json():
    class _KeysStub:
        def get_json(self, path, timeout=None):
            assert path == "/api/keys/status"
            return {
                "spend_lock_enabled": True,
                "providers": [
                    {
                        "provider": "google_vertex_adc",
                        "status": "ACTIVE_FREE",
                        "model": "gemini-3.1-pro-preview",
                        "auth_type": "adc",
                        "latency_ms": 900.0,
                        "disabled_by_spend_lock": False,
                        "quota_summary": {"requests_left": 45, "requests_limit": 50, "tokens_left": 140000, "percent_left": 90.0},
                    },
                    {
                        "provider": "groq",
                        "status": "ACTIVE_FREE",
                        "model": "llama-3.3-70b-versatile",
                        "auth_type": "api_key",
                        "latency_ms": 250.0,
                        "disabled_by_spend_lock": False,
                        "quota_summary": {"requests_left": 950, "requests_limit": 1000, "tokens_left": 480000, "percent_left": 95.0},
                    },
                    {
                        "provider": "google_ai_pro",
                        "status": "RATE_LIMITED_TEMP",
                        "model": "gemini-2.5-pro",
                        "auth_type": "api_key",
                        "latency_ms": 800.0,
                        "disabled_by_spend_lock": False,
                        "quota_summary": {"requests_left": 10, "requests_limit": 50, "tokens_left": 50000, "percent_left": 20.0},
                    },
                    {
                        "provider": "openrouter_free",
                        "status": "ACTIVE_FREE",
                        "model": "qwen/qwen3-coder:free",
                        "auth_type": "api_key",
                        "latency_ms": 400.0,
                        "disabled_by_spend_lock": False,
                        "quota_summary": {"requests_left": 0, "requests_limit": 200, "tokens_left": 0, "percent_left": 0.0},
                    },
                    {
                        "provider": "openai",
                        "status": "ACTIVE_FREE",
                        "model": "gpt-4o",
                        "auth_type": "api_key",
                        "latency_ms": 200.0,
                        "disabled_by_spend_lock": True,
                        "quota_summary": {"requests_left": 100, "requests_limit": 100, "tokens_left": 100000, "percent_left": 100.0},
                    },
                ],
            }

    stub = _KeysStub()
    rc_c, out_c = oq_cli.run_cli(["--recommend", "-b", "Generate Verilator testbench and pytest retries"], client=stub)
    assert rc_c == 0
    rec_c = json.loads(out_c)
    assert rec_c["complexity"] == "COMPLEX"
    assert rec_c["task_profile"] == "coding"
    assert rec_c["recommended_provider"] == "google_vertex_adc"
    assert "openrouter_free" not in rec_c["fallback_order"]  # 0 quota excluded
    assert "openai" not in rec_c["fallback_order"]  # spend-locked excluded
    assert rec_c["fallback_order"][-1] == "google_ai_pro"  # rate-limited degraded behind ACTIVE_FREE

    rc_s, out_s = oq_cli.run_cli(["--recommend", "--complexity", "SIMPLE"], client=stub)
    assert rc_s == 0
    rec_s = json.loads(out_s)
    assert rec_s["complexity"] == "SIMPLE"
    assert rec_s["task_profile"] == "simple"
    assert rec_s["recommended_provider"] == "groq"
    assert rec_s["fallback_order"][0] == "groq"


def test_cli_compact_and_checkpoint_handoff(tmp_path: Path):
    big_log = "\n".join(f"log_line_{i}: compiling module_{i}" for i in range(1, 250))

    class _CompactStub:
        def __init__(self):
            self.agent_prompts = []
            self.chat_prompts = []

        def post_json(self, path, payload=None, timeout=None):
            return {}

        def agent_run(self, prompt, **kwargs):
            self.agent_prompts.append(prompt)
            return {
                "answer": big_log,
                "files_modified": ["rtl/arbiter.sv", "tb/test_arbiter.py"],
                "steps": [
                    {"step_num": 1, "tool_name": "edit_file", "arguments": {"path": "rtl/arbiter.sv"}, "success": True, "duration_ms": 5.0},
                    {"step_num": 2, "tool_name": "run_command", "arguments": {"command": "pytest"}, "success": False, "duration_ms": 18.0},
                ],
                "file_snapshots": {str(tmp_path / "rtl/arbiter.sv"): "old"},
                "provider": "google_vertex_adc",
                "model": "gemini-3.1-pro-preview",
                "tokens_used": 42,
                "latency_ms": 210.0,
            }

        def ask(self, query, **kwargs):
            self.chat_prompts.append(query)
            return {
                "response": big_log,
                "provider": "groq",
                "model": "openai/gpt-oss-120b",
                "tokens_used": 18,
                "latency": 0.15,
            }

    stub = _CompactStub()

    # 1. --agent --compact -b appends constraint & caps output cleanly
    rc_a, out_a = oq_cli.run_cli(["--agent", "--compact", "--workspace-dir", str(tmp_path), "-b", "Fix arbiter"], client=stub)
    assert rc_a == 0
    assert stub.agent_prompts and "Return only: files modified, exact pass/fail exit status, and <=15 lines" in stub.agent_prompts[0]
    assert "Files modified: rtl/arbiter.sv, tb/test_arbiter.py" in out_a
    assert "Status: FAIL (1 failed step(s))" in out_a
    assert "lines truncated under --compact" in out_a
    assert len(out_a.splitlines()) <= 20

    # 2. -p --compact caps [CHAT] output cleanly
    rc_p, out_p = oq_cli.run_cli(["-p", "--compact", "Summarize errors"], client=stub)
    assert rc_p == 0
    assert stub.chat_prompts and "<=15 lines" in stub.chat_prompts[0]
    assert "lines truncated under --compact" in out_p
    assert len(out_p.splitlines()) <= 18

    # 3. /checkpoint writes HANDOFF.md with modified files, last command status, and next step -> safe /clear
    state = oq_cli.SessionState(session_id="ckpt01", workspace_dir=str(tmp_path), workspace="general", mode="agent")
    oq_cli.execute_shell_command("echo VERILATOR_OK", state, render_rich=False)
    state.last_modified_files.append("rtl/arbiter.sv")
    cont, ckpt_out = oq_cli.handle_slash_command("/checkpoint Re-run yosys synth", state, stub, render_rich=False)
    assert cont is True
    handoff_file = tmp_path / "HANDOFF.md"
    assert handoff_file.is_file()
    handoff_txt = handoff_file.read_text(encoding="utf-8")
    assert "ckpt01" in handoff_txt and "rtl/arbiter.sv" in handoff_txt
    assert "exit=0" in handoff_txt and "Re-run yosys synth" in handoff_txt
    assert "HANDOFF.md" in ckpt_out

    oq_cli.handle_slash_command("/clear", state, stub, render_rich=False)
    assert state.session_id != "ckpt01"
    assert state.total_turns == 0 and state.last_modified_files == [] and state.last_cmd_status is None
    assert handoff_file.is_file()

