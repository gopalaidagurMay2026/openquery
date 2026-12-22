"""Tests for OpenQuery Code Agent local execution, sandboxing, and self-healing verification loop."""

import json
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.services.fallback import FallbackStrategy
from app.services.providers import ProviderResponse
import app.services.workspace_agent as wa_mod


def test_workspace_allowlist_and_path_traversal_sandboxing(tmp_path: Path):
    # Outside . and . must be rejected
    for forbidden in ("/etc", "/tmp", "/"):
        with pytest.raises(ValueError, match="outside allowed roots"):
            wa_mod.validate_workspace_dir(forbidden)

    client = TestClient(app)
    r = client.post(
        "/api/agent/run",
        json={"prompt": "list files", "workspace_dir": "/etc", "auto_approve_safe": True},
    )
    assert r.status_code == 400
    assert "outside allowed roots" in r.json()["detail"]

    # Approved workspace roots resolve cleanly when directory exists
    assert wa_mod.validate_workspace_dir(".") == Path(".").resolve()
    if Path(".").is_dir():
        assert wa_mod.validate_workspace_dir(".") == Path(".").resolve()

    # Path traversal inside an allowed workspace still raises ValueError
    with pytest.raises(ValueError, match="escapes workspace"):
        wa_mod.resolve_safe_path(str(tmp_path), "../../etc/passwd")


def test_destructive_commands_blocked_and_readonly_toggle(tmp_path: Path, monkeypatch):
    ws = tmp_path / "asic_proj"
    ws.mkdir()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    for bad_cmd in ("rm -rf /", "sudo rm -rf ./build", "echo hi && sudo ls", "mkfs.ext4 /dev/sda", "dd if=/dev/zero of=/dev/sda"):
        with pytest.raises(ValueError, match="Blocked"):
            wa_mod._tool_run_command(str(ws), bad_cmd, auto_approve_safe=True)

    # Read-only mode blocks writes & shell execution even inside allowed workspace
    with pytest.raises(PermissionError):
        wa_mod._tool_write_file(str(ws), "a.sv", "module a; endmodule", False, set())
    with pytest.raises(PermissionError):
        wa_mod._tool_run_command(str(ws), "echo ok", False)

    seen_tools = []
    seen_sys = []

    class _ReadOnlyProv:
        model = "mock-ro"
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, tools=None, **kw):
            seen_sys.append(messages[0]["content"])
            seen_tools.append([t["function"]["name"] for t in (tools or [])])
            return ProviderResponse("Inspected in read-only mode.", self.model, 10, 0.0, provider="groq")

    monkeypatch.setattr(wa_mod, "get_provider", lambda name: _ReadOnlyProv())
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["groq"])
    client = TestClient(app)
    r = client.post("/api/agent/run", json={"prompt": "Inspect files", "workspace_dir": str(ws), "auto_approve_safe": False})
    assert r.status_code == 200, r.text
    assert seen_tools[0] == ["list_dir", "read_file", "search_files"]
    assert "READ-ONLY" in seen_sys[0]


