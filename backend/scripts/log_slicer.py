#!/usr/bin/env python3
"""Extract compact +-15-line failure windows from simulation or server logs (<=40 lines)."""

from __future__ import annotations

import argparse
from pathlib import Path
import re

ERROR_RE = re.compile(r"(ERROR|FATAL|FAIL|Traceback|AssertionError|Exception|HTTP 5\d\d|429)", re.I)


def slice_log(log_path: str, window: int = 15, max_output_lines: int = 38) -> str:
    p = Path(log_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Log not found: {log_path}")

    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    hit_idx = next((i for i, ln in enumerate(lines) if ERROR_RE.search(ln)), None)
    if hit_idx is None:
        tail = lines[-min(len(lines), 15):]
        header = f"LOG_SLICE: {p.name} (no errors; showing last {len(tail)} lines)"
        return "\n".join([header, *tail][:40])

    start = max(0, hit_idx - window)
    end = min(len(lines), hit_idx + window + 1)
    header = f"LOG_SLICE: {p.name} (first error at line {hit_idx + 1}, window {start + 1}..{end})"
    body = [f"{i + 1}: {lines[i][:180]}" for i in range(start, end)]
    return "\n".join([header, *body][: max(2, min(max_output_lines, 40))])


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract compact +-15-line failure window from logs.")
    parser.add_argument("log_path", help="Path to log file")
    parser.add_argument("--window", type=int, default=15, help="Context lines before/after error")
    args = parser.parse_args()
    print(slice_log(args.log_path, window=args.window))


if __name__ == "__main__":
    main()
