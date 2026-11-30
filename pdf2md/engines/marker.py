"""Engine Marker 1.10.2 (chạy `marker_single`, không cần Docker).

Marker với `--paginate_output` chèn giữa các trang dòng `{63}------...` (48 dấu gạch).
Ảnh được đặt tên `_page_63_Figure_2.jpeg`. Adapter đổi về định dạng chung
(xem engines/base.py).
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from .base import PAGE_MARK, Block, Engine, EngineError, register, run_logged, write_blocks

IMAGE_EXTS = {".jpeg", ".jpg", ".png", ".gif", ".webp"}
SEP_RE = re.compile(r"^\{(\d+)\}-{10,}\s*$", re.M)
IMG_NAME_RE = re.compile(r"_page_(\d+)_([A-Za-z]+)_(\d+)\.\w+$")
MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")


def normalize_marker_markdown(md: str, first: int, last: int) -> tuple[str, int]:
    """Đổi dấu tách trang của Marker thành PAGE_MARK với số trang PDF tuyệt đối.

    Trả về (markdown, offset) với offset là số phải cộng vào page_id của Marker.
    Marker thường ghi số trang tuyệt đối; nếu thấy số nằm ngoài [first, last] nhưng
    vừa với [0, last-first] thì coi là số tương đối.
    """
    ids = [int(m.group(1)) for m in SEP_RE.finditer(md)]
    offset = 0
    n = last - first + 1
    if ids and first > 0 and min(ids) < first and max(ids) < n:
        offset = first
    md = SEP_RE.sub(lambda m: PAGE_MARK.format(int(m.group(1)) + offset), md)
    if not ids:  # không có dấu trang (ví dụ quên --paginate_output): coi cả batch là trang đầu
        md = PAGE_MARK.format(first) + "\n\n" + md
    return md.strip() + "\n", offset


def collect_marker_output(raw_dir: Path, out_dir: Path, first: int, last: int) -> None:
    """Đọc thư mục marker_single tạo ra và ghi định dạng chung vào out_dir."""
    md_files = sorted(raw_dir.rglob("*.md"))
    if not md_files:
        raise EngineError(f"Marker không tạo file .md nào trong {raw_dir}")
    md_path = md_files[0]
    content_dir = md_path.parent
    md, offset = normalize_marker_markdown(md_path.read_text(encoding="utf-8"), first, last)

    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    blocks: list[Block] = []
    for img in sorted(content_dir.iterdir()):
        if not (img.is_file() and img.suffix.lower() in IMAGE_EXTS):
            continue
        shutil.copy2(img, images_dir / img.name)
        m = IMG_NAME_RE.search(img.name)
        page, btype = (int(m.group(1)) + offset, m.group(2)) if m else (first, "Picture")
        blocks.append(Block(id=img.stem, page=page, type=btype, image_path=f"images/{img.name}"))

    names = {Path(b.image_path).name for b in blocks}

    def fix(m: re.Match) -> str:
        name = Path(m.group(2)).name
        return f"![{m.group(1)}](images/{name})" if name in names else m.group(0)

    md = MD_IMG_RE.sub(fix, md)
    (out_dir / "batch.md").write_text(md, encoding="utf-8")
    write_blocks(out_dir, blocks)
    meta = sorted(content_dir.glob("*_meta.json"))
    if meta:
        shutil.copy2(meta[0], out_dir / "engine_meta.json")


@register("marker")
class MarkerEngine(Engine):
    """Tuỳ chọn (config: engine_options): extra_args: list[str]."""

    def run(self, pdf, first, last, out_dir, *, force_ocr, env, log_file):
        with tempfile.TemporaryDirectory(prefix="marker_", dir=out_dir.parent) as tmp:
            tmp = Path(tmp)
            cfg_json = tmp / "marker_config.json"
            cfg_json.write_text(json.dumps({
                "paginate_output": True,
                "html_tables_in_markdown": True,   # bảng ra <table> (PLAN mục 1)
                # Giữ header/footer để pages.py đọc số trang in, rồi pages.py tự xoá
                "keep_pageheader_in_output": True,
                "keep_pagefooter_in_output": True,
            }), encoding="utf-8")
            raw = tmp / "raw"
            cmd = [
                "marker_single", str(pdf),
                "--output_dir", str(raw),
                "--output_format", "markdown",
                "--page_range", f"{first}-{last}",
                "--paginate_output",
                "--config_json", str(cfg_json),
            ]
            if force_ocr:
                cmd.append("--force_ocr")
            cmd += list(self.options.get("extra_args", []))
            code = run_logged(cmd, log_file, env=env)
            if code != 0:
                hint = " (bị kill: thiếu RAM → giảm pages_per_batch)" if code == -9 else ""
                raise EngineError(f"marker_single lỗi, exit code {code}{hint}. Xem log: {log_file}")
            collect_marker_output(raw, out_dir, first, last)
