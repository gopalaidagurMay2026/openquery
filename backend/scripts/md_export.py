#!/usr/bin/env python3
"""Export Markdown cleanly into HTML, DOCX, or PDF with <=40-line stdout."""

from __future__ import annotations

import argparse
import html
from pathlib import Path
import re
import xml.sax.saxutils as xml_esc
import zipfile


def md_to_html_string(md_text: str, title: str = "OpenQuery Export") -> str:
    body_lines = []
    in_code = False
    for raw in md_text.splitlines():
        if raw.strip().startswith("```"):
            body_lines.append("<pre><code>" if not in_code else "</code></pre>")
            in_code = not in_code
            continue
        if in_code:
            body_lines.append(html.escape(raw))
            continue
        s = raw.strip()
        if not s:
            continue
        if s.startswith("### "):
            body_lines.append(f"<h3>{html.escape(s[4:])}</h3>")
        elif s.startswith("## "):
            body_lines.append(f"<h2>{html.escape(s[3:])}</h2>")
        elif s.startswith("# "):
            body_lines.append(f"<h1>{html.escape(s[2:])}</h1>")
        elif s.startswith("- ") or s.startswith("* "):
            body_lines.append(f"<li>{html.escape(s[2:])}</li>")
        else:
            body_lines.append(f"<p>{html.escape(s)}</p>")

    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;line-height:1.5;}"
        "pre{background:#0f172a;color:#e2e8f0;padding:12px;border-radius:8px;overflow:auto;}</style>"
        f"</head><body>\n{chr(10).join(body_lines)}\n</body></html>\n"
    )


def export_docx(md_text: str, out_path: Path) -> None:
    paras = []
    for raw in md_text.splitlines():
        s = raw.rstrip()
        if not s:
            continue
        style = None
        if s.startswith("## "):
            style = "Heading2"
            s = s[3:]
        elif s.startswith("# "):
            style = "Heading1"
            s = s[2:]
        escaped = xml_esc.escape(s)
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        paras.append(f"<w:p>{ppr}<w:r><w:t xml:space=\"preserve\">{escaped}</w:t></w:r></w:p>")

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(paras)}<w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)


def export_pdf(md_text: str, out_path: Path) -> None:
    """Write a minimal valid multi-line PDF-1.4 document using stdlib only."""
    lines = [re.sub(r"[^\x20-\x7e]", " ", ln).strip() for ln in md_text.splitlines() if ln.strip()]
    if not lines:
        lines = ["OpenQuery Export"]

    ops = ["BT", "/F1 11 Tf", "50 760 Td", "14 TL"]
    for idx, ln in enumerate(lines[:50]):
        esc = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"({esc}) Tj" if idx == 0 else f"T* ({esc}) Tj")
    ops.append("ET")
    stream_bytes = "\n".join(ops).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
        + stream_bytes
        + b"\nendstream endobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(buf))


def export_markdown(input_md: str, fmt: str, out_path: str | None = None) -> dict:
    src = Path(input_md).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Markdown file not found: {input_md}")
    fmt_clean = fmt.lower().lstrip(".")
    if fmt_clean not in ("pdf", "docx", "html"):
        raise ValueError(f"Unsupported export format: {fmt}")

    target = Path(out_path).resolve() if out_path else src.with_suffix(f".{fmt_clean}")
    md_text = src.read_text(encoding="utf-8", errors="replace")
    if fmt_clean == "html":
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(md_to_html_string(md_text, title=src.stem), encoding="utf-8")
    elif fmt_clean == "docx":
        export_docx(md_text, target)
    else:
        export_pdf(md_text, target)

    return {"source_md": str(src), "output_path": str(target), "format": fmt_clean, "byte_size": target.stat().st_size}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Markdown to PDF, DOCX, or HTML.")
    parser.add_argument("input_md", help="Input .md file")
    parser.add_argument("--format", "-f", required=True, choices=["pdf", "docx", "html"])
    parser.add_argument("--out", default=None, help="Output file path")
    args = parser.parse_args()
    res = export_markdown(args.input_md, args.format, args.out)
    print(f"STATUS: OK\nFORMAT: {res['format']}\nOUTPUT: {res['output_path']} ({res['byte_size']} B)")


if __name__ == "__main__":
    main()
