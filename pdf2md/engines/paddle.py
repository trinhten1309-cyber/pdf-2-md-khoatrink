"""Engine PaddleOCR-VL (gói `paddleocr` 3.x, pipeline `PaddleOCRVL`).

Chạy trong tiến trình con (`python -m pdf2md.engines.paddle ...`) để
`CUDA_VISIBLE_DEVICES` có tác dụng và giải phóng VRAM khi batch xong.
Theo tài liệu PaddleOCR-VL, KHÔNG dùng backend vLLM trên T4 (đời 7.5).

Lưu ý: API của PaddleOCR-VL thay đổi nhanh giữa các bản. Adapter này viết phòng thủ
và cần được kiểm tra lại ở Giai đoạn 1 (notebooks/kaggle_phase1_engines.ipynb).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

from .base import PAGE_MARK, Block, Engine, EngineError, register, run_logged, write_blocks

BOX_RE = re.compile(r"img_in_([a-z_]+?)_box_(\d+)_(\d+)_(\d+)_(\d+)")
LABEL_MAP = {"image": "Picture", "chart": "Chart", "table": "Table", "seal": "Picture",
             "formula": "Equation", "figure": "Figure"}


@register("paddle")
class PaddleEngine(Engine):
    """Tuỳ chọn: init_kwargs (dict truyền vào PaddleOCRVL(...)), python (đường dẫn python)."""

    def run(self, pdf, first, last, out_dir, *, force_ocr, env, log_file):
        cmd = [self.options.get("python", sys.executable), "-m", "pdf2md.engines.paddle",
               "--pdf", str(pdf), "--first", str(first), "--last", str(last), "--out", str(out_dir),
               "--init-kwargs", json.dumps(self.options.get("init_kwargs", {}))]
        code = run_logged(cmd, log_file, env=env)
        if code != 0:
            raise EngineError(f"PaddleOCR-VL lỗi, exit code {code}. Xem log: {log_file}")


def _extract_pages(pdf: Path, first: int, last: int, dst: Path) -> None:
    from pypdf import PdfReader, PdfWriter

    reader, writer = PdfReader(str(pdf)), PdfWriter()
    for i in range(first, last + 1):
        writer.add_page(reader.pages[i])
    with open(dst, "wb") as f:
        writer.write(f)


def _worker(pdf: Path, first: int, last: int, out_dir: Path, init_kwargs: dict) -> None:
    from paddleocr import PaddleOCRVL  # type: ignore

    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    pipeline = PaddleOCRVL(**init_kwargs)
    parts: list[str] = []
    blocks: list[Block] = []
    with tempfile.TemporaryDirectory() as tmp:
        sub = Path(tmp) / "pages.pdf"
        _extract_pages(pdf, first, last, sub)
        for i, res in enumerate(pipeline.predict(str(sub))):
            page = first + i
            md_info = res.markdown
            text = md_info.get("markdown_texts", "") if isinstance(md_info, dict) else str(md_info)
            for rel, img in (md_info.get("markdown_images", {}) or {}).items():
                name = f"p{page:04d}_{Path(rel).name}"
                img.save(images_dir / name)
                text = text.replace(rel, f"images/{name}")
                m = BOX_RE.search(rel)
                label = LABEL_MAP.get(m.group(1), "Picture") if m else "Picture"
                bbox = [float(m.group(k)) for k in range(2, 6)] if m else None
                blocks.append(Block(id=Path(name).stem, page=page, type=label,
                                    image_path=f"images/{name}", bbox=bbox))
            parts.append(PAGE_MARK.format(page) + "\n\n" + text.strip())
    (out_dir / "batch.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    write_blocks(out_dir, blocks)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--first", type=int, required=True)
    ap.add_argument("--last", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--init-kwargs", default="{}")
    a = ap.parse_args(argv)
    _worker(Path(a.pdf), a.first, a.last, Path(a.out), json.loads(a.init_kwargs))


if __name__ == "__main__":
    main()
