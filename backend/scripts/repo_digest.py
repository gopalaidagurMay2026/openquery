#!/usr/bin/env python3
"""Generate compact, token-budgeted directory tree + module/symbol summary."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".next", "dist", "build"}
CODE_EXTS = {".sv", ".v", ".py", ".c", ".h", ".ts", ".tsx"}

SYMBOL_PATTERNS = {
    ".py": re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".sv": re.compile(r"^\s*(?:module|interface|package|class)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".v": re.compile(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".ts": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".tsx": re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class|interface)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".c": re.compile(r"^[A-Za-z_][A-Za-z0-9_*\s]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\("),
    ".h": re.compile(r"^\s*(?:typedef\s+struct|struct|enum|#[ ]*define)\s+([A-Za-z_][A-Za-z0-9_]*)"),
}


def build_repo_digest(root_dir: str, max_lines: int = 38) -> str:
    root = Path(root_dir).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Workspace not found: {root_dir}")

    entries: list[str] = [f"REPO_DIGEST: {root.name} ({root})"]
    counts = {ext: 0 for ext in CODE_EXTS}
    file_summaries: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            if ext not in CODE_EXTS:
                continue
            counts[ext] = counts.get(ext, 0) + 1
            rel_file = fname if str(rel_dir) == "." else str(rel_dir / fname)
            pat = SYMBOL_PATTERNS.get(ext)
            syms: list[str] = []
            if pat and fpath.stat().st_size < 512_000:
                try:
                    for ln in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
                        m = pat.match(ln)
                        if m:
                            syms.append(m.group(1))
                        if len(syms) >= 5:
                            break
                except Exception:
                    pass
            sym_note = f" -> [{', '.join(syms)}]" if syms else ""
            file_summaries.append(f"- {rel_file}{sym_note}")

    active_counts = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items()) if v > 0)
    entries.append(f"FILES: {len(file_summaries)} ({active_counts or 'none'})")
    budget = max(5, min(max_lines, 40) - len(entries))
    entries.extend(file_summaries[:budget])
    if len(file_summaries) > budget:
        entries.append(f"... (+{len(file_summaries) - budget} more files)")
    return "\n".join(entries[:40])


def main() -> None:
    parser = argparse.ArgumentParser(description="Compact token-budgeted repo digest.")
    parser.add_argument("path", nargs="?", default=".", help="Repository path")
    parser.add_argument("--max-lines", type=int, default=38, help="Max stdout lines (<=40)")
    parser.add_argument("--out", default=None, help="Optional output .md file")
    args = parser.parse_args()

    digest = build_repo_digest(args.path, max_lines=args.max_lines)
    if args.out:
        Path(args.out).write_text(digest + "\n", encoding="utf-8")
    print(digest)


if __name__ == "__main__":
    main()
