#!/usr/bin/env python3
"""OpenQuery (`oq`) Workstation CLI — cross-mode SQLite memory, live SSE progress, !shell, & slash commands."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import urllib.parse
import uuid

SDK_DIR = Path(__file__).resolve().parent
if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

from openquery import OpenQueryClient, OpenQueryError  # noqa: E402

try:
    from rich.console import Console
    from rich.live import Live
    from rich.markdown import Markdown
    from rich.panel import Panel
    from rich.spinner import Spinner
    from rich.table import Table
    from rich.text import Text

    HAS_RICH = True
except ImportError:  # pragma: no cover
    HAS_RICH = False
    Console = Any  # type: ignore

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.application import get_app, run_in_terminal
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.filters import Condition
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.keys import Keys

    HAS_PROMPT_TOOLKIT = True
except ImportError:  # pragma: no cover
    HAS_PROMPT_TOOLKIT = False
    Completer = object  # type: ignore
    get_app = None  # type: ignore
    run_in_terminal = None  # type: ignore
    Condition = None  # type: ignore
    Keys = None  # type: ignore


SLASH_COMMAND_SPECS: List[Tuple[str, Tuple[str, ...], str]] = [
    ("/sessions", (), "List recent persisted sessions (index, title, workspace, turns, updated)"),
    ("/resume", (), "Resume a previous session cleanly (`/resume <index_or_id>`)"),
    ("/undo", ("/rewind",), "Restore file checkpoints modified in the last [AGENT] turn"),
    ("/expand", (), "Expand full tool arguments and outputs from the last turn (Ctrl+O)"),
    ("/usage", ("/cost", "/quota", "/stats"), "Show session usage, $0.00 spend lock, and live provider quotas"),
    ("/models", ("/model",), "List/select routing tier or provider (/model auto|simple|complex|<provider>)"),
    ("/auto", (), "Switch to [AUTO] smart routing mode keeping session_id"),
    ("/agent", ("/code", "/build"), "Switch to [AGENT] workspace mode keeping session_id (or `/agent <prompt>`)"),
    ("/plan", (), "Switch to [PLAN] read-only planning mode keeping session_id (or `/plan <prompt>`)"),
    ("/chat", ("/ask",), "Switch to [CHAT] mode keeping session_id (or `/chat <prompt>`)"),
    ("/mode", (), "Cycle or set [AUTO] -> [AGENT] -> [PLAN] -> [CHAT] mode cleanly"),
    ("/workspace", ("/cd",), "Show or change workspace directory keeping session_id (/workspace <path>)"),
    ("/sh", ("/bash", "/run"), "Run direct shell command without LLM (`/sh <cmd>` or `!<cmd>`)"),
    ("/init", (), "Generate/refresh workspace repo digest summary"),
    ("/compact", (), "Compact older session turns into a structured SQLite checkpoint & report savings"),
    ("/checkpoint", ("/handoff",), "Write concise HANDOFF.md state snapshot for clean /clear reset"),
    ("/clear", ("/new", "/reset"), "Start a brand-new session_id and reset session counters"),
    ("/diff", ("/status",), "Show git status and diff summary in workspace directory"),
    ("/review", (), "Review uncommitted git diff using OpenQuery"),
    ("/doctor", ("/health", "/probe"), "Verify backend health, provider probes, and local EDA tools"),
    ("/memory", ("/search",), "List recent SQLite FTS5 memory or search (`/memory <query>`)"),
    ("/help", ("/?",), "Display slash commands, !shell, and keyboard shortcuts"),
    ("/exit", ("/quit", "/q"), "Exit interactive OpenQuery CLI"),
]

ALIAS_TO_COMMAND: Dict[str, str] = {}
for _cmd, _aliases, _desc in SLASH_COMMAND_SPECS:
    ALIAS_TO_COMMAND[_cmd] = _cmd
    for _al in _aliases:
        ALIAS_TO_COMMAND[_al] = _cmd

AT_FILE_RE = re.compile(r"(?:^|(?<=\s))@([A-Za-z0-9_./~-]+)")
MODE_CYCLE: Tuple[str, ...] = ("auto", "agent", "plan", "chat")
_SKIP_WALK_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "dist", "build"}
_EXPLORE_TOOLS = {"read_file", "search_files", "list_dir"}
_EDIT_TOOLS = {"edit_file", "write_file"}
_PLAN_PREFIX = (
    "[PLAN MODE — READ-ONLY ARCHITECTURE & EXECUTION PLAN] "
    "Analyze the repository using ONLY read-only tools (list_dir, read_file, search_files). "
    "Do NOT edit, write, or create any files and do NOT run mutating commands. "
    "Produce a concrete step-by-step plan listing target files and verification commands.\n\n"
)
_COMPACT_INSTRUCTION = (
    "\n\n[COMPACT OUTPUT CONSTRAINT] Return only: files modified, exact pass/fail exit status, "
    "and <=15 lines of relevant error/diff summary."
)
_AUTO_EXT_OR_PATH_RE = re.compile(
    r"(?:^|\s)[A-Za-z0-9_./~-]*(?:\.(?:py|sv|v|cpp|c|h|md|ya?ml|json)\b|/)"
)
_AUTO_ACTION_RE = re.compile(
    r"\b(?:edit|fix|create|write|update|refactor|implement|run|test|pytest|lint|verilator|compile|build|debug|inspect|search|git|apply)\b"
)


def resolve_execution_mode(prompt: str, mode: str) -> str:
    """Resolve current mode (`auto`|`agent`|`plan`|`chat`) into concrete execution mode."""
    m = (mode or "auto").strip().lower()
    if m in ("agent", "plan", "chat"):
        return m
    text = (prompt or "").strip()
    if AT_FILE_RE.search(text) or _AUTO_EXT_OR_PATH_RE.search(text) or _AUTO_ACTION_RE.search(text.lower()):
        return "agent"
    return "chat"


@dataclass
class SessionState:
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    session_title: str = "New Session"
    mode: str = "auto"  # auto | agent | plan | chat
    workspace: str = "automation"
    workspace_dir: str = field(default_factory=os.getcwd)
    model: str = "auto"
    complexity: Optional[str] = None
    auto_approve_safe: bool = True
    compact: bool = False
    conversation_id: Optional[str] = None
    total_tokens: int = 0
    total_turns: int = 0
    history_file: str = field(default_factory=lambda: str(Path("~/.openquery_history").expanduser()))
    last_turn_steps: List[Dict[str, Any]] = field(default_factory=list)
    undo_history: List[Dict[str, Optional[str]]] = field(default_factory=list)
    last_cmd_status: Optional[str] = None
    last_modified_files: List[str] = field(default_factory=list)


class CancelledError(RuntimeError):
    """Raised when user cancels an active query/agent/shell call via Ctrl+C."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oq",
        description="OpenQuery Studio Workstation CLI ($0.00 spend-locked, cross-mode SQLite memory).",
    )
    parser.add_argument("prompt", nargs="*", help="Prompt text (can be combined with piped stdin, @file, or --file)")
    parser.add_argument("-i", "--interactive", action="store_true", help="Launch persistent interactive TUI/REPL session")
    parser.add_argument("-b", "--batch", default=None, help="Run a single batch prompt and exit")
    parser.add_argument(
        "-p",
        "--print",
        dest="print_mode",
        nargs="?",
        const="__FLAG__",
        default=None,
        help="Print response cleanly and exit (Claude Code style `-p \"prompt\"` or piped stdin `-p`)",
    )
    parser.add_argument(
        "-c",
        "--continue",
        dest="continue_last",
        action="store_true",
        help="Resume the most recent persisted session",
    )
    parser.add_argument(
        "--resume",
        dest="resume_ref",
        default=None,
        help="Resume a specific session by index (from /sessions) or session_id",
    )
    parser.add_argument(
        "-m",
        "--model",
        default="auto",
        help="Model tier or provider override: auto, simple, complex, or provider name (e.g. google_ai_pro, groq)",
    )
    parser.add_argument(
        "--agent",
        action="store_true",
        help="Start in [AGENT] workspace mode rooted at cwd (or --workspace-dir)",
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Start in [PLAN] read-only architectural planning mode",
    )
    parser.add_argument(
        "--workspace-dir",
        default=None,
        help="Directory path for [AGENT] mode and @file resolution (default: current working directory)",
    )
    parser.add_argument("-f", "--file", dest="file_path", default=None, help="Attach file contents to the prompt")
    parser.add_argument(
        "--complexity",
        choices=["SIMPLE", "COMPLEX", "simple", "complex"],
        default=None,
        help="Override complexity routing tier (SIMPLE or COMPLEX)",
    )
    parser.add_argument("-w", "--workspace", default=None, help="SQLite memory workspace partition")
    parser.add_argument("--url", default=None, help="OpenQuery backend URL (default: $OPENQUERY_URL or http://localhost:8000)")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Print structured JSON metadata output")
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Append strict brevity prompt and cap stdout/stderr to <=15 summary lines for sub-agent callers",
    )
    parser.add_argument(
        "--recommend",
        action="store_true",
        help="Query /api/keys/status, evaluate task complexity, and output JSON with the best free provider & fallback order",
    )
    parser.add_argument(
        "--no-auto-approve",
        action="store_true",
        help="Disable automatic local file writes and commands in [AGENT] mode (read-only)",
    )
    return parser


