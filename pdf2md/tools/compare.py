"""Giai đoạn 1 – So sánh engine trên bộ trang mẫu.

  python -m pdf2md.tools.compare \
      --run marker=/kaggle/input/p1-marker/output \
      --run mineru=/kaggle/input/p1-mineru/output \
      --run paddle=/kaggle/input/p1-paddle/output \
      --checklist samples/checklist.yaml --map samples/sample_map.json \
      --out comparison.md

Mỗi `--run` là `output_dir` của một lần chạy `python -m pdf2md ocr` (có `_work/`).
Đo: giây/trang, số tiêu đề theo cấp, số bảng HTML, số công thức, số hình; và nếu có
checklist thì chấm từng trang mẫu (chuỗi phải có, tiêu đề, số bảng, công thức).
Nếu có `samples/reference/p0057.md` (văn bản chuẩn, gõ tay) thì tính độ giống chữ.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
from pathlib import Path

import yaml

from ..batching import done_batch_dirs
from ..pages import split_pages


def _norm(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[#*_`>|$\\]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def page_stats(text: str) -> dict:
    heads = re.findall(r"^(#{1,6})\s+(.+)$", text, re.M)
    return {
        "chars": len(_norm(text)),
        "headings": [(len(h), t.strip()) for h, t in heads],
        "tables": len(re.findall(r"<table\b", text, re.I)) + len(re.findall(r"^\|?\s*:?-{3,}", text, re.M)),
        "formulas": len(re.findall(r"\$\$", text)) // 2 + len(re.findall(r"(?<!\$)\$[^$\n]+\$(?!\$)", text)),
        "images": len(re.findall(r"!\[[^\]]*\]\(", text)),
    }


def load_run(out_dir: Path, mapping: dict[str, int] | None) -> tuple[dict[int, str], dict]:
    work = out_dir / "_work"
    pages: dict[int, str] = {}
    for bdir in done_batch_dirs(work):
        for p in split_pages((bdir / "batch.md").read_text(encoding="utf-8")):
            idx = mapping.get(str(p.index), p.index) if mapping else p.index
            pages[idx] = pages.get(idx, "") + "\n" + p.text
    runs_file = work / "batch_runs.json"
    runs = json.loads(runs_file.read_text(encoding="utf-8")) if runs_file.exists() else []
    secs = sum(r.get("seconds", 0) for r in runs if r.get("status") == "done")
    n = sum(r.get("pages", 0) for r in runs if r.get("status") == "done")
    return pages, {"seconds": secs, "pages": n, "sec_per_page": secs / n if n else None}


def check_page(text: str, expect: dict) -> list[str]:
    """Trả danh sách lỗi (rỗng = đạt)."""
    errs = []
    st = page_stats(text)
    norm = _norm(text)
    for s in expect.get("contains", []):
        if _norm(s) not in norm:
            errs.append(f"thiếu chuỗi {s!r}")
    head_titles = [_norm(t) for _, t in st["headings"]]
    for h in expect.get("headings", []):
        if not any(_norm(h) in t for t in head_titles):
            errs.append(f"{h!r} không phải tiêu đề")
    for key in ("tables", "formulas", "images"):
        if key in expect and st[key] < int(expect[key]):
            errs.append(f"{key}: {st[key]} < {expect[key]}")
    return errs


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b), autojunk=False).ratio()


def compare(runs: dict[str, Path], checklist: Path | None, mapping: Path | None,
            reference_dir: Path | None) -> str:
    mp = json.loads(mapping.read_text(encoding="utf-8")) if mapping and mapping.exists() else None
    cl = yaml.safe_load(checklist.read_text(encoding="utf-8")) if checklist and checklist.exists() else {}
    items = (cl or {}).get("pages", [])
    lines = ["# So sánh engine (Giai đoạn 1)", "",
             "| Engine | Trang | Giây/trang | Tiêu đề (#/##/###) | Bảng | Công thức | Hình | Trang mẫu đạt | Độ giống chữ |",
             "|---|---|---|---|---|---|---|---|---|"]
    details = []
    for name, out_dir in runs.items():
        pages, timing = load_run(out_dir, mp)
        total = page_stats("\n".join(pages.values()))
        lv = [sum(1 for h, _ in total["headings"] if h == k) for k in (1, 2, 3)]
        passed, fails = 0, []
        for it in items:
            idx = int(it["page"]) - 1
            errs = check_page(pages.get(idx, ""), it.get("expect", {})) if idx in pages else ["không có trang"]
            if errs:
                fails.append(f"- p.{it['page']} ({it.get('kind', '')}): " + "; ".join(errs))
            else:
                passed += 1
        sims = []
        if reference_dir and reference_dir.exists():
            for ref in sorted(reference_dir.glob("p*.md")):
                idx = int(re.sub(r"\D", "", ref.stem)) - 1
                if idx in pages:
                    sims.append(similarity(pages[idx], ref.read_text(encoding="utf-8")))
        spp = f"{timing['sec_per_page']:.1f}" if timing["sec_per_page"] else "?"
        sim = f"{sum(sims) / len(sims):.3f} ({len(sims)} trang)" if sims else "–"
        chk = f"{passed}/{len(items)}" if items else "–"
        lines.append(f"| {name} | {len(pages)} | {spp} | {'/'.join(map(str, lv))} | {total['tables']} | "
                     f"{total['formulas']} | {total['images']} | {chk} | {sim} |")
        if fails:
            details += ["", f"## {name}: trang chưa đạt", *fails]
    return "\n".join(lines + details) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="pdf2md.tools.compare")
    ap.add_argument("--run", action="append", required=True, help="tên=thư_mục_output")
    ap.add_argument("--checklist", default="samples/checklist.yaml")
    ap.add_argument("--map", default=None, help="sample_map.json nếu chạy trên PDF mẫu")
    ap.add_argument("--reference", default="samples/reference")
    ap.add_argument("--out", default="comparison.md")
    a = ap.parse_args(argv)
    runs = dict(r.split("=", 1) for r in a.run)
    md = compare({k: Path(v) for k, v in runs.items()}, Path(a.checklist),
                 Path(a.map) if a.map else None, Path(a.reference))
    Path(a.out).write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
