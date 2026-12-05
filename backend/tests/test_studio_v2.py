from pathlib import Path
import json
import subprocess
import sys

from fastapi.testclient import TestClient
import httpx
import pytest

from app.main import app
from app.services.fallback import FallbackStrategy, get_circuit_breaker
from app.services.key_watchdog import KeyStatus, build_quota_summary
from app.services.memory_store import MemoryStore, get_memory_store
from app.services.providers import ProviderResponse
from app.services.scheduler import StudioScheduler
from app.services.skill_forge import SkillForge
from scripts.doc_to_md import convert_to_markdown, sanitize_markdown_text
from scripts.log_slicer import slice_log
from scripts.md_export import export_markdown
from scripts.md_lint_clean import lint_and_clean_markdown
from scripts.repo_digest import build_repo_digest
from scripts.test_runner import run_local_check


@pytest.fixture(autouse=True)
def clean_breaker():
    get_circuit_breaker().reset()
    yield
    get_circuit_breaker().reset()


def test_memory_store_fts5_prelookup_and_sha256_stale_invalidation(tmp_path: Path):
    store = MemoryStore(
        db_path=tmp_path / "openquery_memory.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    store.store_query_summary(
        raw_query="Explain Verilog clock domain crossing FIFO design",
        summary_3_bullets="- Use dual-flop synchronizer\n- Gray-code pointers\n- Full/empty comparators",
        workspace="general",
        full_response="Detailed CDC FIFO guide with Gray pointers.",
        file_refs=["rtl/cdc_fifo.sv"],
        model_used="nvidia_nim/nemotron",
    )

    # Exact/high-similarity hit >= 0.90
    hit = store.prelookup("Explain Verilog clock domain crossing FIFO design", workspace="general")
    assert hit["mode"] == "exact_hit"
    assert "Gray-code" in hit["exact_hit"]["summary_3_bullets"]

    # Partial overlap 0.60-0.89 injects compact context
    rel = store.prelookup("Verilog clock domain FIFO", workspace="general")
    assert rel["mode"] in ("exact_hit", "context_inject")

    # Summary stale marking
    assert store.mark_summaries_stale("rtl/cdc_fifo.sv") == 1
    assert store.prelookup("Explain Verilog clock domain crossing FIFO design", workspace="general")["mode"] == "miss"

    # doc_cache SHA-256 stale invalidation
    src_file = tmp_path / "spec.txt"
    src_file.write_text("Version 1 content")
    md_file = tmp_path / "doc_cache" / "spec.md"
    md_file.write_text("# Spec\nVersion 1")
    from app.services.memory_store import sha256_file
    store.upsert_doc_cache(str(src_file), sha256_file(src_file), str(md_file), 16, workspace="general")
    assert store.get_doc_cache(str(src_file))["status"] == "ACTIVE"

    src_file.write_text("Version 2 mutated content")
    assert store.get_doc_cache(str(src_file))["status"] == "STALE"


