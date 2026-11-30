"""Giai đoạn 0 – Chọn và trích bộ trang mẫu.

  python -m pdf2md samples suggest  --pdf sach.pdf --out samples_suggest   # gợi ý trang
  python -m pdf2md samples extract  --pdf sach.pdf --pages 12,57,112 --out samples/sample.pdf

`suggest` dựng ảnh nhỏ từng trang (cần pypdfium2, có sẵn khi cài marker-pdf), tính
đặc trưng nhanh rồi gợi ý trang có khả năng là bảng / sơ đồ / ảnh chụp / chữ dày,
xuất `index.html` dạng lưới ảnh nhỏ để chọn bằng mắt.

`extract` ghép các trang đã chọn thành một PDF nhỏ + `sample_map.json`
(trang trong PDF mẫu → trang PDF gốc). PDF mẫu KHÔNG commit lên repo (.gitignore).
"""
from __future__ import annotations

import argparse
import html
import json
import random
from pathlib import Path

import numpy as np


def page_features(img: np.ndarray) -> dict:
    from ..figures.signals import _gray, _line_mask

    g = _gray(img)
    ink = g < 128
    min_len = max(15, int(min(g.shape) * 0.2))
    lines = _line_mask(g, min_len)
    spread = img.astype(np.int16).max(axis=2) - img.astype(np.int16).min(axis=2)
    gx = np.abs(np.diff(g, axis=1))
    mid = (g > 60) & (g < 200)  # vùng xám trung gian: ảnh chụp scan có nhiều
    return {
        "ink": float(ink.mean()),
        "lines": float(lines.mean()),
        "color": float((spread > 40).mean()),
        "midtone": float(mid.mean()),
        "texture": float((gx > 25).mean()),
    }


def render_pages(pdf: Path, out_dir: Path, scale: float = 0.35):
    import pypdfium2 as pdfium  # type: ignore

    doc = pdfium.PdfDocument(str(pdf))
    out_dir.mkdir(parents=True, exist_ok=True)
    for i in range(len(doc)):
        pil = doc[i].render(scale=scale).to_pil().convert("RGB")
        path = out_dir / f"p{i + 1:04d}.jpg"
        pil.save(path, quality=70)
        yield i, path, np.asarray(pil)


def suggest(pdf: Path, out: Path, per_kind: int = 12, seed: int = 0) -> Path:
    feats: dict[int, dict] = {}
    for i, _path, img in render_pages(pdf, out / "thumbs"):
        feats[i] = page_features(img)
        if (i + 1) % 100 == 0:
            print(f"  {i + 1} trang…", flush=True)
    idx = list(feats)

    def top(key, n=per_kind, exclude=()):
        return [i for i in sorted(idx, key=lambda i: key(feats[i]), reverse=True) if i not in exclude][:n]

    picks = {
        "bảng / khung kẻ (nhiều đường thẳng)": top(lambda f: f["lines"]),
        "ảnh chụp / ảnh màu (nhiều vùng xám, màu)": top(lambda f: f["midtone"] + f["color"]),
        "chữ dày (nhiều mực, ít đường kẻ)": top(lambda f: f["ink"] - 5 * f["lines"]),
        "sơ đồ (đường kẻ vừa phải, ít mực)": top(lambda f: f["lines"] - abs(f["ink"] - 0.05)),
    }
    rng = random.Random(seed)
    picks["ngẫu nhiên"] = sorted(rng.sample(idx, min(per_kind, len(idx))))
    (out / "features.json").write_text(json.dumps(feats, indent=1), encoding="utf-8")

    parts = ["<!doctype html><meta charset='utf-8'><title>Gợi ý trang mẫu</title>",
             "<style>body{font:14px system-ui;margin:16px}.g{display:flex;flex-wrap:wrap;gap:8px}"
             "figure{margin:0;width:160px}img{width:160px;border:1px solid #ccc}</style>",
             "<h1>Gợi ý trang mẫu</h1><p>Chọn ~30 trang có đủ: bảng, sơ đồ, công thức, khung Key term, "
             "ảnh chụp, chữ dày. Ghi số trang vào <code>samples/README.md</code>.</p>"]
    for title, pages in picks.items():
        parts.append(f"<h2>{html.escape(title)}</h2><div class='g'>")
        for i in pages:
            parts.append(f"<figure><a href='thumbs/p{i + 1:04d}.jpg'><img src='thumbs/p{i + 1:04d}.jpg'></a>"
                         f"<figcaption>PDF p.{i + 1}</figcaption></figure>")
        parts.append("</div>")
    index = out / "index.html"
    index.write_text("\n".join(parts), encoding="utf-8")
    return index


def extract(pdf: Path, pages: list[int], out: Path) -> Path:
    """Ghép các trang (từ 0) thành PDF mẫu; ghi sample_map.json cạnh file."""
    from pypdf import PdfReader, PdfWriter

    reader, writer = PdfReader(str(pdf)), PdfWriter()
    for p in pages:
        writer.add_page(reader.pages[p])
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        writer.write(f)
    mapping = {str(i): p for i, p in enumerate(pages)}  # trang mẫu (từ 0) → trang gốc (từ 0)
    out.with_name("sample_map.json").write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> None:
    from ..__main__ import parse_pages

    ap = argparse.ArgumentParser(prog="pdf2md samples")
    ap.add_argument("action", choices=["suggest", "extract"])
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", help="extract: trang PDF từ 1, vd '12,57,100-102'")
    ap.add_argument("--per-kind", type=int, default=12)
    a = ap.parse_args(argv)
    if a.action == "suggest":
        print(suggest(Path(a.pdf), Path(a.out), a.per_kind))
    else:
        pages = parse_pages(a.pages)
        if not pages:
            raise SystemExit("extract cần --pages")
        print(extract(Path(a.pdf), pages, Path(a.out)))


if __name__ == "__main__":
    main()
