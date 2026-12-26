from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pdf2md.engines.base import PAGE_MARK, Block, Engine, register, write_blocks  # noqa: E402


# ------------------------------------------------------------------ ảnh tổng hợp

def make_photo(path: Path, size=(320, 240), seed=0) -> Path:
    """Ảnh 'chụp': chuyển màu mượt + nhiễu, không có đường thẳng."""
    rng = np.random.default_rng(seed)
    h, w = size[1], size[0]
    y, x = np.mgrid[0:h, 0:w]
    img = np.stack([
        128 + 100 * np.sin(x / 23.0 + seed),
        128 + 100 * np.cos(y / 17.0),
        128 + 90 * np.sin((x + y) / 31.0),
    ], axis=-1)
    img += rng.normal(0, 18, img.shape)
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path)
    return path


def make_diagram(path: Path, size=(400, 260)) -> Path:
    """Sơ đồ: nền trắng, hộp chữ nhật nối mũi tên."""
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for i, x in enumerate((20, 150, 280)):
        d.rectangle([x, 100, x + 100, 160], outline="black", width=3)
        d.text((x + 10, 120), f"Step {i + 1}", fill="black")
        if i < 2:
            d.line([x + 100, 130, x + 130, 130], fill="black", width=3)
    im.save(path)
    return path


def make_table(path: Path, size=(400, 240)) -> Path:
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for r in range(0, 241, 40):
        d.line([0, min(r, 239), 399, min(r, 239)], fill="black", width=2)
    for c in range(0, 401, 100):
        d.line([min(c, 399), 0, min(c, 399), 239], fill="black", width=2)
    im.save(path)
    return path


# ------------------------------------------------------------------ PDF tổng hợp

def make_text_pdf(path: Path, n_pages=5) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(n_pages):
        y = 800
        for k in range(30):
            c.drawString(50, y, f"Auditing and assurance page {i + 1} line {k} materiality risk evidence")
            y -= 20
        c.showPage()
    c.save()
    return path


def make_scan_pdf(path: Path, tmp: Path, n_pages=3) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    img = make_photo(tmp / "scan.png")
    c = canvas.Canvas(str(path), pagesize=A4)
    for _ in range(n_pages):
        c.drawImage(str(img), 0, 0, width=A4[0], height=A4[1])
        c.showPage()
    c.save()
    return path


# ------------------------------------------------------------------ engine giả

@register("fake")
class FakeEngine(Engine):
    """Mỗi trang: header lặp, tiêu đề, chữ, 1 hình (lẻ: sơ đồ, chẵn: ảnh chụp), footer số trang.
    Số trang in: 2 trang đầu là i, ii; sau đó = trang PDF (từ 1) − 2."""

    calls: list = []

    def run(self, pdf, first, last, out_dir, *, force_ocr, env, log_file):
        FakeEngine.calls.append((first, last, (env or {}).get("CUDA_VISIBLE_DEVICES")))
        if self.options.get("fail_on") == first:
            raise RuntimeError("lỗi giả")
        (out_dir / "images").mkdir(parents=True, exist_ok=True)
        parts, blocks = [], []
        for p in range(first, last + 1):
            name = f"_page_{p}_Figure_0.png"
            if p % 2:
                make_diagram(out_dir / "images" / name)
            else:
                make_photo(out_dir / "images" / name, seed=p)
            blocks.append(Block(id=name[:-4], page=p, type="Figure", image_path=f"images/{name}",
                                words=12 if p % 2 else 0))
            parts.append(PAGE_MARK.format(p) + "\n\n"
                         f"AUDITING AND ASSURANCE | Chapter {p // 10 + 1}\n\n"
                         f"### Section {p + 1}\n\n"
                         f"Body text for page {p + 1} about audit infor-\nmation and evidence.\n\n"
                         f"![](images/{name})\n\n"
                         f"More text after the figure on page {p + 1}.\n\n"
                         f"{['i', 'ii'][p] if p < 2 else p + 1 - 2}")
        (out_dir / "batch.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
        write_blocks(out_dir, blocks)


@pytest.fixture(autouse=True)
def _reset_fake():
    FakeEngine.calls = []
    yield
