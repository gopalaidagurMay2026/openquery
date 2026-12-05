"""Bounded Workspace Code & Shell Agent using OpenAI-compatible tool calling."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

from app.services.fallback import AllProvidersFailedError, get_fallback_strategy
from app.services.job_monitor import get_job_monitor
from app.services.provider_selector import ProviderSelector
from app.services.providers import ProviderResponse, get_provider
from app.services.query_classifier import QueryClassifier

DEFAULT_WORKSPACE_DIR = "."
ALLOWED_WORKSPACE_ROOTS = (
    str(Path.home()),
    ".",
)
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "dist", "build"}
NON_MD_DOC_EXTS = {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".csv",
    ".html", ".htm", ".png", ".jpg", ".jpeg", ".webp",
}
BLOCKED_SHELL_PATTERNS = (
    "rm -rf /",
    "rm -rf /*",
    "rm -rf ~",
    "mkfs",
    "dd if=",
    ":(){",
    "shutdown",
    "reboot",
    "poweroff",
    "halt",
    "chmod -r 777 /",
    "> /dev/sd",
    "> /dev/nvme",
)
_SUDO_RE = re.compile(r"(^|[;&|\s])sudo(\s|$)")

WORKSPACE_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and directories inside a directory within the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative directory path (default '.')"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a bounded line range of a file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path inside workspace"},
                    "start_line": {"type": "integer", "description": "1-based start line (default 1)"},
                    "end_line": {"type": "integer", "description": "1-based end line (default 200)"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write complete content to a new file or replace an entire small file inside the workspace (creates parent directories). Prefer edit_file when modifying existing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Target file path inside workspace"},
                    "content": {"type": "string", "description": "Complete text content to write"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace an exact substring inside an existing file in the workspace. Prefer edit_file over write_file when modifying existing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Existing file path inside workspace"},
                    "old_text": {"type": "string", "description": "Exact existing substring to replace"},
                    "new_text": {"type": "string", "description": "Replacement text"},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a text substring or pattern across non-binary workspace files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Substring to search for (case-insensitive)"},
                    "path": {"type": "string", "description": "Subdirectory to search (default '.')"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a bounded shell command inside workspace_dir (20s timeout).",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to execute"}
                },
                "required": ["command"],
            },
        },
    },
]


@dataclass
class AgentStep:
    step_num: int
    thought: str
    tool_name: str
    arguments: Dict[str, Any]
    output_preview: str
    success: bool
    duration_ms: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResult:
    answer: str
    steps: List[Dict[str, Any]]
    files_modified: List[str]
    provider: str
    model: str
    complexity_tier: str
    failover_used: bool
    latency_ms: float
    cost: float = 0.0
    tokens_used: int = 0
    file_snapshots: Dict[str, Optional[str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.file_snapshots is None:
            self.file_snapshots = {}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_workspace_dir(workspace_dir: str) -> Path:
    """Resolve workspace_dir and enforce containment within ALLOWED_WORKSPACE_ROOTS."""
    raw = (workspace_dir or "").strip()
    if not raw:
        raise ValueError("Workspace directory must not be empty")
    ws_path = Path(raw).resolve()
    allowed_roots = [Path(r).resolve() for r in ALLOWED_WORKSPACE_ROOTS]
    if not any(ws_path == root or root in ws_path.parents for root in allowed_roots):
        raise ValueError(
            f"Workspace '{ws_path}' is outside allowed roots: {', '.join(str(r) for r in allowed_roots)}"
        )
    if not ws_path.exists() or not ws_path.is_dir():
        raise ValueError(f"Workspace directory does not exist: {workspace_dir}")
    return ws_path


def resolve_safe_path(workspace_dir: str, rel_or_abs_path: str = ".") -> Path:
    """Resolve target path and strictly enforce containment within workspace_dir."""
    root = Path(workspace_dir).resolve()
    raw = (rel_or_abs_path or ".").strip()
    candidate = Path(raw)
    target = (candidate if candidate.is_absolute() else (root / candidate)).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Path '{rel_or_abs_path}' escapes workspace '{root}'")
    return target


def _tool_list_dir(workspace_dir: str, path: str = ".") -> str:
    target = resolve_safe_path(workspace_dir, path)
    if not target.exists() or not target.is_dir():
        raise ValueError(f"Directory not found: {path}")
    entries: List[str] = []
    for entry in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if entry.name in SKIP_DIRS:
            continue
        suffix = "/" if entry.is_dir() else f" ({entry.stat().st_size} B)"
        entries.append(f"{entry.name}{suffix}")
        if len(entries) >= 200:
            entries.append("... (truncated at 200 entries)")
            break
    return "\n".join(entries) if entries else "(empty directory)"


def _tool_read_file(workspace_dir: str, path: str, start_line: int = 1, end_line: int = 200) -> str:
    target = resolve_safe_path(workspace_dir, path)
    if not target.is_file():
        raise ValueError(f"File not found: {path}")
    # Auto-convert non-.md docs/images using doc_to_md.py with SHA-256 caching
    if target.suffix.lower() in NON_MD_DOC_EXTS:
        from scripts.doc_to_md import convert_to_markdown
        conv = convert_to_markdown(str(target), workspace=Path(workspace_dir).name)
        target = Path(conv["md_path"])
    start = max(1, int(start_line or 1))
    end = min(start + 249, max(start, int(end_line or 200)))
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    selected = lines[start - 1 : end]
    out = "\n".join(f"{idx}: {line}" for idx, line in enumerate(selected, start=start))
    if len(out) > 16_000:
        out = out[:16_000] + "\n... (truncated at 16KB)"
    return out or "(empty file)"


def _snapshot_before_edit(target: Path, snapshots: Optional[Dict[str, Optional[str]]]) -> None:
    if snapshots is None:
        return
    key = str(target.resolve())
    if key in snapshots:
        return
    if target.exists() and target.is_file():
        try:
            snapshots[key] = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            snapshots[key] = None
    else:
        snapshots[key] = None


def _tool_write_file(
    workspace_dir: str,
    path: str,
    content: str,
    auto_approve_safe: bool,
    files_modified: set[str],
    snapshots: Optional[Dict[str, Optional[str]]] = None,
) -> str:
    if not auto_approve_safe:
        raise PermissionError("write_file blocked when auto_approve_safe is False")
    if not content or not content.strip():
        return (
            "ERROR: 'content' argument was missing or empty. "
            "Pass non-empty file content, or write a compact <=80-line skeleton first and expand it via edit_file."
        )
    target = resolve_safe_path(workspace_dir, path)
    _snapshot_before_edit(target, snapshots)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    rel = str(target.relative_to(Path(workspace_dir).resolve()))
    files_modified.add(rel)
    return f"Wrote {len(content)} bytes to {rel}"


def _tool_edit_file(
    workspace_dir: str,
    path: str,
    old_text: str,
    new_text: str,
    auto_approve_safe: bool,
    files_modified: set[str],
    snapshots: Optional[Dict[str, Optional[str]]] = None,
) -> str:
    if not auto_approve_safe:
        raise PermissionError("edit_file blocked when auto_approve_safe is False")
    target = resolve_safe_path(workspace_dir, path)
    if not target.is_file():
        raise ValueError(f"File not found: {path}")
    if not old_text or not old_text.strip():
        return "ERROR: 'old_text' argument was missing or empty. Pass exact non-empty text to replace."
    if new_text is None:
        return "ERROR: 'new_text' argument was missing."
    existing = target.read_text(encoding="utf-8")
    if old_text not in existing:
        rel = str(target.relative_to(Path(workspace_dir).resolve()))
        raise ValueError(f"old_text not found in {rel}")
    _snapshot_before_edit(target, snapshots)
    updated = existing.replace(old_text, new_text, 1)
    target.write_text(updated, encoding="utf-8")
    rel = str(target.relative_to(Path(workspace_dir).resolve()))
    files_modified.add(rel)
    return f"Edited {rel} ({len(old_text)} -> {len(new_text)} chars)"


def _tool_search_files(workspace_dir: str, pattern: str, path: str = ".") -> str:
    if not pattern:
        raise ValueError("pattern must be non-empty")
    root = Path(workspace_dir).resolve()
    target = resolve_safe_path(workspace_dir, path)
    needle = pattern.lower()
    matches: List[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.stat().st_size > 512_000:
                continue
            try:
                text = fpath.read_text(encoding="utf-8")
            except Exception:
                continue
            for idx, line in enumerate(text.splitlines(), start=1):
                if needle in line.lower():
                    rel = fpath.relative_to(root)
                    matches.append(f"{rel}:{idx}: {line.strip()[:160]}")
                    if len(matches) >= 60:
                        matches.append("... (truncated at 60 matches)")
                        return "\n".join(matches)
    return "\n".join(matches) if matches else f"No matches for '{pattern}'"


def _build_tool_env() -> Dict[str, str]:
    """Return environment with local EDA & Python verification tools on PATH."""
    env = os.environ.copy()
    extra_bins = [
        "",
        "",
        os.path.expanduser("~/.local/bin"),
    ]
    existing = [p for p in extra_bins if Path(p).is_dir()]
    if existing:
        env["PATH"] = ":".join(existing) + ":" + env.get("PATH", "")
    yosys_data = Path("")
    if yosys_data.is_dir():
        env.setdefault("YOSYS_DATADIR", str(yosys_data))
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return env


def _tool_run_command(workspace_dir: str, command: str, auto_approve_safe: bool) -> str:
    if not auto_approve_safe:
        raise PermissionError("run_command blocked when auto_approve_safe is False")
    cmd = (command or "").strip()
    if not cmd:
        raise ValueError("command must be non-empty")
    lowered = cmd.lower()
    if _SUDO_RE.search(lowered):
        raise ValueError("Blocked privileged shell command: sudo")
    if "curl" in lowered and ("localhost:8000" in lowered or "127.0.0.1:8000" in lowered or "0.0.0.0:8000" in lowered):
        return (
            "ERROR: Self-deadlock prevention — do NOT run curl against localhost:8000 from inside run_command. "
            "Inspect backend/app/api/*.py directly using read_file or search_files instead."
        )
    for bad in BLOCKED_SHELL_PATTERNS:
        if bad in lowered:
            raise ValueError(f"Blocked destructive shell pattern: {bad}")
    proc = subprocess.run(
        cmd,
        shell=True,
        cwd=str(Path(workspace_dir).resolve()),
        env=_build_tool_env(),
        capture_output=True,
        text=True,
        timeout=45,
    )
    combined = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
    combined = combined.strip() or f"(exit code {proc.returncode}, no output)"
    if len(combined) > 4000:
        combined = combined[:4000] + "\n... (truncated at 4000 chars)"
    return f"[exit={proc.returncode}]\n{combined}"


def _execute_tool(
    workspace_dir: str,
    name: str,
    arguments: Dict[str, Any],
    auto_approve_safe: bool,
    files_modified: set[str],
    snapshots: Optional[Dict[str, Optional[str]]] = None,
) -> str:
    if name == "list_dir":
        return _tool_list_dir(workspace_dir, arguments.get("path", "."))
    if name == "read_file":
        return _tool_read_file(
            workspace_dir,
            arguments["path"],
            arguments.get("start_line", 1),
            arguments.get("end_line", 200),
        )
    if name == "write_file":
        if not arguments.get("path"):
            return (
                "ERROR: 'path' argument was missing. Pass both 'path' and non-empty 'content', "
                "or create a small skeleton first and use edit_file in chunks."
            )
        return _tool_write_file(
            workspace_dir,
            arguments["path"],
            arguments.get("content", ""),
            auto_approve_safe,
            files_modified,
            snapshots=snapshots,
        )
    if name == "edit_file":
        if not arguments.get("path"):
            return "ERROR: 'path' argument was missing for edit_file."
        return _tool_edit_file(
            workspace_dir,
            arguments["path"],
            arguments.get("old_text", ""),
            arguments.get("new_text"),
            auto_approve_safe,
            files_modified,
            snapshots=snapshots,
        )
    if name == "search_files":
        return _tool_search_files(workspace_dir, arguments["pattern"], arguments.get("path", "."))
    if name == "run_command":
        return _tool_run_command(workspace_dir, arguments["command"], auto_approve_safe)
    raise ValueError(f"Unknown tool: {name}")


def _build_final_summary(
    steps: List[Dict[str, Any]],
    files_modified: set[str],
    commands_run: List[str],
    reached_max_steps: bool = False,
    loop_broken: bool = False,
    base_answer: str = "",
) -> str:
    """Build a concise structured Final Summary even when max_steps or loop breaker hits."""
    files_str = ", ".join(sorted(files_modified)) if files_modified else "none"
    cmds_str = "; ".join(commands_run) if commands_run else "none"
    failed_steps = [s for s in steps if not s.get("success", True)]
    if reached_max_steps:
        next_step = "Stopped at max_steps; inspect the latest tool step trace and continue or re-run focused verification."
    elif loop_broken:
        next_step = "Loop breaker stopped repeated identical tool calls; narrow the target task or edit specific files in smaller chunks."
    elif failed_steps:
        next_step = f"Review failing tool step #{failed_steps[-1]['step_num']} ({failed_steps[-1]['tool_name']}) before merging."
    else:
        next_step = "All executed steps completed cleanly."

    summary_block = (
        "Final Summary:\n"
        f"- Files created/edited: {files_str}\n"
        f"- Commands run: {cmds_str}\n"
        f"- Next steps: {next_step}"
    )
    clean_base = (base_answer or "").strip()
    if clean_base:
        return f"{clean_base}\n\n{summary_block}"
    return summary_block


async def _emit_event(
    callback: Optional[Callable[[str, Dict[str, Any]], Any]],
    event_name: str,
    payload: Dict[str, Any],
) -> None:
    if callback is None:
        return
    try:
        res = callback(event_name, payload)
        if inspect.isawaitable(res):
            await res
    except Exception:
        pass


async def run_workspace_agent(
    prompt: str,
    workspace_dir: str = DEFAULT_WORKSPACE_DIR,
    auto_approve_safe: bool = True,
    max_steps: int = 120,
    preferred_model: str = "coding",
    session_id: Optional[str] = None,
    event_callback: Optional[Callable[[str, Dict[str, Any]], Any]] = None,
) -> AgentResult:
    """Run an agentic OpenAI tool-calling loop inside a bounded workspace directory."""
    ws_path = validate_workspace_dir(workspace_dir)

    t0 = time.time()
    classifier = QueryClassifier()
    classification = classifier.classify(prompt)
    selector = ProviderSelector()
    plan = selector.get_routing_plan(prompt, classification)
    strategy = get_fallback_strategy()

    preferred = plan["providers"]
    if preferred_model and preferred_model not in ("auto", "coding", "fast", "reasoning"):
        preferred = [preferred_model] + [p for p in preferred if p != preferred_model]
    elif preferred_model and preferred_model.lower() == "simple":
        preferred = ["groq", "google_ai_studio", "openrouter_free", "nvidia_nim", "ollama"]
    candidates = strategy.build_candidate_list(preferred)
    model_hints = plan["model_hints"]

    bounded_steps = max(1, min(int(max_steps or 120), 120))
    active_tools = (
        WORKSPACE_TOOLS
        if auto_approve_safe
        else [t for t in WORKSPACE_TOOLS if t["function"]["name"] not in ("write_file", "edit_file", "run_command")]
    )
    if auto_approve_safe:
        system_prompt = (
            f"You are OpenQuery Code Agent running locally on the user's Ubuntu WSL machine inside '{ws_path}'. "
            "You HAVE direct local tool access via `list_dir`, `read_file`, `edit_file`, `write_file`, `search_files`, and `run_command` "
            "to read, create, and edit files and execute verification commands (`verilator`, `yosys`, `pytest`, `git`, `python3`) "
            f"inside '{ws_path}'. NEVER claim to be sandboxed, read-only, or unable to access or write local files. "
            "Act decisively: use `search_files` and targeted `edit_file` instead of wasting steps reading files in small slices. "
            "Prefer `edit_file` over `write_file` when modifying existing files so you never waste steps or output tokens rewriting large files from scratch; "
            "reserve `write_file` for brand-new files or tiny scripts. "
            "NEVER run `curl localhost:8000` (or `127.0.0.1:8000`) via `run_command`, as that self-deadlocks single-worker uvicorn; use `read_file` on `backend/app/api/*.py` instead. "
            f"Use up to {bounded_steps} iterative steps: inspect files, make targeted edits, run verification commands with "
            "`run_command`, inspect any non-zero exit output, fix errors automatically, re-run verification until passing, "
            "and report only directly observed file paths and command results."
        )
    else:
        system_prompt = (
            f"You are OpenQuery Code Agent running locally on the user's Ubuntu WSL machine in READ-ONLY inspection mode inside '{ws_path}'. "
            "Use `list_dir`, `read_file`, and `search_files` directly to inspect files; local file writes and shell commands are currently disabled by the user toggle."
        )

    hier_block = ""
    try:
        from app.services.memory_store import get_memory_store

        hier_ctx = get_memory_store().build_hierarchical_context(
            session_id=session_id,
            current_prompt=prompt,
            workspace=ws_path.name or "general",
            hot_window=3,
        )
        hier_block = hier_ctx.get("prompt_block", "")
    except Exception:
        hier_block = ""

    agents_md_block = ""
    allowed_roots = [Path(r).resolve() for r in ALLOWED_WORKSPACE_ROOTS]
    for candidate_md in (ws_path / "AGENTS.md", ws_path.parent / "AGENTS.md"):
        if candidate_md.is_file() and any(candidate_md.resolve() == r or r in candidate_md.resolve().parents for r in allowed_roots):
            try:
                agents_md_block = candidate_md.read_text(encoding="utf-8", errors="replace")[:3000].strip()
                if agents_md_block:
                    break
            except OSError:
                pass

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    if agents_md_block:
        messages.append(
            {
                "role": "system",
                "content": f"Project instructions from AGENTS.md:\n{agents_md_block}",
            }
        )
    if hier_block:
        messages.append(
            {
                "role": "system",
                "content": f"Session context across modes & tools (checkpoint + last 3 turns + FTS5 recall):\n{hier_block}",
            }
        )
    messages.append({"role": "user", "content": prompt})

    steps: List[Dict[str, Any]] = []
    files_modified: set[str] = set()
    file_snapshots: Dict[str, Optional[str]] = {}
    commands_run: List[str] = []
    total_tokens = 0
    failover_used = False
    last_provider = candidates[0] if candidates else "groq"
    try:
        last_model = model_hints.get(last_provider) or getattr(get_provider(last_provider), "model", "")
    except Exception:
        last_model = model_hints.get(last_provider, "")
    final_answer = ""
    last_call_sig: Optional[tuple[str, str]] = None
    consecutive_dup_calls = 0
    empty_write_failures = 0
    loop_broken = False
    reached_max_steps = False
    step_durations: List[float] = []

    loop_hint = (
        "LOOP BREAKER HINT: Avoid repeating identical tool calls or failing write_file with empty content. "
        "Write smaller chunks (<= 80 lines per write_file + edit_file to append) or switch to run_command with a Python file-writer script."
    )

    monitor = get_job_monitor()
    job_id = monitor.register_job(
        name=f"WorkspaceAgent ({ws_path.name})",
        kind="agent",
        stall_threshold_seconds=180.0,
        note=f"Prompt: {prompt[:80]}",
    )

    try:
        for step_idx in range(1, bounded_steps + 1):
            step_t0 = time.time()
            elapsed_s = round(step_t0 - t0, 2)
            avg_step_s = (sum(step_durations) / len(step_durations)) if step_durations else 3.0
            remaining_est = max(1, min(bounded_steps - step_idx + 1, 6))
            eta_s = round(avg_step_s * remaining_est, 1)
            pred_prov = last_provider
            pred_model = last_model or model_hints.get(pred_prov, "")
            await _emit_event(
                event_callback,
                "step_start",
                {
                    "step": step_idx,
                    "max_steps": bounded_steps,
                    "provider": pred_prov,
                    "model": pred_model,
                    "elapsed_s": elapsed_s,
                    "eta_s": eta_s,
                },
            )
            monitor.heartbeat(job_id, f"Step {step_idx}/{bounded_steps}: querying LLM", increment=1)

            async def _runner(provider_name: str) -> ProviderResponse:
                provider = get_provider(provider_name)
                return await provider.execute_chat(
                    messages,
                    tools=active_tools,
                    tool_choice="auto",
                    temperature=0.2,
                    max_tokens=4096,
                    model=model_hints.get(provider_name),
                )

            try:
                resp, used_provider, errs = await strategy.execute_with_fallback(candidates, _runner)
            except AllProvidersFailedError as exc:
                raise RuntimeError(f"Workspace agent failed across all providers: {'; '.join(exc.errors[:5])}")

            if errs:
                failover_used = True
            last_provider = used_provider
            last_model = resp.model
            total_tokens += resp.tokens_used or 0

            if not resp.tool_calls:
                final_answer = resp.content or ""
                step_durations.append(max(0.1, time.time() - step_t0))
                break

            thought_summary = " ".join((resp.content or "").strip().splitlines())[:180]
            await _emit_event(
                event_callback,
                "thought",
                {
                    "step": step_idx,
                    "summary": thought_summary,
                    "thought_s": round(time.time() - step_t0, 1),
                    "provider": last_provider,
                    "model": last_model,
                    "elapsed_s": round(time.time() - t0, 2),
                },
            )

            messages.append(
                {
                    "role": "assistant",
                    "content": resp.content or "",
                    "tool_calls": resp.tool_calls,
                }
            )

            inject_loop_hint = False
            abort_after_batch = False
            for tc in resp.tool_calls:
                fn = tc.get("function", {})
                tool_name = fn.get("name", "")
                raw_args = fn.get("arguments", "{}")
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                except Exception:
                    parsed_args = {}

                call_sig = (tool_name, json.dumps(parsed_args, sort_keys=True))
                is_duplicate = call_sig == last_call_sig
                if is_duplicate:
                    consecutive_dup_calls += 1
                    inject_loop_hint = True
                else:
                    consecutive_dup_calls = 0
                last_call_sig = call_sig

                next_step_num = len(steps) + 1
                await _emit_event(
                    event_callback,
                    "tool_call",
                    {
                        "step": next_step_num,
                        "iter_step": step_idx,
                        "tool": tool_name,
                        "args": parsed_args,
                        "provider": last_provider,
                        "model": last_model,
                        "elapsed_s": round(time.time() - t0, 2),
                    },
                )

                monitor.heartbeat(job_id, f"Executing tool {tool_name}", increment=1)
                tool_start = time.time()
                success = True
                if is_duplicate:
                    success = False
                    tool_output = (
                        f"ERROR: Duplicate tool call ({tool_name}) blocked by loop breaker. "
                        "Write smaller chunks (<= 80 lines per write_file + edit_file to append) or switch to run_command with a Python file-writer script."
                    )
                    if consecutive_dup_calls >= 2:
                        loop_broken = True
                        abort_after_batch = True
                else:
                    try:
                        tool_output = _execute_tool(
                            str(ws_path), tool_name, parsed_args, auto_approve_safe, files_modified, snapshots=file_snapshots
                        )
                        if isinstance(tool_output, str) and tool_output.startswith("ERROR:"):
                            success = False
                    except Exception as exc:
                        success = False
                        tool_output = f"ERROR: {exc}"

                if tool_name == "write_file" and not success and "missing or empty" in tool_output.lower():
                    empty_write_failures += 1
                    if empty_write_failures >= 2:
                        inject_loop_hint = True

                if tool_name == "run_command":
                    cmd_str = str(parsed_args.get("command", "")).strip()
                    exit_tag = tool_output.splitlines()[0] if tool_output else ""
                    commands_run.append(f"`{cmd_str[:80]}` ({exit_tag})")

                duration_ms = round((time.time() - tool_start) * 1000, 1)

                steps.append(
                    AgentStep(
                        step_num=next_step_num,
                        thought=(resp.content or "")[:240],
                        tool_name=tool_name,
                        arguments=parsed_args,
                        output_preview=tool_output[:400],
                        success=success,
                        duration_ms=duration_ms,
                    ).to_dict()
                )
                await _emit_event(
                    event_callback,
                    "tool_result",
                    {
                        "step": next_step_num,
                        "tool": tool_name,
                        "success": success,
                        "duration_ms": duration_ms,
                        "preview": tool_output[:300],
                        "provider": last_provider,
                        "model": last_model,
                        "elapsed_s": round(time.time() - t0, 2),
                    },
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", f"call_{len(steps)}"),
                        "name": tool_name,
                        "content": tool_output,
                    }
                )

            step_durations.append(max(0.1, time.time() - step_t0))
            if inject_loop_hint:
                messages.append({"role": "system", "content": loop_hint})
            if abort_after_batch:
                break
        else:
            reached_max_steps = True

        final_answer = _build_final_summary(
            steps=steps,
            files_modified=files_modified,
            commands_run=commands_run,
            reached_max_steps=reached_max_steps,
            loop_broken=loop_broken,
            base_answer=final_answer,
        )

        monitor.complete_job(job_id, f"Done ({len(steps)} tool steps, {last_provider}/{last_model})")
        try:
            from app.services.memory_store import get_memory_store
            from app.services.skill_forge import get_skill_forge
            ws_name = ws_path.name or "general"
            tool_seq = [s["tool_name"] for s in steps]
            summary_txt = f"- Agent task on {ws_name}: {prompt[:80]}\n- Tools: {', '.join(tool_seq) or 'none'}\n- Answer: {final_answer[:120]}"
            store = get_memory_store()
            store.store_query_summary(
                raw_query=prompt,
                summary_3_bullets=summary_txt,
                workspace=ws_name,
                full_response=final_answer,
                file_refs=sorted(files_modified),
                model_used=f"{last_provider}/{last_model}",
            )
            if session_id:
                store.record_session_turn(
                    session_id=session_id,
                    mode="agent",
                    provider=last_provider,
                    model=last_model,
                    user_prompt=prompt,
                    response_text=final_answer,
                    files_modified=sorted(files_modified),
                    commands_run=commands_run,
                    workspace=ws_name,
                    workspace_dir=str(ws_path),
                )
            if tool_seq:
                get_skill_forge().observe_and_maybe_forge(
                    prompt, tool_sequence=tool_seq, summary_text=summary_txt, workspace=ws_name
                )
        except Exception:
            pass
    except Exception as exc:
        monitor.fail_job(job_id, str(exc))
        raise

    agent_res = AgentResult(
        answer=final_answer,
        steps=steps,
        files_modified=sorted(files_modified),
        provider=last_provider,
        model=last_model,
        complexity_tier=plan["complexity_tier"],
        failover_used=failover_used,
        latency_ms=round((time.time() - t0) * 1000, 1),
        cost=0.0,
        tokens_used=total_tokens,
        file_snapshots=file_snapshots,
    )
    await _emit_event(
        event_callback,
        "final",
        {
            "result": agent_res.to_dict(),
            "provider": last_provider,
            "model": last_model,
            "elapsed_s": round(time.time() - t0, 2),
        },
    )
    return agent_res
