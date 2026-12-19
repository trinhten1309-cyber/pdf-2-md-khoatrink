"""Engine MinerU 2.x, backend `pipeline` (chạy được trên T4, không cần vLLM).

Lệnh (MinerU 2.x, ghim `>=2.6,<3`): `mineru -p file.pdf -o out -b pipeline -m ocr|txt|auto -s START -e END`.
MinerU ghi `<stem>_content_list.json` với từng khối có `page_idx`; adapter dựng lại
Markdown từ file này để chèn được dấu trang.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from .base import PAGE_MARK, Block, Engine, EngineError, register, run_logged, write_blocks


def _page_offset(page_ids: list[int], first: int, last: int) -> int:
    if page_ids and first > 0 and min(page_ids) < first and max(page_ids) <= last - first:
        return first
    return 0


_CELL_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)


def table_is_empty(body: str) -> bool:
    """Lưới gần như rỗng (vd khung "Your Notes" kẻ dòng của slide): >= 4 ô nhưng <= 1 ô có chữ."""
    cells = [re.sub(r"<[^>]+>", "", c).strip() for c in _CELL_RE.findall(body)]
    return len(cells) >= 4 and len([c for c in cells if c]) <= 1


def clean_table_html(body: str) -> str:
    """Bỏ thuộc tính thừa rowspan=1/colspan=1 và mã thực thể dấu nháy (&#x27; làm lẫn số "27")."""
    body = re.sub(r'\s(?:rowspan|colspan)=(?:"1"|1)(?=[\s>])', "", body)
    for ent, ch in (("&#x27;", "'"), ("&#39;", "'"), ("&quot;", '"'), ("&#x2F;", "/")):
        body = body.replace(ent, ch)
    return body


def content_list_to_markdown(items: list[dict], first: int, last: int) -> tuple[str, list[Block]]:
    offset = _page_offset([int(it.get("page_idx", 0)) for it in items], first, last)
    parts: list[str] = []
    blocks: list[Block] = []
    current = None
    counters: dict[int, int] = {}
    for it in items:
        page = int(it.get("page_idx", 0)) + offset
        if page != current:
            parts.append(PAGE_MARK.format(page))
            current = page
        kind = it.get("type", "text")
        if kind in ("text", "header", "footer", "page_number", "aside_text", "page_footnote"):
            text = (it.get("text") or "").strip()
            if not text:
                continue
            level = it.get("text_level")
            parts.append(("#" * int(level) + " " + text) if level else text)
        elif kind == "list":
            parts.append("\n".join(str(x) for x in it.get("list_items", [])))
        elif kind == "code":
            parts.append("```\n" + (it.get("code_body") or "").strip() + "\n```")
        elif kind == "equation":
            parts.append((it.get("text") or "").strip())
        elif kind in ("image", "table", "chart"):
            caps = it.get(f"{kind}_caption") or it.get("image_caption") or []
            foot = it.get(f"{kind}_footnote") or it.get("image_footnote") or []
            body = (it.get("table_body") or "").strip() if kind == "table" else ""
            img = it.get("img_path")
            if caps:
                parts.append("\n".join(caps))
            if body and table_is_empty(body):
                continue  # khung ghi chú kẻ dòng, không phải bảng
            if body:
                parts.append(clean_table_html(body).replace("\n\n", "\n"))
            elif img:
                name = Path(img).name
                parts.append(f"![](images/{name})")
                counters[page] = counters.get(page, 0) + 1
                blocks.append(Block(id=Path(name).stem, page=page,
                                    type={"image": "Picture", "table": "Table", "chart": "Chart"}[kind],
                                    image_path=f"images/{name}", bbox=it.get("bbox")))
            if foot:
                parts.append("\n".join(foot))
    return "\n\n".join(p for p in parts if p) + "\n", blocks


@register("mineru")
class MinerUEngine(Engine):
    """Tuỳ chọn: backend (mặc định pipeline), lang (mặc định en), formula/table (mặc định true),
    extra_args. Với PDF có sẵn lớp chữ (slide) nên đặt formula: false: nhận dạng công thức bằng ảnh
    đọc sai số liệu và biến dòng chấm điền đáp án thành công thức rác."""

    def run(self, pdf, first, last, out_dir, *, force_ocr, env, log_file):
        with tempfile.TemporaryDirectory(prefix="mineru_", dir=out_dir.parent) as tmp:
            raw = Path(tmp)
            cmd = [
                "mineru", "-p", str(pdf), "-o", str(raw),
                "-b", self.options.get("backend", "pipeline"),
                "-m", "ocr" if force_ocr else "txt",
                "-s", str(first), "-e", str(last),
                "-l", self.options.get("lang", "en"),
                "-f", str(self.options.get("formula", True)).lower(),
                "-t", str(self.options.get("table", True)).lower(),
            ] + list(self.options.get("extra_args", []))
            code = run_logged(cmd, log_file, env=env)
            if code != 0:
                raise EngineError(f"mineru lỗi, exit code {code}. Xem log: {log_file}")
            lists = sorted(raw.rglob("*_content_list.json"))
            if not lists:
                raise EngineError(f"MinerU không tạo *_content_list.json trong {raw}")
            items = json.loads(lists[0].read_text(encoding="utf-8"))
            md, blocks = content_list_to_markdown(items, first, last)
            images_dir = out_dir / "images"
            images_dir.mkdir(parents=True, exist_ok=True)
            src_images = lists[0].parent / "images"
            for b in blocks:
                src = src_images / Path(b.image_path).name
                if src.exists():
                    shutil.copy2(src, images_dir / src.name)
            (out_dir / "batch.md").write_text(md, encoding="utf-8")
            write_blocks(out_dir, blocks)
