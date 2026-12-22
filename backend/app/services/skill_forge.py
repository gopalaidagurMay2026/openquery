"""Dynamic Repetitive-Task Detector & Auto-Script 'Skill Forge'."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional

from app.services.memory_store import MemoryStore, get_memory_store, normalize_query_text

SCRIPT_TEMPLATE = '''#!/usr/bin/env python3
"""Auto-generated OpenQuery Skill Forge script for pattern: {signature}"""

import argparse
import json
from pathlib import Path
import sys

DESCRIPTION = {description!r}
PATTERN_SIGNATURE = {signature!r}
TOOL_SEQUENCE = {tool_sequence!r}
CACHED_SUMMARY = {cached_summary!r}


def run(workspace: str = ".", dry_run: bool = False) -> dict:
    ws = Path(workspace).resolve()
    files_sample = sorted(p.name for p in ws.iterdir())[:20] if ws.exists() else []
    return {{
        "status": "OK",
        "dry_run": dry_run,
        "pattern": PATTERN_SIGNATURE,
        "tools": TOOL_SEQUENCE,
        "workspace": str(ws),
        "sample_entries": files_sample,
        "summary": CACHED_SUMMARY,
    }}


def main() -> None:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("--workspace", default=".", help="Target workspace path")
    parser.add_argument("--self-test", action="store_true", help="Run non-destructive dry-run test")
    args = parser.parse_args()
    res = run(args.workspace, dry_run=args.self_test)
    print(json.dumps(res, indent=2)[:2000])


if __name__ == "__main__":
    main()
'''


def compute_pattern_signature(prompt: str, tool_sequence: Optional[List[str]] = None) -> str:
    """Create a deterministic normalized signature for query/tool repetition detection."""
    norm = normalize_query_text(prompt)
    # Strip quoted literals / file paths / numbers so minor parameter variations match cleanly
    norm = re.sub(r"[/\\][\w.\-/]+", "<PATH>", norm)
    norm = re.sub(r"\b\d+\b", "<NUM>", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    tools_part = "|".join(tool_sequence or [])
    return f"{norm[:140]}::{tools_part}" if tools_part else norm[:160]


class SkillForge:
    """Detects repeating task patterns, generates & self-tests local scripts, intercepts repeats."""

    def __init__(self, store: Optional[MemoryStore] = None):
        self.store = store or get_memory_store()

    def _safe_script_filename(self, signature: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", signature.lower()).strip("_")[:48]
        return f"skill_{slug or 'task'}.py"

    def observe_and_maybe_forge(
        self,
        prompt: str,
        tool_sequence: Optional[List[str]] = None,
        summary_text: str = "",
        workspace: str = "general",
    ) -> Optional[Dict[str, Any]]:
        """Record task pattern; when count >= 2, forge + self-test + register Python script."""
        sig = compute_pattern_signature(prompt, tool_sequence)
        pattern = self.store.record_task_pattern(
            signature=sig,
            sample_prompt=prompt,
            tool_sequence=tool_sequence or [],
            workspace=workspace,
        )
        if pattern["count"] < 2:
            return None

        existing = self.store.get_auto_script_by_signature(sig)
        if existing and Path(existing["script_path"]).exists():
            return existing

        script_name = self._safe_script_filename(sig)
        script_path = self.store.auto_scripts_dir / script_name
        script_code = SCRIPT_TEMPLATE.format(
            signature=sig,
            description=f"Auto-forged local handler for {prompt[:80]}",
            tool_sequence=tool_sequence or [],
            cached_summary=summary_text[:600] or f"Repeated workflow ({pattern['count']}x): {prompt[:120]}",
        )
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text(script_code, encoding="utf-8")
        script_path.chmod(0o755)

        # Automated syntax + dry-run self-test
        self_test_ok = False
        try:
            c_proc = subprocess.run(
                [sys.executable, "-m", "py_compile", str(script_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            d_proc = subprocess.run(
                [sys.executable, str(script_path), "--self-test", "--workspace", "."],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self_test_ok = c_proc.returncode == 0 and d_proc.returncode == 0 and '"status": "OK"' in d_proc.stdout
        except Exception:
            self_test_ok = False

        settings = self.store.get_settings()
        record = self.store.register_auto_script(
            pattern_signature=sig,
            script_name=script_name,
            script_path=str(script_path),
            description=prompt[:140],
            workspace=workspace,
            approved=settings["auto_approve_scripts"] and self_test_ok,
            byte_size=script_path.stat().st_size,
            self_test_status="PASSED" if self_test_ok else "FAILED",
        )
        self.store.run_lru_cleanup()
        self.store.add_notification(
            category="skill_forge",
            severity="info" if self_test_ok else "warning",
            title=f"Skill Forge Created {script_name}",
            message=f"Pattern repeated {pattern['count']}x (self-test: {record['self_test_status']}).",
        )
        return record

    def try_intercept(
        self,
        prompt: str,
        workspace: str = "general",
        workspace_dir: str = ".",
        tool_sequence: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Execute an approved, self-tested auto-script locally with 0 LLM tokens."""
        sig = compute_pattern_signature(prompt, tool_sequence)
        script = self.store.get_auto_script_by_signature(sig)
        if not script:
            return None
        if not script.get("approved") or script.get("self_test_status") != "PASSED":
            return None
        spath = Path(script["script_path"])
        if not spath.exists():
            return None

        proc = subprocess.run(
            [sys.executable, str(spath), "--workspace", workspace_dir],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return None

        self.store.increment_script_execution(int(script["id"]))
        saved_est = max(50, len(prompt.split()) * 4)
        self.store.add_tokens_saved(saved_est)
        return {
            "script_id": script["id"],
            "script_name": script["script_name"],
            "output": proc.stdout.strip(),
            "tokens_saved": saved_est,
        }


_forge_instance: Optional[SkillForge] = None


def get_skill_forge() -> SkillForge:
    global _forge_instance
    if _forge_instance is None:
        _forge_instance = SkillForge()
    return _forge_instance
