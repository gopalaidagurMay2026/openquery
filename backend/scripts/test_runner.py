#!/usr/bin/env python3
"""Run pytest, verilator --lint-only, or gcc locally and extract compact failure lines (<=30)."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


def run_local_check(tool: str, target: str, extra_args: list[str] | None = None) -> dict:
    extra = extra_args or []
    if tool == "pytest":
        cmd = [sys.executable, "-m", "pytest", target, "-q", "--tb=short", *extra]
    elif tool == "verilator":
        cmd = ["verilator", "--lint-only", "-Wall", target, *extra]
    elif tool == "gcc":
        cmd = ["gcc", "-fsyntax-only", "-Wall", "-Wextra", target, *extra]
    else:
        raise ValueError(f"Unsupported tool: {tool}")

    cwd = str(Path(target).resolve().parent if Path(target).is_file() else Path(target).resolve())
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()

    if proc.returncode == 0:
        summary_lines = combined[-5:] if combined else ["PASS"]
    else:
        fail_lines = [
            ln for ln in combined
            if any(tok in ln for tok in ("FAILED", "ERROR", "Error", "error:", "%Error", "AssertionError", "E   "))
        ]
        summary_lines = (fail_lines or combined)[-30:]

    return {
        "tool": tool,
        "returncode": proc.returncode,
        "passed": proc.returncode == 0,
        "lines": summary_lines[:30],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compact local test/lint runner (<=30 failing lines).")
    parser.add_argument("tool", choices=["pytest", "verilator", "gcc"])
    parser.add_argument("target", help="Test directory or source file")
    args = parser.parse_args()

    res = run_local_check(args.tool, args.target)
    print(f"TOOL: {res['tool']} | EXIT: {res['returncode']} | STATUS: {'PASS' if res['passed'] else 'FAIL'}")
    for ln in res["lines"][:30]:
        print(ln[:200])
    sys.exit(res["returncode"])


if __name__ == "__main__":
    main()