def test_iterative_write_verify_fix_loop_and_prompt_grounding(tmp_path: Path, monkeypatch):
    ws = tmp_path / "kv_cache_engine"
    ws.mkdir()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    captured_system_prompts = []

    class _SelfHealingProv:
        model = "gemini-2.5-pro"
        def __init__(self):
            self.call = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, tools=None, **kw):
            captured_system_prompts.append((messages[0]["content"], [t["function"]["name"] for t in (tools or [])]))
            self.call += 1
            if self.call == 1:
                # Step 1: Write broken module + test
                return ProviderResponse(
                    content="Creating initial design and test.",
                    model=self.model,
                    tokens_used=20,
                    cost=0.0,
                    provider="google_vertex_adc",
                    tool_calls=[
                        {"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "mod.py", "content": "def add(a, b):\n    return a - b\n"})}},
                        {"id": "c2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "test_mod.py", "content": "from mod import add\nassert add(2, 3) == 5\nprint('PASS')\n"})}},
                    ],
                    finish_reason="tool_calls",
                )
            if self.call == 2:
                # Step 2: Run local verification command -> fails AssertionError
                return ProviderResponse(
                    content="Running verification check.",
                    model=self.model,
                    tokens_used=15,
                    cost=0.0,
                    provider="google_vertex_adc",
                    tool_calls=[
                        {"id": "c3", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "python3 test_mod.py"})}}
                    ],
                    finish_reason="tool_calls",
                )
            if self.call == 3:
                # Step 3: Fix bug and re-verify
                return ProviderResponse(
                    content="Fixing operator bug and re-verifying.",
                    model=self.model,
                    tokens_used=20,
                    cost=0.0,
                    provider="google_vertex_adc",
                    tool_calls=[
                        {"id": "c4", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "mod.py", "content": "def add(a, b):\n    return a + b\n"})}},
                        {"id": "c5", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "python3 test_mod.py"})}},
                    ],
                    finish_reason="tool_calls",
                )
            # Step 4: Inspect exit=0 and summarize
            return ProviderResponse(
                content="Fixed mod.py and verified `python3 test_mod.py` passed (`[exit=0] PASS`).",
                model=self.model,
                tokens_used=15,
                cost=0.0,
                provider="google_vertex_adc",
            )

    prov = _SelfHealingProv()
    monkeypatch.setattr(wa_mod, "get_provider", lambda name: prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["google_vertex_adc"])

    client = TestClient(app)
    r = client.post(
        "/api/agent/run",
        json={
            "prompt": "Build kv_cache_engine module, test it, fix bugs, and re-verify",
            "workspace_dir": str(ws),
            "auto_approve_safe": True,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert sorted(body["files_modified"]) == ["mod.py", "test_mod.py"]
    assert [s["tool_name"] for s in body["steps"]] == [
        "write_file",
        "write_file",
        "run_command",
        "write_file",
        "run_command",
    ]
    assert "[exit=1]" in body["steps"][2]["output_preview"]
    assert "[exit=0]" in body["steps"][4]["output_preview"]
    assert "PASS" in body["answer"]

    sys_msg, tool_names = captured_system_prompts[0]
    assert "Ubuntu WSL" in sys_msg
    assert "NEVER claim to be sandboxed" in sys_msg
    assert "Prefer `edit_file` over `write_file`" in sys_msg
    assert "iterative steps" in sys_msg
    assert "verilator" in sys_msg and "yosys" in sys_msg and "pytest" in sys_msg
    assert set(tool_names) == {"list_dir", "read_file", "edit_file", "write_file", "search_files", "run_command"}


def test_edit_file_exact_replacement_and_security(tmp_path: Path, monkeypatch):
    ws = tmp_path / "large_rtl"
    ws.mkdir()
    target = ws / "top.sv"
    target.write_text("module top;\n  wire a = 1'b0;\n  wire b = 1'b1;\nendmodule\n")
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    modified: set[str] = set()
    res = wa_mod._tool_edit_file(
        str(ws),
        "top.sv",
        "wire a = 1'b0;",
        "wire a = 1'b1;",
        auto_approve_safe=True,
        files_modified=modified,
    )
    assert "Edited top.sv" in res
    assert modified == {"top.sv"}
    assert "wire a = 1'b1;\n  wire b = 1'b1;" in target.read_text()

    # Non-matching old_text fails cleanly
    with pytest.raises(ValueError, match="old_text not found"):
        wa_mod._tool_edit_file(str(ws), "top.sv", "nonexistent", "x", True, modified)

    # Path traversal fails cleanly
    with pytest.raises(ValueError, match="escapes workspace"):
        wa_mod._tool_edit_file(str(ws), "../escape.sv", "a", "b", True, modified)

    # Read-only mode blocks edit_file
    with pytest.raises(PermissionError, match="edit_file blocked"):
        wa_mod._tool_edit_file(str(ws), "top.sv", "wire a", "wire x", False, modified)

    # Default AgentRunRequest / agent endpoint / agent function max_steps is 120
    from app.api.agent import AgentRunRequest
    import inspect
    assert AgentRunRequest(prompt="hi").max_steps == 120
    assert inspect.signature(wa_mod.run_workspace_agent).parameters["max_steps"].default == 120


def test_empty_write_rejection_and_duplicate_loop_breaker(tmp_path: Path, monkeypatch):
    ws = tmp_path / "loop_ws"
    ws.mkdir()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    modified: set[str] = set()
    for bad_content in ("", "   \n\t "):
        err = wa_mod._tool_write_file(str(ws), "empty.sv", bad_content, True, modified)
        assert "ERROR: 'content' argument was missing or empty" in err
        assert not (ws / "empty.sv").exists()
        assert modified == set()

    # Duplicate tool calls + empty write_file failures trigger loop breaker & concise Final Summary
    seen_hints: list[str] = []

    class _LoopingProv:
        model = "mock-looper"
        def __init__(self):
            self.calls = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, **kw):
            self.calls += 1
            for m in messages:
                if m.get("role") == "system" and "LOOP BREAKER HINT" in m.get("content", ""):
                    seen_hints.append(m["content"])
            # Repeatedly issue the exact same empty write_file call
            return ProviderResponse(
                content="Trying empty write again.",
                model=self.model,
                tokens_used=10,
                cost=0.0,
                provider="nvidia_nim",
                tool_calls=[
                    {
                        "id": f"dup_{self.calls}",
                        "type": "function",
                        "function": {"name": "write_file", "arguments": json.dumps({"path": "out.sv", "content": ""})},
                    }
                ],
                finish_reason="tool_calls",
            )

    prov = _LoopingProv()
    monkeypatch.setattr(wa_mod, "get_provider", lambda name: prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["nvidia_nim"])

    client = TestClient(app)
    r = client.post(
        "/api/agent/run",
        json={"prompt": "Create out.sv", "workspace_dir": str(ws), "auto_approve_safe": True, "max_steps": 8},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Call 1 runs empty write -> error; Call 2 blocked (consecutive_dup=1 + hint injected); Call 3 aborts cleanly (consecutive_dup=2)
    assert prov.calls == 3
    assert len(seen_hints) >= 1
    assert "<= 80 lines" in seen_hints[0]
    assert "Duplicate tool call" in body["steps"][1]["output_preview"]
    assert "Final Summary:" in body["answer"]
    assert "Files created/edited: none" in body["answer"]
    assert "Next steps:" in body["answer"]


def test_session_3tier_memory_compaction_35_sessions_and_sse_stream(tmp_path: Path, monkeypatch):
    from app.services.memory import MemoryStore
    import app.services.memory_store as ms_mod
    import app.api.studio as st_mod
    import app.api.query as q_mod

    store = MemoryStore(
        db_path=tmp_path / "mem.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    monkeypatch.setattr(ms_mod, "_store_instance", store)
    monkeypatch.setattr(st_mod, "get_memory_store", lambda: store)
    monkeypatch.setattr(q_mod, "get_memory_store", lambda: store)

    # 1. Persist 35 sessions -> all 35 retained and resolvable by index/ID
    for i in range(1, 36):
        store.record_session_turn(
            session_id=f"sess_{i:02d}",
            mode="CHAT",
            provider="groq",
            model="llama",
            user_prompt=f"Session {i} design question",
            response_text=f"Answer {i}",
            workspace="general",
        )
    listed = store.list_sessions(limit=50)
    assert len(listed) == 35
    resolved = store.get_session("1")
    assert resolved is not None and resolved["session_id"] == "sess_35"

    # 2. Cross-mode & cross-model continuity + auto-compaction + FTS5 recall under single session_id
    sid = "unified_s1"
    store.record_session_turn(sid, "CHAT", "google_ai_pro", "gemini-2.5-pro", "Design AXI4 arbiter priority WRR", "Decision: use weighted round-robin with 4 lanes.", workspace="general", auto_compact_chars=300, hot_window=3)
    store.record_session_turn(sid, "AGENT", "nvidia_nim", "nemotron", "Edit arbiter.sv weights", "Updated arbiter.sv " + ("padding " * 80), files_modified=["arbiter.sv"], commands_run=["`verilator --lint-only` ([exit=0])"], workspace="general", auto_compact_chars=300, hot_window=3)
    store.record_session_turn(sid, "CHAT", "groq", "gpt-oss-120b", "Explain reset polarity", "Active-low async reset rst_n.", workspace="general", auto_compact_chars=300, hot_window=3)
    store.record_session_turn(sid, "CHAT", "ollama", "qwen2.5:14b", "Check clock frequency", "Target 1.6 GHz.", workspace="general", auto_compact_chars=300, hot_window=3)
    turn5 = store.record_session_turn(sid, "AGENT", "openrouter_free", "nemotron:free", "Run lint check", "Verilator clean.", files_modified=["tb_arb.py"], workspace="general", auto_compact_chars=300, hot_window=3)
    assert turn5["compacted"] is not None
    assert turn5["compacted"]["compacted_turns"] >= 1

    hier = store.build_hierarchical_context(sid, "What did we decide about AXI4 arbiter weights?", workspace="general", hot_window=3)
    assert hier["has_checkpoint"] is True
    assert len(hier["hot_turns"]) == 3
    assert any("arbiter" in h["user_prompt"].lower() for h in hier["fts_hits"])
    assert "[Compacted Session Checkpoint]" in hier["prompt_block"]
    assert "Turn #3 | CHAT | groq/gpt-oss-120b" in hier["prompt_block"]

    # 3. SSE /api/agent/stream emits step_start, tool_call, tool_result, final + self-deadlock curl block
    ws = tmp_path / "sse_ws"
    ws.mkdir()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))

    curl_err = wa_mod._tool_run_command(str(ws), "curl http://localhost:8000/api/keys/status", True)
    assert "Self-deadlock prevention" in curl_err

    class _StreamProv:
        model = "gemini-3.1-flash-lite"
        def __init__(self):
            self.n = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, **kw):
            self.n += 1
            if self.n == 1:
                assert any("[Compacted Session Checkpoint]" in m.get("content", "") for m in messages if m.get("role") == "system")
                return ProviderResponse(
                    "", self.model, 15, 0.0, provider="google_ai_pro",
                    tool_calls=[{"id": "s1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "ok.txt", "content": "hello sse\n"})}}],
                    finish_reason="tool_calls",
                )
            return ProviderResponse("Done via stream.", self.model, 12, 0.0, provider="google_ai_pro")

    prov = _StreamProv()
    monkeypatch.setattr(wa_mod, "get_provider", lambda name: prov)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["google_ai_pro"])

    client = TestClient(app)
    r = client.post(
        "/api/agent/stream",
        json={"prompt": "Write ok.txt in AXI4 arbiter session", "workspace_dir": str(ws), "session_id": sid, "max_steps": 6},
    )
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    events = []
    cur_ev = None
    for line in r.text.splitlines():
        if line.startswith("event:"):
            cur_ev = line.split(":", 1)[1].strip()
        elif line.startswith("data:") and cur_ev:
            events.append((cur_ev, json.loads(line.split(":", 1)[1].strip())))
            cur_ev = None
    ev_names = [e[0] for e in events]
    assert "step_start" in ev_names
    assert "tool_call" in ev_names
    assert "tool_result" in ev_names
    assert "final" in ev_names
    step_ev = dict(events)["step_start"]
    assert step_ev["provider"] == "google_ai_pro"
    assert "elapsed_s" in step_ev and "eta_s" in step_ev
    compact_resp = client.post(f"/api/sessions/{sid}/compact")
    assert compact_resp.status_code == 200
    assert "compacted_summary" in compact_resp.json()