def expand_at_files(prompt_text: str, base_dir: Optional[str] = None) -> Tuple[str, List[str]]:
    """Expand `@path/to/file` references found in prompt_text with bounded local file contents."""
    root = Path(base_dir or os.getcwd()).expanduser().resolve()
    attached: List[str] = []
    blocks: List[str] = []
    seen_paths: set[Path] = set()
    budget = 48_000

    for match in AT_FILE_RE.finditer(prompt_text):
        raw_tok = match.group(1).rstrip(".,:;)]}")
        if not raw_tok:
            continue
        candidate = Path(raw_tok).expanduser()
        target = (candidate if candidate.is_absolute() else (root / candidate)).resolve()
        if target in seen_paths or not target.exists() or not target.is_file():
            continue
        seen_paths.add(target)
        try:
            text = target.read_text(encoding="utf-8", errors="replace")[:24_000]
        except OSError:
            continue
        if len(text) > budget:
            text = text[:budget]
        budget -= len(text)
        try:
            display_name = str(target.relative_to(root))
        except ValueError:
            display_name = str(target)
        attached.append(display_name)
        blocks.append(f"[@file: {display_name}]\n{text}")
        if budget <= 0:
            break

    if not blocks:
        return prompt_text, attached
    return f"{prompt_text}\n\n" + "\n\n".join(blocks), attached


def assemble_prompt(
    prompt_parts: List[str],
    stdin_text: str = "",
    file_path: Optional[str] = None,
    base_dir: Optional[str] = None,
) -> str:
    sections: List[str] = []
    base = " ".join(prompt_parts).strip()
    if base:
        expanded, _ = expand_at_files(base, base_dir=base_dir)
        sections.append(expanded)
    if file_path:
        p = Path(file_path).expanduser().resolve()
        if not p.exists() or not p.is_file():
            raise FileNotFoundError(f"Input file not found: {file_path}")
        content = p.read_text(encoding="utf-8", errors="replace")[:24_000]
        sections.append(f"[File: {p.name}]\n{content}")
    if stdin_text.strip():
        sections.append(f"[Stdin]\n{stdin_text.strip()[:24_000]}")
    combined = "\n\n".join(sections).strip()
    if not combined:
        raise ValueError("Provide a prompt, --file, @file, or piped stdin text.")
    return combined


