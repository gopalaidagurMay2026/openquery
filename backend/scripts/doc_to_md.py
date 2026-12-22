#!/usr/bin/env python3
"""Convert PDF, DOCX, PPTX, XLSX/CSV, HTML, and images into sanitized Markdown with SHA-256 caching."""

from __future__ import annotations

import argparse
import csv
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from bs4 import BeautifulSoup  # noqa: E402
except ImportError:
    BeautifulSoup = None  # type: ignore
from PIL import Image  # noqa: E402

from app.services.memory_store import get_memory_store, sha256_file  # noqa: E402

CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_markdown_text(text: str) -> str:
    """Strip non-printable control chars (keep \\n and \\t) and validate UTF-8."""
    cleaned = CONTROL_CHAR_RE.sub("", text or "")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.encode("utf-8", errors="replace").decode("utf-8").strip() + "\n"


def _extract_pdf_text(path: Path) -> str:
    # 1. Try pdftotext or pypdf/fitz if installed
    if shutil.which("pdftotext"):
        proc = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout

    # 2. Pure-Python PDF stream & text-operator extractor (handles FlateDecode + plain text streams)
    raw = path.read_bytes()
    texts = []
    # Check compressed streams
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        chunk = m.group(1)
        for candidate in (chunk,):
            decoded = candidate
            try:
                decoded = zlib.decompress(candidate)
            except Exception:
                pass
            for tm in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*T[jJ]", decoded):
                s = tm.group(1).replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
                texts.append(s.decode("latin-1", errors="replace"))
            for arr in re.finditer(rb"\[(.*?)\]\s*TJ", decoded, re.S):
                parts = re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", arr.group(1))
                if parts:
                    texts.append("".join(p.decode("latin-1", errors="replace") for p in parts))

    if texts:
        return f"# {path.name}\n\n" + "\n".join(texts)

    # Fallback ASCII run scan for malformed/text-like PDFs
    printable = re.findall(rb"[A-Za-z0-9 ,.;:!?@#%^&*()_\-+=/\[\]{}'\"]{6,}", raw)
    filtered = [
        p.decode("latin-1", errors="ignore")
        for p in printable
        if not p.startswith((b"obj", b"endobj", b"xref", b"trailer", b"%PDF"))
    ]
    return f"# {path.name}\n\n" + "\n".join(filtered[:200])


def _extract_docx_text(path: Path) -> str:
    if not zipfile.is_zipfile(path):
        # Legacy binary .doc fallback
        raw = path.read_bytes().decode("latin-1", errors="ignore")
        return f"# {path.name}\n\n" + "\n".join(re.findall(r"[A-Za-z0-9 ,.;:!?()'\"/\-]{6,}", raw))

    lines = [f"# {path.name}", ""]
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return f"# {path.name}\n\n(Empty DOCX)"
        root = ET.fromstring(zf.read("word/document.xml"))
        for elem in root.iter():
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag == "p":
                pstyle = elem.find("./w:pPr/w:pStyle", ns)
                txt = "".join(t.text or "" for t in elem.findall(".//w:t", ns)).strip()
                if not txt:
                    continue
                val = pstyle.attrib.get(f"{{{ns['w']}}}val", "") if pstyle is not None else ""
                if "Heading1" in val:
                    lines.append(f"## {txt}")
                elif "Heading2" in val:
                    lines.append(f"### {txt}")
                else:
                    lines.append(txt)
                lines.append("")
    return "\n".join(lines)


def _extract_pptx_text(path: Path) -> str:
    if not zipfile.is_zipfile(path):
        raw = path.read_bytes().decode("latin-1", errors="ignore")
        return f"# {path.name}\n\n" + "\n".join(re.findall(r"[A-Za-z0-9 ,.;:!?()'\"/\-]{6,}", raw))

    lines = [f"# {path.name}", ""]
    with zipfile.ZipFile(path, "r") as zf:
        slides = sorted(n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))
        for idx, sname in enumerate(slides, start=1):
            root = ET.fromstring(zf.read(sname))
            slide_texts = [e.text.strip() for e in root.iter() if e.tag.endswith("}t") and e.text and e.text.strip()]
            lines.append(f"## Slide {idx}")
            for t in slide_texts:
                lines.append(f"- {t}")
            lines.append("")
    return "\n".join(lines)


def _extract_csv_text(path: Path) -> str:
    rows = list(csv.reader(path.read_text(encoding="utf-8", errors="replace").splitlines()))
    if not rows:
        return f"# {path.name}\n\n(Empty CSV)"
    lines = [f"# {path.name}", ""]
    header = rows[0]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("| " + " | ".join(["---"] * len(header)) + " |")
    for row in rows[1:200]:
        padded = row + [""] * max(0, len(header) - len(row))
        lines.append("| " + " | ".join(padded[: len(header)]) + " |")
    return "\n".join(lines)