def test_all_6_local_utility_scripts(tmp_path: Path, monkeypatch):
    # Redirect singleton memory_store to tmp_path so doc_to_md doesn't touch prod db
    tmp_store = MemoryStore(
        db_path=tmp_path / "mem.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    import app.services.memory_store as ms_mod
    import scripts.doc_to_md as d2m_mod
    monkeypatch.setattr(ms_mod, "_store_instance", tmp_store)
    monkeypatch.setattr(d2m_mod, "get_memory_store", lambda: tmp_store)

    # 1. doc_to_md + non-printable control-char stripping on HTML & CSV
    assert "\x00" not in sanitize_markdown_text("Hello\x00\x07World\x1b[31m")
    html_src = tmp_path / "sample.html"
    html_src.write_text("<h1>Title\x00</h1><p>Body with clean text.</p>")
    res_html = convert_to_markdown(str(html_src), workspace="general")
    assert res_html["cache_hit"] is False
    assert "# Title" in Path(res_html["md_path"]).read_text()
    assert "\x00" not in Path(res_html["md_path"]).read_text()
    res_html_2 = convert_to_markdown(str(html_src), workspace="general")
    assert res_html_2["cache_hit"] is True

    # 2. md_export (HTML, DOCX, PDF) + doc_to_md roundtrip on exported PDF & DOCX
    md_src = tmp_path / "report.md"
    md_src.write_text("# UALink Report\n\nAll 4 lanes verified cleanly.\n")
    exp_html = export_markdown(str(md_src), "html")
    exp_docx = export_markdown(str(md_src), "docx")
    exp_pdf = export_markdown(str(md_src), "pdf")
    assert Path(exp_html["output_path"]).exists()
    assert Path(exp_docx["output_path"]).exists()
    assert Path(exp_pdf["output_path"]).read_bytes().startswith(b"%PDF-1.4")

    pdf_back = convert_to_markdown(exp_pdf["output_path"], workspace="general")
    assert "UALink Report" in Path(pdf_back["md_path"]).read_text()
    docx_back = convert_to_markdown(exp_docx["output_path"], workspace="general")
    assert "All 4 lanes verified cleanly" in Path(docx_back["md_path"]).read_text()

    # 3. md_lint_clean
    dirty_md = tmp_path / "dirty.md"
    dirty_md.write_text("# Header\x07   \n```python\nprint(1)\n")
    lint_before = lint_and_clean_markdown(str(dirty_md), fix=False)
    assert lint_before["clean"] is False
    lint_fixed = lint_and_clean_markdown(str(dirty_md), fix=True)
    assert lint_fixed["fixed"] is True
    assert lint_and_clean_markdown(str(dirty_md), fix=False)["clean"] is True

    # 4. repo_digest
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl" / "arb.sv").write_text("module arb(input logic clk);\nendmodule\n")
    digest = build_repo_digest(str(tmp_path))
    assert "arb.sv -> [arb]" in digest
    assert len(digest.splitlines()) <= 40

    # 5. test_runner
    t_file = tmp_path / "test_ok.py"
    t_file.write_text("def test_pass():\n    assert 1 + 1 == 2\n")
    tr = run_local_check("pytest", str(t_file))
    assert tr["passed"] is True

    # 6. log_slicer
    log_file = tmp_path / "sim.log"
    lines = [f"line {i}" for i in range(1, 50)]
    lines[25] = "FATAL ERROR: CRC mismatch on flit 42"
    log_file.write_text("\n".join(lines))
    sliced = slice_log(str(log_file), window=15)
    assert "CRC mismatch" in sliced
    assert len(sliced.splitlines()) <= 40


def test_skill_forge_generates_intercepts_and_lru_cleanup(tmp_path: Path):
    store = MemoryStore(
        db_path=tmp_path / "forge.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    forge = SkillForge(store=store)

    # First occurrence does not forge
    assert forge.observe_and_maybe_forge("Digest repository /tmp/a", ["list_dir"], "ok", "general") is None
    # Second occurrence forges + self-tests + auto-approves
    rec = forge.observe_and_maybe_forge("Digest repository /tmp/b", ["list_dir"], "ok", "general")
    assert rec is not None
    assert rec["self_test_status"] == "PASSED"
    assert bool(rec["approved"]) is True

    # Zero-token local interception
    hit = forge.try_intercept("Digest repository /tmp/c", workspace="general", workspace_dir=str(tmp_path), tool_sequence=["list_dir"])
    assert hit is not None
    assert '"status": "OK"' in hit["output"]

    # Disable script via checkbox/toggle -> no longer intercepts
    store.update_auto_script_flags(rec["id"], approved=False)
    assert forge.try_intercept("Digest repository /tmp/c", workspace="general", workspace_dir=str(tmp_path), tool_sequence=["list_dir"]) is None

    # LRU cleanup evicts cached doc and unpinned script when forced/over cap while preserving pinned script
    pinned_path = tmp_path / "auto_scripts" / "pinned.py"
    pinned_path.write_text("# pinned script\n" * 20)
    p_rec = store.register_auto_script("sig_pin", "pinned.py", str(pinned_path), "pinned", byte_size=pinned_path.stat().st_size)
    store.update_auto_script_flags(p_rec["id"], pinned=True)

    d_src = tmp_path / "big.txt"
    d_src.write_text("x" * 100)
    d_md = tmp_path / "doc_cache" / "big.md"
    d_md.write_text("M" * 4000)
    store.upsert_doc_cache(str(d_src), "abc", str(d_md), 4000, "general")

    cleanup = store.run_lru_cleanup(target_pct=1.0, force=True)
    assert cleanup["cleaned"] is True
    assert cleanup["freed_bytes"] > 0
    assert pinned_path.exists()


@pytest.mark.asyncio
async def test_scheduler_radar_and_4h_summarizer(tmp_path: Path, monkeypatch):
    store = MemoryStore(
        db_path=tmp_path / "sched.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    store.store_query_summary("Long query", "Old summary", workspace="general", full_response="Line A\nLine B\nLine C\nLine D")
    import app.services.scheduler as sched_mod
    monkeypatch.setattr(sched_mod, "get_memory_store", lambda: store)

    class _FakeModel:
        def __init__(self, provider, model_id):
            self.provider = provider
            self.model_id = model_id
            self.name = model_id
            self.context_length = 128000
            self.is_validated = True

    class _FakeDisc:
        async def run_discovery(self):
            return {"new": 1}
        def get_best_free_models(self, count=50):
            return [_FakeModel("openrouter", "new/free-coder:free")]

    monkeypatch.setattr(sched_mod, "get_discovery", lambda: _FakeDisc())

    sched = StudioScheduler()
    radar = await sched.run_new_model_radar()
    assert radar["total_free_models"] == 1
    notifs = store.list_notifications()
    assert notifs["unread_count"] >= 1
    assert notifs["items"][0]["category"] == "new_model"

    # Test 4h summarizer fallback when Ollama request errors cleanly
    async def _fail_post(*a, **kw):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "post", _fail_post)
    summ = await sched.summarize_unsummarized()
    assert summ["summarized"] == 1


def test_agent_auto_converts_non_md_and_query_hits_memory(tmp_path: Path, monkeypatch):
    ws = tmp_path / "proj"
    ws.mkdir()
    html_doc = ws / "spec.html"
    html_doc.write_text("<h1>Design Spec</h1><p>Use 64-byte flits.</p>")

    store = MemoryStore(
        db_path=tmp_path / "api_mem.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )
    store.store_query_summary(
        raw_query="What is the UALink lane speed?",
        summary_3_bullets="- 115.2 Tbps aggregate",
        workspace="general",
        full_response="UALink supports 115.2 Tbps aggregate.",
        model_used="groq/gpt-oss-120b",
    )

    import app.services.memory_store as ms_mod
    import app.api.query as q_mod
    import app.api.studio as st_mod
    import scripts.doc_to_md as d2m_mod
    import app.services.workspace_agent as wa_mod
    monkeypatch.setattr(ms_mod, "_store_instance", store)
    monkeypatch.setattr(q_mod, "get_memory_store", lambda: store)
    monkeypatch.setattr(st_mod, "get_memory_store", lambda: store)
    monkeypatch.setattr(d2m_mod, "get_memory_store", lambda: store)

    client = TestClient(app)

    # /api/query memory-first exact hit -> 0 tokens
    r = client.post("/api/query", json={"query": "What is the UALink lane speed?", "workspace": "general"})
    assert r.status_code == 200
    body = r.json()
    assert body["cached_memory"] is True
    assert body["tokens_used"] == 0
    assert "115.2 Tbps" in body["response"]

    # /api/agent/run auto-converts non-.md spec.html via doc_to_md.py inside read_file
    class _FakeProv:
        model = "mock"
        def __init__(self):
            self.n = 0
        def is_configured(self):
            return True
        def estimate_cost(self, t):
            return 0.0
        async def execute_chat(self, messages, **kw):
            self.n += 1
            if self.n == 1:
                return ProviderResponse(
                    "", self.model, 10, 0.0, provider="nvidia_nim",
                    tool_calls=[{"id": "1", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"spec.html"}'}}],
                    finish_reason="tool_calls",
                )
            return ProviderResponse("Flit size is 64 bytes.", self.model, 12, 0.0, provider="nvidia_nim")

    p = _FakeProv()
    monkeypatch.setattr(wa_mod, "ALLOWED_WORKSPACE_ROOTS", (str(tmp_path.resolve()),))
    monkeypatch.setattr(wa_mod, "get_provider", lambda name: p)
    monkeypatch.setattr(FallbackStrategy, "build_candidate_list", lambda self, primary_or_preferred=None, **kw: ["nvidia_nim"])
    r2 = client.post("/api/agent/run", json={"prompt": "Read spec.html", "workspace_dir": str(ws)})
    assert r2.status_code == 200
    d2 = r2.json()
    assert "64-byte flits" in d2["steps"][0]["output_preview"]
    assert len(store.list_doc_cache()) == 1


def test_quota_header_parsing_daily_decrement_and_api_summary(tmp_path: Path):
    store = MemoryStore(
        db_path=tmp_path / "quota.db",
        doc_cache_dir=tmp_path / "doc_cache",
        auto_scripts_dir=tmp_path / "auto_scripts",
    )

    # 1. Capture live headers + token usage for Groq
    row = store.record_provider_usage(
        provider="groq",
        tokens_used=120,
        requests_delta=1,
        headers={
            "x-ratelimit-remaining-tokens": "7880",
            "x-ratelimit-limit-tokens": "8000",
            "x-ratelimit-remaining-requests": "999",
            "x-ratelimit-limit-requests": "1000",
            "x-ratelimit-reset-requests": "1m20s",
        },
    )
    assert row["tokens_used_today"] == 120
    assert row["requests_used_today"] == 1
    assert row["header_remaining_tokens"] == 7880
    q_groq = build_quota_summary("groq", KeyStatus.ACTIVE_FREE, row)
    assert q_groq["source"] == "live_header"
    assert q_groq["tokens_left"] == 7880
    assert q_groq["tokens_limit"] == 8000
    assert q_groq["requests_left"] == 999
    assert q_groq["percent_left"] == 98.5

    # 2. Estimated daily decrement when provider has no rate-limit headers
    store.record_provider_usage("google_ai_studio", tokens_used=2000, requests_delta=4, headers={})
    g_row = store.get_provider_quota_usage("google_ai_studio")
    q_google = build_quota_summary("google_ai_studio", KeyStatus.ACTIVE_FREE, g_row)
    assert q_google["source"] == "estimated_daily"
    assert q_google["requests_left"] == 1496
    assert q_google["tokens_left"] == 998000

    # 3. Ollama unlimited & quarantined $0 Locked
    assert "Unlimited" in build_quota_summary("ollama", KeyStatus.ACTIVE_FREE)["display_text"]
    q_locked = build_quota_summary("mistral", KeyStatus.EXPIRED_OR_PAID_ONLY)
    assert q_locked["source"] == "quarantined"
    assert q_locked["percent_left"] == 0.0
    assert "$0 Locked" in q_locked["display_text"]

    # 4. /api/keys/status includes quota_summary on every provider
    from app.services.providers import PROVIDER_REGISTRY
    client = TestClient(app)
    resp = client.get("/api/keys/status")
    assert resp.status_code == 200
    providers = resp.json()["providers"]
    assert len(providers) == len(PROVIDER_REGISTRY)
    assert any(p["provider"] == "google_ai_pro" for p in providers)
    assert all("quota_summary" in p and "percent_left" in p["quota_summary"] for p in providers)


@pytest.mark.asyncio
async def test_google_ai_pro_falls_back_to_flash_lite_on_429_403(monkeypatch):
    from app.services.providers import GoogleAIProProvider, resolve_provider_name

    assert resolve_provider_name("gemini_pro") == "google_ai_pro"
    assert resolve_provider_name("google_ai") == "google_ai_studio"

    called_models = []

    class _FakeAsyncClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, **kwargs):
            req = httpx.Request("POST", url)
            if "gemini-2.5-pro" in url:
                called_models.append("gemini-2.5-pro")
                return httpx.Response(429, request=req, json={"error": {"code": 429}})
            called_models.append("gemini-3.1-flash-lite")
            return httpx.Response(
                200,
                request=req,
                json={
                    "candidates": [{"content": {"parts": [{"text": "Fallback OK"}]}}],
                    "usageMetadata": {"totalTokens": 12, "promptTokenCount": 5, "candidatesTokenCount": 7},
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **kw: _FakeAsyncClient())
    prov = GoogleAIProProvider(api_key="AIzaFakeKey123")
    res = await prov.execute("Explain architecture")
    assert called_models == ["gemini-2.5-pro", "gemini-3.1-flash-lite"]
    assert res.model == "gemini-3.1-flash-lite"
    assert res.provider == "google_ai_pro"
    assert res.content == "Fallback OK"


@pytest.mark.asyncio
async def test_google_vertex_adc_detection_and_fallback(tmp_path: Path, monkeypatch):
    from types import SimpleNamespace
    from app.services.providers import GoogleVertexADCProvider, resolve_provider_name
    from app.services.key_watchdog import KeyWatchdog

    assert resolve_provider_name("vertex") == "google_vertex_adc"

    fake_creds = tmp_path / "adc.json"
    fake_creds.write_text("{}")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(fake_creds))

    prov = GoogleVertexADCProvider()
    assert prov.is_configured() is True

    called = []

    class _FakeModels:
        def generate_content(self, model, contents, config):
            called.append(model)
            if model == "gemini-2.5-pro":
                err = RuntimeError("404 NOT_FOUND")
                err.code = 404
                raise err
            return SimpleNamespace(
                text="Vertex fallback OK",
                function_calls=[],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=4, candidates_token_count=3, total_token_count=7
                ),
            )

    monkeypatch.setattr(prov, "_build_client", lambda loc: SimpleNamespace(models=_FakeModels()))
    resp = await prov.execute("Design a chip architecture")
    assert called == ["gemini-2.5-pro", "gemini-3.8-flash"]
    assert resp.model == "gemini-3.8-flash"
    assert resp.provider == "google_vertex_adc"
    assert resp.content == "Vertex fallback OK"

    wd = KeyWatchdog(env_path=tmp_path / ".env")
    rep = wd._build_initial_report("google_vertex_adc")
    assert rep.masked_key == "<ADC>"
    assert rep.auth_type == "adc"
