"""Chấm độ trung thực của Markdown so với lớp chữ PDF (chỉ dùng được với PDF có sẵn chữ).

  python -m pdf2md.tools.fidelity --pdf sach.pdf --md output/sach.md [--out fidelity.md]

Với mỗi trang: tỉ lệ chữ/số của lớp chữ PDF có mặt trong Markdown ("độ phủ") và các con số có trong
Markdown nhưng KHÔNG có trong trang PDF (dấu hiệu OCR sai hoặc VLM bịa). Trang có độ phủ thấp hoặc có
số lạ được đưa lên đầu danh sách để soát tay.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from ..figures.convert import _tokens

_MARK_RE = re.compile(r'<div align="right"><sub>— (?:Trang [^(]*\()?PDF p\.(\d+)\)? —</sub></div>')
_ORIGINAL_RE = re.compile(r"> \[!quote\]- [^\n]*\n> !\[[^\n]*\n?")
_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def split_book(md: str) -> dict[int, str]:
    """Markdown của sách → {trang PDF từ 0: nội dung} theo dấu trang hiển thị."""
    md = _IMG_RE.sub(" ", _ORIGINAL_RE.sub("", md))
    md = re.sub(r"\$+([^$]*)\$+", r"\1", md)
    parts = _MARK_RE.split(md)
    return {int(parts[i]) - 1: parts[i + 1] for i in range(1, len(parts), 2)}


def page_texts(pdf: Path) -> list[str]:
    import pypdfium2 as pdfium  # type: ignore

    doc = pdfium.PdfDocument(str(pdf))
    return [doc[i].get_textpage().get_text_range() for i in range(len(doc))]


def score(pdf_pages: list[str], md_pages: dict[int, str]) -> list[dict]:
    rows = []
    for i, text in enumerate(pdf_pages):
        ref = _tokens(text)
        out = _tokens(md_pages.get(i, ""))
        # Số trang in ("130") có thể đã bị xoá cùng header: không tính là thiếu.
        ref = {t for t in ref if not re.fullmatch(r"\d{1,4}", t) or t in out}
        cov = len(ref & out) / len(ref) if ref else 1.0
        invented = sorted(t for t in out - ref if t[0].isdigit())
        rows.append({"page": i, "coverage": cov, "invented": invented, "words": len(ref)})
    return rows


def report(rows: list[dict], page_label=lambda i: str(i + 1)) -> str:
    total = sum(r["words"] for r in rows)
    covered = sum(r["coverage"] * r["words"] for r in rows)
    bad = sorted((r for r in rows if r["coverage"] < 0.9 or r["invented"]),
                 key=lambda r: (r["coverage"] - 0.05 * len(r["invented"])))
    lines = [f"# Độ trung thực so với lớp chữ PDF", "",
             f"- Độ phủ chữ toàn bộ: **{covered / total:.1%}** ({len(rows)} trang)" if total else "- Không có chữ",
             f"- Số con số không có trong PDF: **{sum(len(r['invented']) for r in rows)}**",
             f"- Trang cần soát (độ phủ < 90% hoặc có số lạ): **{len(bad)}**", "",
             "| Trang | Độ phủ | Số lạ |", "|---|---|---|"]
    for r in bad:
        lines.append(f"| {page_label(r['page'])} | {r['coverage']:.0%} | {', '.join(r['invented'][:8])} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="pdf2md.tools.fidelity")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--md", required=True)
    ap.add_argument("--map", help="sample_map.json: ghi số trang gốc thay cho số trang PDF mẫu")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    rows = score(page_texts(Path(a.pdf)), split_book(Path(a.md).read_text(encoding="utf-8")))
    label = lambda i: str(i + 1)  # noqa: E731
    if a.map:
        import json

        mp = json.loads(Path(a.map).read_text(encoding="utf-8"))
        label = lambda i: f"{i + 1} (gốc {mp.get(str(i), i) + 1})"  # noqa: E731
    text = report(rows, label)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
