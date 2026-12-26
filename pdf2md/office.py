"""Bước 0 (nhánh không cần GPU) – DOCX/PPTX/XLSX/EPUB/HTML → Markdown.

- DOCX, EPUB: Pandoc (giữ ảnh nhúng bằng --extract-media, bảng phức tạp ra HTML).
  Không có Pandoc thì DOCX dùng MarkItDown.
- PPTX, XLSX, HTML: MarkItDown.

Kết quả được ghi theo đúng định dạng batch chung (engines/base.py), nên ảnh nhúng
cũng đi qua bước 3 như ảnh trong PDF.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .engines.base import Block, write_blocks

MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_IMG_RE = re.compile(r"<img\s[^>]*src=\"([^\"]+)\"[^>]*>")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}


def _pandoc(src: Path, media_dir: Path) -> str:
    r = subprocess.run(
        ["pandoc", str(src), "-t", "gfm", "--wrap=none",
         f"--extract-media={media_dir}"],
        capture_output=True, text=True, check=True)
    return r.stdout


def _markitdown(src: Path) -> str:
    from markitdown import MarkItDown  # type: ignore

    return MarkItDown().convert(str(src)).text_content


def convert_office(src: Path, batch_dir: Path) -> None:
    """Chuyển một file văn phòng thành một batch (trang 0) trong `batch_dir`."""
    ext = src.suffix.lower()
    batch_dir.mkdir(parents=True, exist_ok=True)
    images_dir = batch_dir / "images"
    images_dir.mkdir(exist_ok=True)
    media = batch_dir / "_media"
    if ext in (".docx", ".epub", ".odt") and shutil.which("pandoc"):
        md = _pandoc(src, media)
    else:
        md = _markitdown(src)

    blocks: list[Block] = []

    def take(path_str: str) -> str | None:
        p = Path(path_str)
        if not p.is_absolute():
            p = (Path.cwd() / p)
        if not (p.exists() and p.suffix.lower() in IMAGE_EXTS):
            return None
        name = f"img{len(blocks) + 1:03d}{p.suffix.lower()}"
        shutil.copy2(p, images_dir / name)
        blocks.append(Block(id=Path(name).stem, page=0, type="Picture", image_path=f"images/{name}"))
        return f"images/{name}"

    def md_sub(m: re.Match) -> str:
        new = take(m.group(2))
        return f"![{m.group(1)}]({new})" if new else m.group(0)

    def html_sub(m: re.Match) -> str:
        new = take(m.group(1))
        return f"\n\n![]({new})\n\n" if new else m.group(0)

    md = MD_IMG_RE.sub(md_sub, md)
    md = HTML_IMG_RE.sub(html_sub, md)
    if media.exists():
        shutil.rmtree(media)
    # Không chèn dấu trang: file Office không có số trang (split_pages gán trang -1)
    (batch_dir / "batch.md").write_text(md.strip() + "\n", encoding="utf-8")
    write_blocks(batch_dir, blocks)
    (batch_dir / "DONE").write_text("office\n", encoding="utf-8")
