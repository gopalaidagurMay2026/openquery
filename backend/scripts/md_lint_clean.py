#!/usr/bin/env python3
"""Audit and sanitize Markdown files for non-printable chars, broken fences/tables, and whitespace."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def lint_and_clean_markdown(file_path: str, fix: bool = False) -> dict:
    p = Path(file_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    raw_bytes = p.read_bytes()
    text = raw_bytes.decode("utf-8", errors="replace")
    issues: list[str] = []

    ctrl_hits = len(CONTROL_RE.findall(text))
    if ctrl_hits:
        issues.append(f"non_printable_chars={ctrl_hits}")

    lines = text.replace("\r\n", "\n").splitlines()
    trailing_ws = sum(1 for ln in lines if ln != ln.rstrip(" \t"))
    if trailing_ws:
        issues.append(f"trailing_whitespace_lines={trailing_ws}")

    fence_count = sum(1 for ln in lines if ln.strip().startswith("```"))
    if fence_count % 2 != 0:
        issues.append("unclosed_code_fence")

    broken_tables = 0
    expected_cols = None
    for ln in lines:
        s = ln.strip()
        if s.startswith("|") and s.endswith("|"):
            cols = s.count("|") - 1
            if expected_cols is None:
                expected_cols = cols
            elif cols != expected_cols:
                broken_tables += 1
        else:
            expected_cols = None
    if broken_tables:
        issues.append(f"broken_table_rows={broken_tables}")

    fixed = False
    if fix:
        cleaned_lines = [CONTROL_RE.sub("", ln).rstrip(" \t") for ln in lines]
        if fence_count % 2 != 0:
            cleaned_lines.append("```")
        new_text = "\n".join(cleaned_lines) + "\n"
        if new_text != text:
            p.write_text(new_text, encoding="utf-8")
            fixed = True

    return {
        "file": str(p),
        "clean": len(issues) == 0,
        "issues": issues,
        "fixed": fixed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Lint and sanitize Markdown files.")
    parser.add_argument("path", help="Markdown file path")
    parser.add_argument("--fix", action="store_true", help="Rewrite cleaned Markdown in place")
    args = parser.parse_args()

    res = lint_and_clean_markdown(args.path, fix=args.fix)
    status = "CLEAN" if res["clean"] else ("FIXED" if res["fixed"] else "ISSUES_FOUND")
    print(f"STATUS: {status}\nFILE: {res['file']}\nISSUES: {', '.join(res['issues']) or 'none'}")
    sys.exit(0 if (res["clean"] or res["fixed"]) else 1)


if __name__ == "__main__":
    main()
