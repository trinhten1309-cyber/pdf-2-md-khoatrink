"""Bước 3e – Hiển thị ảnh chụp theo cấu hình `photos`: describe | drop | base64 | keep."""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path


def details_block(image: str, label: str) -> str:
    """Ảnh gốc để đối chiếu (quyết định 3). Một dòng, không dòng trống."""
    return f'<details><summary>Ảnh gốc ({label})</summary><img src="{image}"></details>'


def image_link(fig_id: str, image: str) -> str:
    return f"![{fig_id}]({image})"


def render_photo(fig_id: str, image: str, description: str | None, page_label: str, mode: str,
                 output_dir: Path, keep_original: bool) -> str:
    if mode == "drop":
        return f"<!-- {fig_id}: ảnh chụp đã bỏ (photos: drop) -->"
    if mode == "keep" or (mode == "describe" and not description):
        return image_link(fig_id, image)
    if mode == "base64":
        path = output_dir / image
        mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<img alt="{fig_id}" src="data:{mime};base64,{data}">'
    # describe
    lines = [ln.strip() for ln in (description or "").strip().splitlines() if ln.strip()]
    out = [f"> [!info] Ảnh minh hoạ ({page_label})"] + [f"> {ln}" for ln in lines]
    block = "\n".join(out)
    if keep_original:
        block += "\n\n" + details_block(image, page_label)
    return block