def _resolve_model_routing(model_arg: Optional[str], complexity_arg: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Map `-m` & `--complexity` into `(complexity, provider_preference)`."""
    comp = complexity_arg.upper() if complexity_arg else None
    pref: Optional[str] = None
    m = (model_arg or "auto").strip()
    ml = m.lower()
    if ml in ("", "auto"):
        return comp, None
    if ml in ("simple", "fast"):
        return comp or "SIMPLE", None
    if ml in ("complex", "pro", "coding", "reasoning"):
        return comp or "COMPLEX", None
    pref = m
    return comp, pref


def run_cancellable(fn: Callable[[], Any], on_cancel: Optional[Callable[[], None]] = None) -> Any:
    """Execute `fn()` in a worker thread so Ctrl+C raises CancelledError immediately."""
    result_box: Dict[str, Any] = {}
    error_box: Dict[str, BaseException] = {}
    done = threading.Event()

    def _target() -> None:
        try:
            result_box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001
            error_box["exc"] = exc
        finally:
            done.set()

    worker = threading.Thread(target=_target, daemon=True)
    worker.start()
    try:
        while not done.wait(timeout=0.05):
            pass
    except KeyboardInterrupt as exc:
        if on_cancel:
            try:
                on_cancel()
            except Exception:
                pass
        raise CancelledError("Interrupted by Ctrl+C") from exc

    if "exc" in error_box:
        err = error_box["exc"]
        if isinstance(err, (KeyboardInterrupt, CancelledError)):
            raise CancelledError("Interrupted by Ctrl+C") from err
        raise err
    return result_box.get("value")


def _cancel_active_agent_job(client: Any) -> None:
    try:
        jobs = client.get_json("/api/jobs/status", timeout=2.0).get("jobs", [])
        for job in jobs:
            if job.get("kind") == "agent" and job.get("status") in ("RUNNING", "PROGRESSING"):
                jid = job.get("job_id")
                if jid:
                    client.post_json(f"/api/jobs/{jid}/cancel", {}, timeout=2.0)
                    break
    except Exception:
        pass


def _make_console(file=None) -> Any:
    if HAS_RICH:
        return Console(file=file or sys.stdout)
    return None


def _derive_local_title(prompt: str) -> str:
    line = " ".join((prompt or "").strip().splitlines()[:1])
    line = re.sub(r"\s+", " ", line).strip()
    if not line:
        return "New Session"
    return (line[:57] + "...") if len(line) > 60 else line


def _format_telemetry_footer(mode: str, res: Dict[str, Any]) -> str:
    provider = res.get("provider", "local")
    model = res.get("model", "auto")
    if "latency_ms" in res:
        lat_str = f"{float(res.get('latency_ms', 0.0)) / 1000.0:.2f}s"
    else:
        lat_str = f"{float(res.get('latency', 0.0)):.2f}s"
    toks = int(res.get("tokens_used", 0) or 0)
    cached = " • CACHED" if res.get("cached_memory") else ""
    return f"[{mode}] {provider}/{model} • {lat_str} • {toks} tok{cached} • $0.00"


def _render_query_result(
    res: Dict[str, Any],
    mode: str,
    console: Any = None,
    render_rich: bool = True,
) -> str:
    text = str(res.get("response", ""))
    footer = _format_telemetry_footer(mode, res)
    if console is not None and render_rich and HAS_RICH:
        console.print(Markdown(text))
        console.print(f"[dim]{footer}[/dim]")
    return f"{text}\n\n{footer}".strip()


def _render_agent_result(
    res: Dict[str, Any],
    console: Any = None,
    render_rich: bool = True,
    steps_already_printed: bool = False,
) -> str:
    lines: List[str] = []
    steps = res.get("steps") or []
    for st in steps:
        ok_tag = "OK" if st.get("success", True) else "ERR"
        line = f"  #{st.get('step_num')} {st.get('tool_name')}({json.dumps(st.get('arguments', {}))}) -> {ok_tag} ({st.get('duration_ms', 0)}ms)"
        lines.append(line)
        if not steps_already_printed and console is not None and render_rich and HAS_RICH:
            color = "green" if st.get("success", True) else "red"
            console.print(f"[{color}]{line}[/{color}]")
    answer = str(res.get("answer", ""))
    footer = _format_telemetry_footer("AGENT", res)
    if console is not None and render_rich and HAS_RICH:
        console.print(Panel(Markdown(answer), title="Agent Summary", border_style="green"))
        console.print(f"[dim]{footer}[/dim]")
    step_block = ("\n".join(lines) + "\n\n") if lines else ""
    return f"{step_block}{answer}\n\n{footer}".strip()


def _cap_compact_output(text: str, max_lines: int = 15, max_chars: int = 2000) -> str:
    """Cap verbose output cleanly to keep parent agent context small."""
    raw = (text or "").strip()
    if not raw:
        return ""
    lines = raw.splitlines()
    omitted = 0
    if len(lines) > max_lines:
        omitted = len(lines) - max_lines
        lines = lines[:max_lines]
    capped = "\n".join(lines)
    if len(capped) > max_chars:
        capped = capped[:max_chars].rstrip() + "..."
    if omitted > 0:
        capped += f"\n... [{omitted} lines truncated under --compact]"
    return capped


def _render_compact_agent_result(res: Dict[str, Any]) -> str:
    """Render concise sub-agent output: modified files, status, <=15 summary lines."""
    files = [str(f) for f in (res.get("files_modified") or []) if f]
    files_str = ", ".join(files) if files else "none"
    steps = res.get("steps") or []
    failed = [s for s in steps if not s.get("success", True)]
    status = "PASS (exit=0)" if not failed else f"FAIL ({len(failed)} failed step(s))"
    summary = _cap_compact_output(str(res.get("answer", "")), max_lines=15, max_chars=1800)
    footer = _format_telemetry_footer("AGENT", res)
    return f"Files modified: {files_str}\nStatus: {status}\n{summary}\n{footer}".strip()


def execute_shell_command(
    raw_cmd: str,
    state: SessionState,
    console: Any = None,
    render_rich: bool = True,
) -> Tuple[int, str]:
    """Execute direct local shell command (without calling LLM). Handles `!cd <dir>` cleanly."""
    cmd = raw_cmd.strip()
    if not cmd:
        return 0, ""

    # Handle `cd` cleanly inside Python state (never loses session_id)
    if cmd == "cd" or cmd.startswith("cd "):
        target_raw = cmd[2:].strip() or os.path.expanduser("~")
        candidate = Path(target_raw).expanduser()
        target = (candidate if candidate.is_absolute() else (Path(state.workspace_dir) / candidate)).resolve()
        if not target.is_dir():
            msg = f"cd: no such directory: {target_raw}"
            state.last_cmd_status = f"`{cmd[:80]}` -> exit=1"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return 1, msg
        state.workspace_dir = str(target)
        state.workspace = target.name or state.workspace
        state.last_cmd_status = f"`{cmd[:80]}` -> exit=0"
        msg = f"cwd -> {state.workspace_dir}"
        if console and render_rich:
            console.print(f"[cyan]{msg}[/cyan]")
        return 0, msg

    output_lines: List[str] = []
    popen_kwargs: Dict[str, Any] = {
        "shell": True,
        "cwd": state.workspace_dir,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **popen_kwargs)
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            clean_ln = line.rstrip("\n")
            output_lines.append(clean_ln)
            if console is not None and render_rich:
                console.print(clean_ln, markup=False, highlight=False)
        rc = proc.wait()
        state.last_cmd_status = f"`{cmd[:80]}` -> exit={rc}"
        tag = f"[exit={rc}]"
        if console is not None and render_rich and HAS_RICH:
            color = "green" if rc == 0 else "red"
            console.print(f"[{color}]{tag}[/{color}]")
        body = "\n".join(output_lines)
        if state.compact:
            body = _cap_compact_output(body, max_lines=15, max_chars=1800)
        return rc, f"{body}\n{tag}".strip()
    except KeyboardInterrupt:
        try:
            if os.name != "nt" and hasattr(os, "killpg"):
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
        except Exception:
            proc.terminate()
        state.last_cmd_status = f"`{cmd[:80]}` -> exit=130 (cancelled)"
        if console is not None and render_rich:
            console.print("\n[yellow][Cancelled][/yellow]")
        return 130, "[Cancelled]"


def _sync_remote_session(client: Any, state: SessionState) -> None:
    """Best-effort upsert active session metadata into SQLite via POST /api/sessions."""
    if not hasattr(client, "post_json"):
        return
    try:
        client.post_json(
            "/api/sessions",
            {
                "session_id": state.session_id,
                "title": state.session_title,
                "workspace": state.workspace,
                "workspace_dir": state.workspace_dir,
                "mode": (state.mode or "chat").lower(),
                "model": state.model or "auto",
            },
            timeout=3.0,
        )
    except Exception:
        pass


def expand_last_turn(state: SessionState, console: Any = None, render_rich: bool = True) -> str:
    """Format or print detailed tool arguments & full previews from the last turn (Ctrl+O / /expand)."""
    steps = state.last_turn_steps or []
    if not steps:
        msg = "[No detailed tool steps recorded for the last turn]"
        if console is not None and render_rich:
            console.print(f"[dim]{msg}[/dim]")
        return msg

    lines: List[str] = []
    for st in steps:
        s_num = st.get("step", st.get("step_num", "?"))
        tool = st.get("tool", st.get("tool_name", "?"))
        args = json.dumps(st.get("args", st.get("arguments", {})), ensure_ascii=False)
        ok = "OK" if st.get("success", True) else "ERR"
        dur = st.get("duration_ms", 0.0)
        preview = st.get("preview", st.get("output_preview", ""))
        block = f"#{s_num} {tool}({args}) [{ok} {dur}ms]\n{preview}"
        lines.append(block)
        if console is not None and render_rich:
            color = "green" if st.get("success", True) else "red"
            console.print(f"[{color}]#{s_num} {tool}({args}) [{ok} {dur}ms][/{color}]")
            if preview:
                console.print(preview, markup=False, highlight=False)
    return "\n\n".join(lines)


def restore_undo_checkpoint(state: SessionState) -> Tuple[bool, str]:
    """Restore file contents from the most recent [AGENT] turn checkpoint (/undo)."""
    if not state.undo_history:
        return False, "No file checkpoints available to undo."
    snap = state.undo_history.pop()
    if not snap:
        return False, "Last turn modified no snapshotted files."
    restored: List[str] = []
    deleted: List[str] = []
    root = Path(state.workspace_dir).resolve()
    for abs_path, old_content in snap.items():
        target = Path(abs_path)
        try:
            disp = str(target.relative_to(root))
        except ValueError:
            disp = abs_path
        if old_content is None:
            if target.exists():
                target.unlink()
                deleted.append(disp)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(old_content, encoding="utf-8")
            restored.append(disp)
    parts: List[str] = []
    if restored:
        parts.append(f"Restored {len(restored)} file(s): {', '.join(restored)}")
    if deleted:
        parts.append(f"Removed {len(deleted)} new file(s): {', '.join(deleted)}")
    return True, " | ".join(parts) if parts else "Nothing changed."


def execute_prompt(
    prompt: str,
    state: SessionState,
    client: Any,
    console: Any = None,
    render_rich: bool = True,
    return_raw: bool = False,
) -> Tuple[int, Any]:
    raw_mode = (state.mode or "auto").strip().lower()
    resolved_mode = resolve_execution_mode(prompt, raw_mode)
    banner_tag = f"AUTO → {resolved_mode.upper()}" if raw_mode == "auto" else resolved_mode.upper()
    if console is not None and render_rich:
        console.print(
            f"[dim]→ [{banner_tag}] Starting in {state.workspace_dir} • Model/Tier: {state.model} • Ctrl+C to cancel[/dim]"
        )

    if state.session_title == "New Session":
        state.session_title = _derive_local_title(prompt)
    _sync_remote_session(client, state)

    expanded_prompt, attached = expand_at_files(prompt, base_dir=state.workspace_dir)
    if attached and console is not None and render_rich:
        console.print(f"[dim]Attached @files: {', '.join(attached)}[/dim]")
    if state.compact and _COMPACT_INSTRUCTION.strip() not in expanded_prompt:
        expanded_prompt = f"{expanded_prompt}{_COMPACT_INSTRUCTION}"

    comp, pref = _resolve_model_routing(state.model, state.complexity)
    try:
        if resolved_mode in ("agent", "plan"):
            is_plan = resolved_mode == "plan"
            agent_prompt = f"{_PLAN_PREFIX}{expanded_prompt}" if is_plan else expanded_prompt
            allow_edits = False if is_plan else state.auto_approve_safe
            model_arg = pref or (state.model if state.model not in ("auto", "") else "coding")
            collected_steps: List[Dict[str, Any]] = []

            if hasattr(client, "agent_stream") and console is not None and render_rich and HAS_RICH:
                stop_ev = threading.Event()
                spinner_state = {"text": f"[{resolved_mode.upper()}] Starting • {model_arg} • Elapsed 0.0s"}

                def _run_stream():
                    spinner = Spinner("dots", text=Text(spinner_state["text"], style="cyan"))
                    group_state: Dict[str, Any] = {"kind": None, "files": []}
                    pending_calls: Dict[Any, Dict[str, Any]] = {}

                    def _flush_group(printer) -> None:
                        kind = group_state["kind"]
                        files = group_state["files"]
                        if not kind or not files:
                            group_state["kind"] = None
                            group_state["files"] = []
                            return
                        uniq = list(dict.fromkeys(files))
                        sample = ", ".join(uniq[:5]) + (f", +{len(uniq) - 5}" if len(uniq) > 5 else "")
                        label = "Explored" if kind == "explore" else "Edited"
                        printer.print(f"[cyan]● {label} {len(uniq)} file(s) ({sample})[/cyan]")
                        group_state["kind"] = None
                        group_state["files"] = []

                    with Live(spinner, console=console, refresh_per_second=10, transient=True) as live:
                        def _on_event(ev: str, data: Dict[str, Any]) -> None:
                            prov = data.get("provider", "local")
                            mdl = data.get("model", model_arg)
                            el = data.get("elapsed_s", 0.0)
                            if ev == "step_start":
                                st = int(data.get("step", 1))
                                mx = max(1, int(data.get("max_steps", 120)))
                                eta = data.get("eta_s", 0.0)
                                msg = f"[{resolved_mode.upper()}] Step {st}/{mx} • {prov}/{mdl} • Elapsed {el}s • Est. ~{eta}s left"
                                spinner.update(text=Text(msg, style="cyan"))
                                live.refresh()
                            elif ev == "thought":
                                _flush_group(live.console)
                                summary = str(data.get("summary", "")).strip()
                                ts = data.get("thought_s", 0.0)
                                if summary:
                                    live.console.print(f"[dim]○ Thought for {ts}s ({summary[:110]})[/dim]")
                            elif ev == "tool_call":
                                s_num = data.get("step", "?")
                                tool = data.get("tool", "?")
                                args = data.get("args", {}) or {}
                                pending_calls[s_num] = {"step": s_num, "tool": tool, "args": args}
                                if tool in _EXPLORE_TOOLS:
                                    target_lbl = str(args.get("path") or args.get("pattern") or ".")
                                    if group_state["kind"] not in (None, "explore"):
                                        _flush_group(live.console)
                                    group_state["kind"] = "explore"
                                    group_state["files"].append(Path(target_lbl).name or target_lbl)
                                elif tool in _EDIT_TOOLS:
                                    target_lbl = str(args.get("path") or "file")
                                    if group_state["kind"] not in (None, "edit"):
                                        _flush_group(live.console)
                                    group_state["kind"] = "edit"
                                    group_state["files"].append(Path(target_lbl).name or target_lbl)
                                else:
                                    _flush_group(live.console)
                            elif ev == "tool_result":
                                s_num = data.get("step", "?")
                                tool = data.get("tool", "?")
                                dur = data.get("duration_ms", 0.0)
                                ok = data.get("success", True)
                                call_info = pending_calls.pop(s_num, {"step": s_num, "tool": tool, "args": {}})
                                call_info["success"] = ok
                                call_info["duration_ms"] = dur
                                call_info["preview"] = data.get("preview", "")
                                collected_steps.append(call_info)
                                if tool == "run_command":
                                    cmd_s = str((call_info.get("args") or {}).get("command", ""))[:70]
                                    status_s = f"[green]✓ {dur}ms[/green]" if ok else "[red]✗ failed[/red]"
                                    live.console.print(f"● Ran (`{cmd_s}`) {status_s}")
                            elif ev == "final":
                                _flush_group(live.console)

                        res_stream = client.agent_stream(
                            agent_prompt,
                            workspace_dir=state.workspace_dir,
                            auto_approve_safe=allow_edits,
                            max_steps=120,
                            model=model_arg,
                            session_id=state.session_id,
                            on_event=_on_event,
                            stop_event=stop_ev,
                        )
                        _flush_group(live.console)
                        return res_stream

                res = run_cancellable(
                    _run_stream,
                    on_cancel=lambda: (stop_ev.set(), _cancel_active_agent_job(client)),
                )
                steps_printed = True
            else:
                res = run_cancellable(
                    lambda: client.agent_run(
                        agent_prompt,
                        workspace_dir=state.workspace_dir,
                        auto_approve_safe=allow_edits,
                        max_steps=120,
                        model=model_arg,
                        session_id=state.session_id,
                    ),
                    on_cancel=lambda: _cancel_active_agent_job(client),
                )
                steps_printed = False

            state.last_turn_steps = collected_steps or list(res.get("steps") or [])
            if not is_plan and isinstance(res.get("file_snapshots"), dict) and res["file_snapshots"]:
                state.undo_history.append(dict(res["file_snapshots"]))
            mod_files = [str(f) for f in (res.get("files_modified") or []) if f]
            for mf in mod_files:
                if mf not in state.last_modified_files:
                    state.last_modified_files.append(mf)
            failed_steps = [s for s in state.last_turn_steps if not s.get("success", True)]
            state.last_cmd_status = (
                f"[{resolved_mode.upper()}] PASS ({len(state.last_turn_steps)} steps)"
                if not failed_steps
                else f"[{resolved_mode.upper()}] FAIL ({len(failed_steps)} step error(s))"
            )
            state.total_tokens += int(res.get("tokens_used", 0) or 0)
            state.total_turns += 1
            if return_raw:
                return 0, res
            if state.compact:
                out_compact = _render_compact_agent_result(res)
                if console is not None and render_rich:
                    console.print(out_compact, markup=False)
                return 0, out_compact
            return 0, _render_agent_result(res, console=console, render_rich=render_rich, steps_already_printed=steps_printed)

        def _ask_call() -> Any:
            return client.ask(
                expanded_prompt,
                complexity=comp,
                conversation_id=state.conversation_id or state.session_id,
                workspace=state.workspace,
                provider_preference=pref,
                session_id=state.session_id,
            )

        if console is not None and render_rich and HAS_RICH:
            tier_label = pref or (comp.lower() if comp else (state.model or "auto"))
            stop_timer = threading.Event()
            started = time.monotonic()

            def _status_text() -> Text:
                elapsed_s = int(max(0.0, time.monotonic() - started))
                return Text(
                    f"[CHAT] Thinking (tier={tier_label}) • Elapsed {elapsed_s}s • Ctrl+C to cancel",
                    style="cyan",
                )

            spinner = Spinner("dots", text=_status_text())

            def _timer_loop(live_obj: Live) -> None:
                while not stop_timer.wait(0.2):
                    spinner.update(text=_status_text())
                    live_obj.refresh()

            with Live(spinner, console=console, refresh_per_second=10, transient=True) as live:
                timer_thread = threading.Thread(target=_timer_loop, args=(live,), daemon=True)
                timer_thread.start()
                try:
                    res = run_cancellable(_ask_call, on_cancel=stop_timer.set)
                finally:
                    stop_timer.set()
                    timer_thread.join(timeout=0.5)
        else:
            res = run_cancellable(_ask_call)
        if res.get("conversation_id"):
            state.conversation_id = res["conversation_id"]
        state.total_tokens += int(res.get("tokens_used", 0) or 0)
        state.total_turns += 1
        state.last_cmd_status = f"[CHAT] OK ({res.get('provider', 'local')}/{res.get('model', 'auto')})"
        if return_raw:
            return 0, res
        if state.compact:
            compact_chat = _cap_compact_output(str(res.get("response", "")), max_lines=15, max_chars=1800)
            if console is not None and render_rich:
                console.print(compact_chat, markup=False)
            return 0, compact_chat
        return 0, _render_query_result(res, mode="CHAT", console=console, render_rich=render_rich)
    except CancelledError:
        if console is not None and render_rich:
            console.print("\n[yellow][Cancelled][/yellow]")
        return 130, "[Cancelled]"
    except OpenQueryError as exc:
        if console is not None and render_rich:
            console.print(f"[red]oq error: {exc}[/red]")
        return 1, f"oq error: {exc}"


def _git_output(ws_dir: str, git_args: List[str]) -> Tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", ws_dir, *git_args],
        capture_output=True,
        text=True,
        timeout=10,
    )
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return proc.returncode, out.strip()


def _provider_is_active(p: Dict[str, Any]) -> bool:
    st = str(p.get("status", "")).upper()
    return st.startswith("ACTIVE") or st in ("DEGRADED", "RATE_LIMITED_TEMP")


def _extract_provider_quota(p: Dict[str, Any]) -> Tuple[str, str, str]:
    qs = p.get("quota_summary") or {}
    rem_req = qs.get("requests_left", p.get("remaining_requests_day", "-"))
    lim_req = qs.get("requests_limit")
    req_str = f"{rem_req}/{lim_req}" if lim_req else str(rem_req)

    rem_tok = qs.get("tokens_left", p.get("remaining_tokens_day", "-"))
    lim_tok = qs.get("tokens_limit")
    tok_str = f"{rem_tok}/{lim_tok}" if lim_tok else str(rem_tok)

    mdl = str(p.get("model") or p.get("default_model") or "")
    return req_str, tok_str, mdl


_CODING_CAPABILITY_BONUS: Dict[str, float] = {
    "google_vertex_adc": 92.0,
    "google_ai_pro": 91.0,
    "nvidia_nim": 90.0,
    "openrouter_free": 89.0,
    "mistral": 88.0,
    "groq": 86.0,
    "ollama": 83.0,
    "google_ai_studio": 80.0,
    "huggingface": 78.0,
    "cerebras": 76.0,
    "cloudflare_workers_ai": 70.0,
}

_SIMPLE_CAPABILITY_BONUS: Dict[str, float] = {
    "groq": 92.0,
    "google_ai_studio": 90.0,
    "cerebras": 89.0,
    "cloudflare_workers_ai": 85.0,
    "mistral": 84.0,
    "openrouter_free": 83.0,
    "nvidia_nim": 80.0,
    "ollama": 79.0,
    "google_vertex_adc": 78.0,
    "google_ai_pro": 77.0,
    "huggingface": 75.0,
}


def recommend_provider(
    keys_status: Dict[str, Any],
    prompt: str = "",
    complexity: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate task complexity & /api/keys/status to rank the best active free provider."""
    low_prompt = (prompt or "").lower()
    m_low = (model or "auto").strip().lower()

    if complexity:
        comp = complexity.strip().upper()
    elif m_low in ("simple", "fast"):
        comp = "SIMPLE"
    elif m_low in ("complex", "pro", "coding", "reasoning"):
        comp = "COMPLEX"
    elif not low_prompt:
        comp = "COMPLEX"
    else:
        complex_hit = (
            len(low_prompt) > 200
            or resolve_execution_mode(prompt, "auto") == "agent"
            or any(
                kw in low_prompt
                for kw in (
                    "rtl", "verilator", "yosys", "sva", "testbench", "scaffold",
                    "boilerplate", "architecture", "algorithm", "analyze", "triage",
                    "coverage", "cocotb", "synthesis", "debug", "refactor", "compare",
                )
            )
        )
        comp = "COMPLEX" if complex_hit else "SIMPLE"

    task_profile = "coding" if comp == "COMPLEX" else "simple"
    cap_map = _CODING_CAPABILITY_BONUS if comp == "COMPLEX" else _SIMPLE_CAPABILITY_BONUS

    candidates: List[Dict[str, Any]] = []
    for p in keys_status.get("providers") or []:
        if p.get("disabled_by_spend_lock"):
            continue
        status = str(p.get("status") or "").upper()
        if not _provider_is_active(p):
            continue

        pname = str(p.get("provider") or "")
        mdl = str(p.get("model") or p.get("default_model") or "")
        qs = p.get("quota_summary") or {}
        rem_req = qs.get("requests_left", p.get("remaining_requests_day"))
        lim_req = qs.get("requests_limit")
        rem_tok = qs.get("tokens_left", p.get("remaining_tokens_day"))
        pct_left = qs.get("percent_left")
        lat_ms = float(p.get("latency_ms") or 1000.0)

        # Skip exhausted providers when explicit 0 remaining quota is reported
        if rem_req is not None and isinstance(rem_req, (int, float)) and rem_req <= 0:
            continue
        if rem_tok is not None and isinstance(rem_tok, (int, float)) and rem_tok <= 0:
            continue

        is_active = status.startswith("ACTIVE")
        base_cap = cap_map.get(pname, 72.0)
        mdl_low = mdl.lower()
        if comp == "COMPLEX":
            if any(k in mdl_low for k in ("pro", "70b", "120b", "405b", "r1", "coder", "32b", "deepseek")):
                base_cap += 4.0
            elif "lite" in mdl_low or "8b" in mdl_low:
                base_cap -= 4.0

        req_ratio = (
            min(1.0, float(rem_req) / float(lim_req))
            if isinstance(rem_req, (int, float)) and isinstance(lim_req, (int, float)) and lim_req > 0
            else 0.85
        )
        pct_factor = (min(100.0, float(pct_left)) / 100.0) if isinstance(pct_left, (int, float)) else req_ratio
        quota_bonus = 12.0 * pct_factor
        # Prefer low-latency active providers cleanly while still prioritizing model quality
        latency_penalty = min(8.0, lat_ms / 1000.0)
        status_bonus = 25.0 if is_active else -25.0
        score = round(base_cap + quota_bonus + status_bonus - latency_penalty, 2)

        candidates.append(
            {
                "provider": pname,
                "model": mdl,
                "status": status,
                "auth_type": str(p.get("auth_type") or ""),
                "remaining_requests": rem_req,
                "remaining_tokens": rem_tok,
                "percent_left": pct_left,
                "latency_ms": round(lat_ms, 1),
                "score": score,
                "reason": (
                    f"{'active' if is_active else status.lower()} | "
                    f"cap={base_cap:.1f} quota_pct={pct_factor * 100:.0f}% lat={lat_ms:.0f}ms"
                ),
            }
        )

    candidates.sort(key=lambda c: (-float(c["score"]), str(c["provider"])))
    top = candidates[0] if candidates else None
    return {
        "spend_lock_enabled": bool(keys_status.get("spend_lock_enabled", True)),
        "complexity": comp,
        "task_profile": task_profile,
        "recommended_provider": top["provider"] if top else None,
        "recommended_model": top["model"] if top else None,
        "recommended": top,
        "fallback_order": [c["provider"] for c in candidates],
        "candidates": candidates,
    }


def _load_session_into_state(sess: Dict[str, Any], state: SessionState) -> None:
    state.session_id = sess["session_id"]
    state.conversation_id = sess["session_id"]
    state.session_title = sess.get("title") or "Resumed Session"
    state.workspace = sess.get("workspace") or state.workspace
    ws_dir = sess.get("workspace_dir") or ""
    if ws_dir and Path(ws_dir).is_dir():
        state.workspace_dir = ws_dir
    raw_mode = str(sess.get("active_mode") or "").strip().lower()
    if raw_mode in MODE_CYCLE:
        state.mode = raw_mode
    if sess.get("active_model"):
        state.model = sess["active_model"]
    state.total_turns = int(sess.get("turn_count") or 0)


def handle_slash_command(
    raw_line: str,
    state: SessionState,
    client: Any,
    console: Any = None,
    render_rich: bool = True,
) -> Tuple[bool, str]:
    """Execute a `/` command. Returns `(should_continue, text_output)`."""
    parts = raw_line.strip().split(maxsplit=1)
    cmd_token = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    canon = ALIAS_TO_COMMAND.get(cmd_token)

    if canon is None:
        msg = f"Unknown command: {cmd_token}. Type /help for available commands."
        if console and render_rich:
            console.print(f"[red]{msg}[/red]")
        return True, msg

    if canon == "/exit":
        msg = "Goodbye."
        if console and render_rich:
            console.print(f"[dim]{msg}[/dim]")
        return False, msg

    if canon == "/sh":
        if not arg:
            msg = "Usage: /sh <command> (or prefix directly with !<command>)"
            if console and render_rich:
                console.print(f"[yellow]{msg}[/yellow]")
            return True, msg
        _, sh_out = execute_shell_command(arg, state, console=console, render_rich=render_rich)
        return True, sh_out

    if canon == "/help":
        lines = ["OpenQuery CLI Slash Commands, !shell & Shortcuts:"]
        for cmd, aliases, desc in SLASH_COMMAND_SPECS:
            alias_str = f" ({', '.join(aliases)})" if aliases else ""
            lines.append(f"  {cmd}{alias_str:24s} - {desc}")
        lines.extend([
            "  !<cmd>                   - Execute shell command directly without LLM (`!cd <dir>` updates cwd)",
            "",
            "Keyboard Shortcuts:",
            "  Enter                    Submit prompt",
            "  Shift+Enter / Alt+Enter  Insert newline",
            "  Tab (empty line)         Cycle [AUTO] -> [AGENT] -> [PLAN] -> [CHAT] (keeps session_id)",
            "  Ctrl+O                   Expand last turn's full tool arguments and outputs",
            "  Ctrl+C                   Cancel running job/shell cleanly or clear buffer",
            "  Ctrl+Q / Ctrl+D          Quit oq",
            "  Ctrl+L                   Clear terminal screen",
            "  Up / Down                Command history (~/.openquery_history)",
        ])
        text = "\n".join(lines)
        if console and render_rich and HAS_RICH:
            tbl = Table(title="OpenQuery CLI Reference", show_header=True)
            tbl.add_column("Command", style="cyan", no_wrap=True)
            tbl.add_column("Aliases", style="dim")
            tbl.add_column("Description")
            for cmd, aliases, desc in SLASH_COMMAND_SPECS:
                tbl.add_row(cmd, ", ".join(aliases) or "-", desc)
            tbl.add_row("!<cmd>", "/sh", "Run local shell command directly in cwd (`!cd` changes cwd)")
            console.print(tbl)
            console.print(
                "[dim]Keys: Enter=submit | Shift/Alt+Enter=newline | Tab(empty)=toggle CHAT/AGENT | "
                "Ctrl+C=cancel | Ctrl+L=clear | Ctrl+Q/D=quit[/dim]"
            )
        return True, text

    if canon == "/sessions":
        try:
            res = client.get_json("/api/sessions?limit=35")
            sessions = res.get("sessions", [])
            lines = [f"Persisted Sessions ({len(sessions)}):"]
            for i, s in enumerate(sessions, start=1):
                lines.append(
                    f"  #{i} [{s.get('session_id')}] {s.get('title')} "
                    f"(ws={s.get('workspace')}, mode={s.get('active_mode')}, turns={s.get('turn_count')}, updated={str(s.get('updated_at', ''))[:19]})"
                )
            text = "\n".join(lines)
            if console and render_rich and HAS_RICH:
                tbl = Table(title="Persisted Sessions (/resume <index_or_id>)")
                tbl.add_column("#", justify="right", style="cyan")
                tbl.add_column("Session ID", style="dim")
                tbl.add_column("Title")
                tbl.add_column("Workspace", style="green")
                tbl.add_column("Mode")
                tbl.add_column("Turns", justify="right")
                tbl.add_column("Updated", style="dim")
                for i, s in enumerate(sessions, start=1):
                    tbl.add_row(
                        str(i),
                        str(s.get("session_id")),
                        str(s.get("title", "")),
                        str(s.get("workspace", "")),
                        str(s.get("active_mode", "")),
                        str(s.get("turn_count", 0)),
                        str(s.get("updated_at", ""))[:19],
                    )
                console.print(tbl)
            return True, text
        except OpenQueryError as exc:
            msg = f"Failed to fetch /api/sessions: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/resume":
        if not arg:
            msg = "Usage: /resume <index_or_id> (see `/sessions`)"
            if console and render_rich:
                console.print(f"[yellow]{msg}[/yellow]")
            return True, msg
        try:
            sess = client.get_json(f"/api/sessions/{urllib.parse.quote(arg)}")
            _load_session_into_state(sess, state)
            lines = [
                f"Resumed session [{state.session_id}] '{state.session_title}' "
                f"(mode={state.mode}, ws={state.workspace}, turns={state.total_turns})"
            ]
            if sess.get("compacted_summary"):
                lines.append(sess["compacted_summary"])
            for t in sess.get("recent_turns", [])[-3:]:
                lines.append(f"  T{t.get('turn_index')}[{t.get('mode')}] {str(t.get('user_prompt', ''))[:80]}")
            text = "\n".join(lines)
            if console and render_rich:
                console.print(Panel(text, title="Session Resumed", border_style="cyan") if HAS_RICH else text)
            return True, text
        except OpenQueryError as exc:
            msg = f"Resume failed: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/undo":
        ok, msg = restore_undo_checkpoint(state)
        if console and render_rich:
            color = "green" if ok else "yellow"
            console.print(f"[{color}]{msg}[/{color}]")
        return True, msg

    if canon == "/expand":
        msg = expand_last_turn(state, console=console, render_rich=render_rich)
        return True, msg

    if canon == "/auto":
        state.mode = "auto"
        _sync_remote_session(client, state)
        if arg:
            _, out = execute_prompt(arg, state, client, console=console, render_rich=render_rich)
            return True, out
        msg = f"Switched to [AUTO] smart routing mode (session={state.session_id}, workspace='{state.workspace_dir}')"
        if console and render_rich:
            console.print(f"[cyan]{msg}[/cyan]")
        return True, msg

    if canon == "/agent":
        state.mode = "agent"
        _sync_remote_session(client, state)
        if arg:
            _, out = execute_prompt(arg, state, client, console=console, render_rich=render_rich)
            return True, out
        msg = f"Switched to [AGENT] mode in {state.workspace_dir} (session={state.session_id}, auto_approve={state.auto_approve_safe})"
        if console and render_rich:
            console.print(f"[green]{msg}[/green]")
        return True, msg

    if canon == "/plan":
        state.mode = "plan"
        _sync_remote_session(client, state)
        if arg:
            _, out = execute_prompt(arg, state, client, console=console, render_rich=render_rich)
            return True, out
        msg = f"Switched to [PLAN] read-only planning mode in {state.workspace_dir} (session={state.session_id})"
        if console and render_rich:
            console.print(f"[magenta]{msg}[/magenta]")
        return True, msg

    if canon == "/chat":
        state.mode = "chat"
        _sync_remote_session(client, state)
        if arg:
            _, out = execute_prompt(arg, state, client, console=console, render_rich=render_rich)
            return True, out
        msg = f"Switched to [CHAT] mode (session={state.session_id}, workspace='{state.workspace}', model='{state.model}')"
        if console and render_rich:
            console.print(f"[cyan]{msg}[/cyan]")
        return True, msg

    if canon == "/mode":
        req_m = arg.strip().lower()
        if req_m in MODE_CYCLE:
            state.mode = req_m
            _sync_remote_session(client, state)
        elif not arg:
            _toggle_mode(state, client)
        msg = f"Mode: [{state.mode.upper()}] | session={state.session_id} | workspace={state.workspace} | dir={state.workspace_dir} | model={state.model}"
        if console and render_rich:
            console.print(f"[bold]{msg}[/bold]")
        return True, msg

    if canon == "/workspace":
        if arg:
            p = Path(arg).expanduser().resolve()
            if not p.is_dir():
                msg = f"Directory not found: {arg}"
                if console and render_rich:
                    console.print(f"[red]{msg}[/red]")
                return True, msg
            state.workspace_dir = str(p)
            state.workspace = p.name or state.workspace
            _sync_remote_session(client, state)
        msg = f"Workspace dir: {state.workspace_dir} | partition: {state.workspace} | session={state.session_id}"
        if console and render_rich:
            console.print(f"[cyan]{msg}[/cyan]")
        return True, msg

    if canon == "/clear":
        state.session_id = uuid.uuid4().hex[:12]
        state.session_title = "New Session"
        state.conversation_id = None
        state.total_tokens = 0
        state.total_turns = 0
        state.last_turn_steps = []
        state.undo_history = []
        state.last_cmd_status = None
        state.last_modified_files = []
        _sync_remote_session(client, state)
        msg = f"Started fresh session [{state.session_id}] and cleared counters."
        if console and render_rich:
            console.print(f"[green]{msg}[/green]")
        return True, msg

    if canon == "/checkpoint":
        mod_list: List[str] = list(state.last_modified_files)
        for snap in state.undo_history:
            for p_str in snap.keys():
                try:
                    rel = str(Path(p_str).resolve().relative_to(Path(state.workspace_dir).resolve()))
                except Exception:
                    rel = str(p_str)
                if rel not in mod_list:
                    mod_list.append(rel)
        rc_git, git_st = _git_output(state.workspace_dir, ["status", "--short"])
        if rc_git == 0 and git_st:
            for ln in git_st.splitlines()[:20]:
                parts = ln.strip().split(None, 1)
                if len(parts) == 2 and parts[1] not in mod_list:
                    mod_list.append(parts[1])

        last_status = state.last_cmd_status
        if not last_status and state.last_turn_steps:
            last_st = state.last_turn_steps[-1]
            ok_s = "OK" if last_st.get("success", True) else "FAILED"
            last_status = f"{last_st.get('tool', last_st.get('tool_name', 'step'))} -> {ok_s}"
        if not last_status:
            last_status = "idle (no commands run)"

        next_step = arg.strip() or "Run verification suite or `/clear` and resume from HANDOFF.md."
        mod_lines = "\n".join(f"- `{m}`" for m in mod_list[:20]) if mod_list else "- None recorded"
        md_lines = [
            "# OpenQuery Session Handoff",
            "",
            f"- **Session:** `{state.session_id}` ({state.session_title})",
            f"- **Workspace:** `{state.workspace_dir}` (partition=`{state.workspace}`, mode=`{state.mode}`, turns=`{state.total_turns}`, tokens=`{state.total_tokens}`)",
            f"- **Last Command Status:** {last_status}",
            "",
            "## Modified Files",
            mod_lines,
            "",
            "## Next Step",
            next_step,
            "",
        ]
        snapshot_md = "\n".join(md_lines)
        handoff_path = Path(state.workspace_dir) / "HANDOFF.md"
        wrote_file = False
        try:
            handoff_path.write_text(snapshot_md, encoding="utf-8")
            wrote_file = True
        except OSError:
            pass
        footer_note = f"\nSaved: {handoff_path}" if wrote_file else "\n(stdout only; HANDOFF.md not written)"
        out_msg = f"{snapshot_md.rstrip()}{footer_note}"
        if console and render_rich:
            console.print(Panel(Markdown(snapshot_md), title="Session Checkpoint (/clear safe)", border_style="green") if HAS_RICH else out_msg)
            if wrote_file:
                console.print(f"[dim]Wrote {handoff_path}[/dim]")
        return True, out_msg

    if canon == "/usage":
        try:
            ks = client.get_json("/api/keys/status")
            providers = ks.get("providers", [])
            shown = [p for p in providers if _provider_is_active(p)]
            lines = [
                f"Session [{state.session_id}]: turns={state.total_turns}, tokens={state.total_tokens}, spend=$0.00 (SPEND LOCK ACTIVE)",
                f"Active Free Providers: {len(shown)}/{len(providers)}",
            ]
            for p in shown:
                req_s, tok_s, mdl = _extract_provider_quota(p)
                lines.append(f"  - {p.get('provider')} [{p.get('status')}]: rem_tok={tok_s} rem_req={req_s} ({mdl})")
            text = "\n".join(lines)
            if console and render_rich and HAS_RICH:
                tbl = Table(title="Usage & Live Zero-Cost Provider Quotas ($0.00 Spend Lock)")
                tbl.add_column("Provider", style="cyan")
                tbl.add_column("Status")
                tbl.add_column("Auth", style="dim")
                tbl.add_column("Req Left/Cap", justify="right")
                tbl.add_column("Tok Left/Cap", justify="right")
                tbl.add_column("Model", style="dim")
                for p in shown:
                    req_s, tok_s, mdl = _extract_provider_quota(p)
                    tbl.add_row(
                        str(p.get("provider")),
                        str(p.get("status")),
                        str(p.get("auth_type", "")),
                        req_s,
                        tok_s,
                        mdl,
                    )
                console.print(
                    f"[bold]Session [{state.session_id}]:[/bold] {state.total_turns} turns • {state.total_tokens} tok • [green]$0.00[/green]"
                )
                console.print(tbl)
            return True, text
        except OpenQueryError as exc:
            msg = f"Failed to fetch /api/keys/status: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/models":
        if arg:
            state.model = arg
            msg = f"Model/provider preference set to '{state.model}' (session={state.session_id})"
            if console and render_rich:
                console.print(f"[cyan]{msg}[/cyan]")
            return True, msg
        try:
            v1 = client.get_json("/v1/models")
            ks = client.get_json("/api/keys/status")
            ids = [m.get("id") for m in v1.get("data", [])]
            shown = [p for p in ks.get("providers", []) if _provider_is_active(p)]
            active_strs = [f"{p.get('provider')}:{_extract_provider_quota(p)[2]}" for p in shown]
            text = f"Current: {state.model}\nAliases: {', '.join(ids)}\nActive providers: {', '.join(active_strs)}"
            if console and render_rich and HAS_RICH:
                tbl = Table(title="Configured & Live Free Providers (/model <name>)")
                tbl.add_column("Provider", style="cyan")
                tbl.add_column("Status")
                tbl.add_column("Active Model")
                tbl.add_column("Latency", justify="right", style="dim")
                for p in shown:
                    _, _, mdl = _extract_provider_quota(p)
                    tbl.add_row(
                        str(p.get("provider")),
                        str(p.get("status")),
                        mdl,
                        f"{p.get('latency_ms', '-')}ms",
                    )
                console.print(f"[cyan]Current model/tier:[/cyan] {state.model} | [bold]Aliases:[/bold] {', '.join(ids)}")
                console.print(tbl)
            return True, text
        except OpenQueryError as exc:
            msg = f"Failed to query models: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/diff":
        rc1, st_out = _git_output(state.workspace_dir, ["status", "-sb"])
        _, diff_stat = _git_output(state.workspace_dir, ["diff", "--stat"])
        if rc1 != 0:
            msg = st_out or "Not a git repository."
        else:
            msg = "\n".join(x for x in (st_out, diff_stat) if x) or "Clean working tree."
        if console and render_rich:
            console.print(msg)
        return True, msg

    if canon == "/review":
        rc, diff_txt = _git_output(state.workspace_dir, ["diff", "HEAD"])
        if rc != 0 or not diff_txt.strip():
            _, diff_txt = _git_output(state.workspace_dir, ["status", "-sb"])
        review_prompt = (
            "Review these uncommitted changes for bugs, edge cases, and verification gaps:\n\n"
            f"```diff\n{diff_txt[:12_000]}\n```"
        )
        prev_mode = state.mode
        state.mode = "chat"
        _, out = execute_prompt(review_prompt, state, client, console=console, render_rich=render_rich)
        state.mode = prev_mode
        return True, out

    if canon == "/init":
        try:
            res = client.post_json("/api/tools/repo-digest", {"path": state.workspace_dir})
            digest = res.get("digest") or res.get("summary") or json.dumps(res, indent=2)
            text = str(digest)[:4000]
            if console and render_rich and HAS_RICH:
                console.print(Panel(Markdown(text), title=f"Workspace Digest ({Path(state.workspace_dir).name})", border_style="cyan"))
            return True, text
        except OpenQueryError as exc:
            msg = f"Repo digest error: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/compact":
        try:
            res = client.post_json(f"/api/sessions/{urllib.parse.quote(state.session_id)}/compact", {})
            msg = (
                f"Compacted {res.get('compacted_turns', 0)} older turn(s) in session [{state.session_id}]: "
                f"{res.get('chars_before', 0)} -> {res.get('chars_after', 0)} chars "
                f"(saved ~{res.get('tokens_saved', 0)} tokens).\n{res.get('compacted_summary', '')}"
            )
            if console and render_rich:
                console.print(Panel(msg, title="Session Compaction Checkpoint", border_style="green") if HAS_RICH else msg)
            return True, msg
        except OpenQueryError as exc:
            msg = f"Compact info: {exc}"
            if console and render_rich:
                console.print(f"[yellow]{msg}[/yellow]")
            return True, msg

    if canon == "/memory":
        try:
            if arg:
                q = urllib.parse.quote(arg)
                w = urllib.parse.quote(state.workspace)
                res = client.get_json(f"/api/memory/search?q={q}&workspace={w}")
            else:
                w = urllib.parse.quote(state.workspace)
                res = client.get_json(f"/api/memory/recent?workspace={w}")
            items = res.get("items", [])
            lines = [f"Memory items ({len(items)} in workspace '{state.workspace}'):"]
            for it in items[:10]:
                lines.append(f"  - [{it.get('status', 'OK')}] {it.get('raw_query', '')[:80]}")
            text = "\n".join(lines)
            if console and render_rich:
                console.print(text)
            return True, text
        except OpenQueryError as exc:
            msg = f"Memory lookup error: {exc}"
            if console and render_rich:
                console.print(f"[red]{msg}[/red]")
            return True, msg

    if canon == "/doctor":
        lines = []
        try:
            health = client.get_json("/health")
            lines.append(f"Backend health: {health.get('status')} (db={health.get('checks', {}).get('database')})")
        except OpenQueryError as exc:
            lines.append(f"Backend health: ERROR ({exc})")
        try:
            ks = client.post_json("/api/keys/probe", {}) if cmd_token == "/probe" else client.get_json("/api/keys/status")
            provs = ks.get("providers", [])
            active = [p.get("provider") for p in provs if _provider_is_active(p)]
            lines.append(f"Active providers ({len(active)}/{len(provs)}): {', '.join(active)}")
        except OpenQueryError as exc:
            lines.append(f"Provider status: ERROR ({exc})")
        import shutil
        for tool_bin in ("git", "python", "node", "npm", "pytest", "ollama"):
            found = shutil.which(tool_bin) is not None
            lines.append(f"Local tool {tool_bin}: {'AVAILABLE' if found else 'not in PATH'}")
        text = "\n".join(lines)
        if console and render_rich:
            console.print(Panel(text, title="OpenQuery Doctor", border_style="cyan") if HAS_RICH else text)
        return True, text

    return True, ""


def _walk_workspace_files(root: Path, max_depth: int = 3, limit: int = 400) -> List[Tuple[str, bool]]:
    """Collect relative workspace files/dirs up to `max_depth`, skipping heavy build/vcs folders."""
    entries: List[Tuple[str, bool]] = []
    if not root.is_dir():
        return entries
    root_res = root.resolve()

    def _walk(cur: Path, depth: int) -> None:
        if depth > max_depth or len(entries) >= limit:
            return
        try:
            children = sorted(cur.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        for entry in children:
            if len(entries) >= limit:
                return
            if entry.name in _SKIP_WALK_DIRS or entry.name.startswith("."):
                continue
            rel = str(entry.relative_to(root_res))
            entries.append((rel, entry.is_dir()))
            if entry.is_dir() and depth < max_depth:
                _walk(entry, depth + 1)

    _walk(root_res, 1)
    return entries


class SlashAndFileCompleter(Completer):
    """Autocomplete `/` slash commands and fuzzy `@file` paths (up to depth 3) in REPL."""

    def __init__(self, state: SessionState):
        self.state = state

    def get_completions(self, document, complete_event):  # type: ignore[override]
        text = document.text_before_cursor
        stripped = text.lstrip()
        if stripped.startswith("/") and " " not in stripped:
            for cmd, aliases, desc in SLASH_COMMAND_SPECS:
                if cmd.startswith(stripped):
                    yield Completion(cmd, start_position=-len(stripped), display_meta=desc)
                for al in aliases:
                    if al.startswith(stripped):
                        yield Completion(al, start_position=-len(stripped), display_meta=f"alias -> {cmd}")
            return

        m = re.search(r"@([A-Za-z0-9_./-]*)$", text)
        if m:
            needle = m.group(1).lower()
            root = Path(self.state.workspace_dir)
            items = _walk_workspace_files(root, max_depth=3, limit=400)
            scored: List[Tuple[int, str, bool]] = []
            for rel, is_dir in items:
                low = rel.lower()
                if not needle:
                    scored.append((0, rel, is_dir))
                elif low.startswith(needle):
                    scored.append((0, rel, is_dir))
                elif needle in low:
                    scored.append((1, rel, is_dir))
                else:
                    # Fuzzy subsequence match (e.g. oqcli -> oq_cli.py)
                    it = iter(low)
                    if all(ch in it for ch in needle):
                        scored.append((2, rel, is_dir))
            scored.sort(key=lambda x: (x[0], len(x[1]), x[1].lower()))
            for _, rel, is_dir in scored[:25]:
                disp = rel + ("/" if is_dir else "")
                yield Completion(disp, start_position=-len(m.group(1)), display_meta="dir" if is_dir else "file")


def _resume_session(client: Any, state: SessionState, ref: Optional[str] = None) -> bool:
    try:
        sess = client.get_json(f"/api/sessions/{urllib.parse.quote(ref or '1')}")
        if sess and sess.get("session_id"):
            _load_session_into_state(sess, state)
            return True
    except Exception:
        pass
    try:
        res = client.get_json("/api/conversations")
        convs = res.get("conversations", [])
        if convs:
            state.conversation_id = str(convs[0].get("id"))
            state.session_id = state.conversation_id
            return True
    except Exception:
        pass
    return False


def _toggle_mode(state: SessionState, client: Any = None) -> str:
    cur = (state.mode or "auto").strip().lower()
    idx = MODE_CYCLE.index(cur) if cur in MODE_CYCLE else 0
    state.mode = MODE_CYCLE[(idx + 1) % len(MODE_CYCLE)]
    _sync_remote_session(client, state)
    return state.mode


def _is_slash_command(stripped: str) -> bool:
    if not stripped.startswith("/"):
        return False
    first_tok = stripped.split()[0].lower()
    if first_tok in ALIAS_TO_COMMAND:
        return True
    return "\n" not in stripped and "/" not in first_tok[1:]


def _build_key_bindings(state: SessionState, client: Any = None, console: Any = None):
    kb = KeyBindings()

    def _insert_nl(event):
        event.current_buffer.insert_text("\n")

    if Keys is not None:
        @kb.add(Keys.BracketedPaste)
        def _bracketed_paste(event):
            raw = (getattr(event, "data", "") or "").replace("\r\n", "\n").replace("\r", "\n")
            event.current_buffer.insert_text(raw)

    @kb.add("enter")
    def _submit(event):
        buf = event.current_buffer
        raw_data = getattr(event, "data", "\r")
        if raw_data not in ("\r", "\n", ""):
            buf.insert_text("\n")
            return
        kp = getattr(event, "key_processor", None)
        queue = list(getattr(kp, "input_queue", ()) or ())
        cpr_key = getattr(Keys, "CPRResponse", None) if Keys is not None else None
        pending = [k for k in queue if getattr(k, "data", "") != "_Flush" and getattr(k, "key", None) != cpr_key]
        if pending:
            ctrl_j_key = getattr(Keys, "ControlJ", "c-j") if Keys is not None else "c-j"
            if getattr(pending[0], "key", None) != ctrl_j_key:
                buf.insert_text("\n")
            return
        if buf.document.current_line_before_cursor.endswith("\\"):
            buf.delete_before_cursor(1)
            buf.insert_text("\n")
            return
        buf.validate_and_handle()

    kb.add("escape", "enter")(_insert_nl)
    kb.add("c-j")(_insert_nl)
    for seq in (
        ("s-enter",),
        ("escape", "[", "1", "3", ";", "2", "u"),
        ("escape", "[", "1", "3", ";", "5", "u"),
        ("escape", "[", "2", "7", ";", "2", ";", "1", "3", "~"),
    ):
        try:
            kb.add(*seq)(_insert_nl)
        except ValueError:
            pass

    empty_buf = Condition(lambda: not get_app().current_buffer.text)
    non_empty_buf = Condition(lambda: bool(get_app().current_buffer.text))

    @kb.add("s-tab", eager=True)
    @kb.add("c-i", filter=empty_buf, eager=True)
    def _tab_toggle_mode(event):
        new_mode = _toggle_mode(state, client)
        def _print_switch():
            print(f"[Switched to {new_mode.upper()} mode]")
        run_in_terminal(_print_switch)
        event.app.invalidate()

    @kb.add("c-i", filter=non_empty_buf)
    def _tab_complete(event):
        event.current_buffer.start_completion(select_first=False)

    @kb.add("c-q")
    def _quit(event):
        event.app.exit(exception=EOFError())

    @kb.add("c-d")
    def _ctrl_d(event):
        if not event.current_buffer.text:
            event.app.exit(exception=EOFError())
        else:
            event.current_buffer.delete(1)

    @kb.add("c-l")
    def _clear_screen(event):
        event.app.renderer.clear()

    @kb.add("c-o", eager=True)
    def _expand_last(event):
        run_in_terminal(lambda: expand_last_turn(state, console=console, render_rich=True))
        event.app.invalidate()

    @kb.add("c-c")
    def _ctrl_c(event):
        event.current_buffer.reset()

    return kb


def run_interactive(state: SessionState, client: Any) -> int:
    if not HAS_PROMPT_TOOLKIT:
        print("oq interactive mode requires 'prompt_toolkit' and 'rich' installed.", file=sys.stderr)
        return 1

    console = _make_console()
    _sync_remote_session(client, state)
    hist_path = Path(state.history_file)
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    history = FileHistory(str(hist_path))
    completer = SlashAndFileCompleter(state)
    kb = _build_key_bindings(state, client=client, console=console)

    session = PromptSession(
        history=history,
        completer=completer,
        complete_while_typing=True,
        multiline=True,
        key_bindings=kb,
    )

    if console and HAS_RICH:
        mode_tag = (state.mode or "chat").upper()
        console.print(
            Panel(
                f"[bold cyan]OpenQuery Interactive Workstation[/bold cyan]  "
                f"([green]$0.00 Spend Lock[/green])\n"
                f"Mode: [bold]{mode_tag}[/bold] | Session: [cyan]{state.session_title}[/cyan] ([dim]{state.session_id}[/dim])\n"
                f"Workspace: [bold]{state.workspace_dir}[/bold] (partition: {state.workspace}) | Tier/Model: [bold]{state.model}[/bold]\n"
                f"[dim]Shortcuts: Tab toggle mode • !cmd direct shell • /sessions • @file • Ctrl+C cancel • Ctrl+Q quit[/dim]",
                border_style="cyan",
            )
        )

    while True:
        try:
            mode_tag = (state.mode or "chat").upper()
            prompt_msg = HTML(
                f"<ansicyan><b>[{mode_tag}]</b></ansicyan> "
                f"<ansigreen>{Path(state.workspace_dir).name}</ansigreen> "
                f"<ansibrightblack>({state.session_id[:6]}) oq&gt;</ansibrightblack> "
            )
            toolbar = HTML(
                f" <b>[{mode_tag}]</b> (Tab) | <b>Session:</b> {state.session_id[:8]} ({state.total_turns}t) | "
                f"<b>Model:</b> {state.model} | <b>Tokens:</b> {state.total_tokens} | "
                f"<b>$0.00</b> | <b>!cmd</b> shell | <b>Ctrl+Q</b> quit "
            )
            line = session.prompt(prompt_msg, bottom_toolbar=toolbar)
        except EOFError:
            break
        except KeyboardInterrupt:
            continue

        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("!"):
            execute_shell_command(stripped[1:], state, console=console, render_rich=True)
            continue
        if _is_slash_command(stripped):
            should_continue, _ = handle_slash_command(stripped, state, client, console=console, render_rich=True)
            if not should_continue:
                break
            continue

        execute_prompt(stripped, state, client, console=console, render_rich=True)

    return 0


def run_cli(
    argv: Optional[List[str]] = None,
    stdin_text: Optional[str] = None,
    client: Optional[Any] = None,
) -> Tuple[int, str]:
    parser = build_parser()
    args = parser.parse_args(argv)

    if stdin_text is None:
        try:
            stdin_text = sys.stdin.read() if not sys.stdin.isatty() else ""
        except OSError:
            stdin_text = ""

    init_mode = "agent" if args.agent else ("plan" if getattr(args, "plan", False) else ("chat" if (args.batch is not None or args.print_mode is not None) else "auto"))
    ws_dir = str(Path(args.workspace_dir or os.getcwd()).expanduser().resolve())
    ws_name = args.workspace or (Path(ws_dir).name if init_mode in ("agent", "plan") else "automation")
    state = SessionState(
        mode=init_mode,
        workspace=ws_name,
        workspace_dir=ws_dir,
        model=args.model or "auto",
        complexity=args.complexity.upper() if args.complexity else None,
        auto_approve_safe=not args.no_auto_approve,
        compact=bool(getattr(args, "compact", False)),
    )
    oq_client = client or OpenQueryClient(base_url=args.url, workspace=state.workspace)

    if args.resume_ref:
        _resume_session(oq_client, state, args.resume_ref)
    elif args.continue_last:
        _resume_session(oq_client, state, "1")

    prompt_parts = list(args.prompt or [])
    if args.batch:
        prompt_parts = [args.batch, *prompt_parts]
    elif args.print_mode and args.print_mode != "__FLAG__":
        prompt_parts = [args.print_mode, *prompt_parts]

    if getattr(args, "recommend", False):
        rec_prompt = " ".join(prompt_parts).strip() or stdin_text.strip()
        try:
            ks = oq_client.get_json("/api/keys/status")
            rec = recommend_provider(
                ks,
                prompt=rec_prompt,
                complexity=args.complexity,
                model=args.model,
            )
            return 0, json.dumps(rec, indent=2)
        except OpenQueryError as exc:
            return 1, json.dumps({"error": f"Failed to fetch /api/keys/status: {exc}"}, indent=2)

    has_one_shot_input = bool(prompt_parts or args.file_path or stdin_text.strip())
    if args.interactive or (not has_one_shot_input and sys.stdin.isatty() and args.print_mode is None and args.batch is None):
        if argv is None or args.interactive:
            rc = run_interactive(state, oq_client)
            return rc, ""

    if prompt_parts and prompt_parts[0].startswith("!"):
        return execute_shell_command(" ".join(prompt_parts)[1:], state, console=None, render_rich=False)

    if prompt_parts and _is_slash_command(" ".join(prompt_parts)) and len(prompt_parts) <= 2 and not args.file_path and not stdin_text.strip():
        _, text_out = handle_slash_command(" ".join(prompt_parts), state, oq_client, console=None, render_rich=False)
        return 0, text_out

    try:
        full_prompt = assemble_prompt(
            prompt_parts,
            stdin_text=stdin_text,
            file_path=args.file_path,
            base_dir=state.workspace_dir,
        )
    except (FileNotFoundError, ValueError) as exc:
        return 2, f"oq error: {exc}"

    comp, pref = _resolve_model_routing(state.model, state.complexity)
    exec_mode = resolve_execution_mode(full_prompt, state.mode)
    if state.compact and _COMPACT_INSTRUCTION.strip() not in full_prompt:
        full_prompt = f"{full_prompt}{_COMPACT_INSTRUCTION}"

    try:
        if exec_mode in ("agent", "plan"):
            is_plan = exec_mode == "plan"
            agent_prompt = f"{_PLAN_PREFIX}{full_prompt}" if is_plan else full_prompt
            allow_edits = False if is_plan else state.auto_approve_safe
            model_arg = pref or (state.model if state.model not in ("auto", "") else "coding")
            res = run_cancellable(
                lambda: oq_client.agent_run(
                    agent_prompt,
                    workspace_dir=state.workspace_dir,
                    auto_approve_safe=allow_edits,
                    max_steps=120,
                    model=model_arg,
                    session_id=state.session_id,
                ),
                on_cancel=lambda: _cancel_active_agent_job(oq_client),
            )
            if state.compact:
                if args.as_json:
                    compact_json = {
                        "files_modified": res.get("files_modified", []),
                        "answer": _cap_compact_output(str(res.get("answer", "")), max_lines=15, max_chars=1800),
                        "provider": res.get("provider"),
                        "model": res.get("model"),
                        "tokens_used": res.get("tokens_used"),
                        "cost": res.get("cost", 0.0),
                    }
                    return 0, json.dumps(compact_json, indent=2)
                return 0, _render_compact_agent_result(res)
            if args.as_json:
                return 0, json.dumps(res, indent=2)
            if args.print_mode is not None:
                return 0, str(res.get("answer", ""))
            return 0, _render_agent_result(res, console=None, render_rich=False)

        ask_kwargs: Dict[str, Any] = {
            "complexity": comp,
            "workspace": state.workspace,
            "session_id": state.session_id,
        }
        if state.conversation_id:
            ask_kwargs["conversation_id"] = state.conversation_id
        if pref:
            ask_kwargs["provider_preference"] = pref

        res = run_cancellable(lambda: oq_client.ask(full_prompt, **ask_kwargs))
    except CancelledError:
        return 130, "[Cancelled]"
    except OpenQueryError as exc:
        return 1, f"oq error: {exc}"

    if args.as_json:
        resp_txt = str(res.get("response", ""))
        if state.compact:
            resp_txt = _cap_compact_output(resp_txt, max_lines=15, max_chars=1800)
        summary = {
            "response": resp_txt,
            "provider": res.get("provider"),
            "model": res.get("model"),
            "latency": res.get("latency"),
            "tokens_used": res.get("tokens_used"),
            "complexity_tier": res.get("complexity_tier"),
            "cached_memory": res.get("cached_memory", False),
            "conversation_id": res.get("conversation_id"),
        }
        return 0, json.dumps(summary, indent=2)

    if state.compact:
        return 0, _cap_compact_output(str(res.get("response", "")), max_lines=15, max_chars=1800)

    if args.print_mode is not None or args.batch is None:
        return 0, str(res.get("response", ""))

    return 0, _render_query_result(res, mode="CHAT", console=None, render_rich=False)


def main() -> None:
    code, output = run_cli()
    if output:
        print(output)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