def _extract_xlsx_text(path: Path) -> str:
    if not zipfile.is_zipfile(path):
        return f"# {path.name}\n\n(Unsupported binary spreadsheet)"
    lines = [f"# {path.name}", ""]
    with zipfile.ZipFile(path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot:
                shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
        sheets = sorted(n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        for idx, sh in enumerate(sheets, start=1):
            lines.append(f"## Sheet {idx}")
            root = ET.fromstring(zf.read(sh))
            table_rows = []
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                cells = []
                for c in row:
                    if not c.tag.endswith("}c"):
                        continue
                    ctype = c.attrib.get("t", "")
                    v_el = next((ch for ch in c if ch.tag.endswith("}v")), None)
                    val = v_el.text if (v_el is not None and v_el.text is not None) else ""
                    if ctype == "s" and val.isdigit() and int(val) < len(shared):
                        val = shared[int(val)]
                    cells.append(val)
                if cells:
                    table_rows.append(cells)
            if table_rows:
                w = max(len(r) for r in table_rows)
                hdr = table_rows[0] + [""] * (w - len(table_rows[0]))
                lines.append("| " + " | ".join(hdr) + " |")
                lines.append("| " + " | ".join(["---"] * w) + " |")
                for r in table_rows[1:150]:
                    p = r + [""] * (w - len(r))
                    lines.append("| " + " | ".join(p) + " |")
            lines.append("")
    return "\n".join(lines)


def _extract_html_text(path: Path) -> str:
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    lines = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre"]):
        txt = el.get_text(" ", strip=True)
        if not txt:
            continue
        if el.name == "h1":
            lines.append(f"# {txt}\n")
        elif el.name == "h2":
            lines.append(f"## {txt}\n")
        elif el.name in ("h3", "h4"):
            lines.append(f"### {txt}\n")
        elif el.name == "li":
            lines.append(f"- {txt}")
        elif el.name == "pre":
            lines.append(f"```\n{txt}\n```\n")
        else:
            lines.append(f"{txt}\n")
    return "\n".join(lines) or soup.get_text("\n", strip=True)


def _extract_image_text(path: Path) -> str:
    if shutil.which("tesseract"):
        proc = subprocess.run(["tesseract", str(path), "stdout"], capture_output=True, text=True, timeout=15)
        if proc.returncode == 0 and proc.stdout.strip():
            return f"# Image OCR: {path.name}\n\n{proc.stdout.strip()}"
    with Image.open(path) as img:
        return (
            f"# Image: {path.name}\n\n"
            f"- Format: {img.format}\n"
            f"- Dimensions: {img.width}x{img.height}\n"
            f"- Mode: {img.mode}\n"
            "- OCR: (install tesseract for text OCR)\n"
        )


def convert_to_markdown(
    input_path: str,
    workspace: str = "general",
    out_path: str | None = None,
    force: bool = False,
) -> dict:
    """Convert supported document/image into cached sanitized Markdown."""
    src = Path(input_path).resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    store = get_memory_store()
    if not force and out_path is None:
        cached = store.get_doc_cache(str(src))
        if cached and cached["status"] == "ACTIVE" and Path(cached["cached_md_path"]).exists():
            md_path = Path(cached["cached_md_path"])
            return {
                "source_path": str(src),
                "md_path": str(md_path),
                "sha256": cached["sha256_hash"],
                "cache_hit": True,
                "byte_size": md_path.stat().st_size,
                "preview": "\n".join(md_path.read_text(encoding="utf-8").splitlines()[:25]),
            }

    ext = src.suffix.lower()
    if ext == ".pdf":
        raw_md = _extract_pdf_text(src)
    elif ext in (".docx", ".doc"):
        raw_md = _extract_docx_text(src)
    elif ext in (".pptx", ".ppt"):
        raw_md = _extract_pptx_text(src)
    elif ext == ".csv":
        raw_md = _extract_csv_text(src)
    elif ext in (".xlsx", ".xls"):
        raw_md = _extract_xlsx_text(src)
    elif ext in (".html", ".htm"):
        raw_md = _extract_html_text(src)
    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        raw_md = _extract_image_text(src)
    else:
        raw_md = src.read_text(encoding="utf-8", errors="replace")

    clean_md = sanitize_markdown_text(raw_md)
    src_sha = sha256_file(src)
    target_md = (
        Path(out_path).resolve()
        if out_path
        else (store.doc_cache_dir / f"{src.stem}_{src_sha[:12]}.md")
    )
    target_md.parent.mkdir(parents=True, exist_ok=True)
    target_md.write_text(clean_md, encoding="utf-8")

    byte_size = target_md.stat().st_size
    store.upsert_doc_cache(str(src), src_sha, str(target_md), byte_size, workspace=workspace)
    store.run_lru_cleanup()

    return {
        "source_path": str(src),
        "md_path": str(target_md),
        "sha256": src_sha,
        "cache_hit": False,
        "byte_size": byte_size,
        "preview": "\n".join(clean_md.splitlines()[:25]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert docs/images to clean SHA-256 cached Markdown.")
    parser.add_argument("input", help="Input file path (.pdf, .docx, .pptx, .xlsx, .csv, .html, image)")
    parser.add_argument("--workspace", default="general", help="Workspace partition name")
    parser.add_argument("--out", default=None, help="Optional explicit output .md path")
    parser.add_argument("--force", action="store_true", help="Bypass doc_cache")
    args = parser.parse_args()

    res = convert_to_markdown(args.input, workspace=args.workspace, out_path=args.out, force=args.force)
    lines = [
        f"STATUS: OK ({'CACHE_HIT' if res['cache_hit'] else 'CONVERTED'})",
        f"SOURCE: {res['source_path']}",
        f"MARKDOWN: {res['md_path']} ({res['byte_size']} B, sha256={res['sha256'][:12]})",
        "--- PREVIEW ---",
    ]
    lines.extend(res["preview"].splitlines()[:30])
    print("\n".join(lines[:40]))


if __name__ == "__main__":
    main()
