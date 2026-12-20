"""Làm sạch trang scan/ảnh trước OCR: render lại ~300 dpi, xoay thẳng, khử nhiễu, tăng tương phản.

Trang có lớp chữ giữ nguyên; trang cần OCR được thay bằng ảnh đã làm sạch, cùng kích thước trang (điểm),
nên số trang, toạ độ và các bước sau không đổi. Kết quả: `_work/scan_clean.pdf`, engine OCR đọc file này.
"""
from __future__ import annotations

import io
from pathlib import Path


def deskew_angle(gray, max_angle: float = 5.0) -> float:
    """Góc (độ) làm các dòng chữ nằm ngang nhất: tổng bình phương độ đậm theo hàng lớn nhất."""
    import cv2
    import numpy as np

    bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    k = 800 / max(bw.shape)
    small = cv2.resize(bw, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else bw
    h, w = small.shape

    def score(a: float) -> float:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1)
        rows = cv2.warpAffine(small, m, (w, h)).sum(1).astype(float)
        return float((rows ** 2).sum())

    coarse = max(np.arange(-max_angle, max_angle + 0.01, 0.5), key=score)
    return float(max(np.arange(coarse - 0.5, coarse + 0.51, 0.1), key=score))


def clean_image(img, deskew: bool = True, denoise: bool = True, contrast: bool = True):
    """Ảnh RGB (numpy) → ảnh RGB đã làm sạch; trả (ảnh, góc đã xoay)."""
    import cv2

    angle = 0.0
    if deskew:
        angle = deskew_angle(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY))
        if abs(angle) >= 0.2:
            h, w = img.shape[:2]
            m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
            img = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
        else:
            angle = 0.0
    if denoise:
        img = cv2.fastNlMeansDenoisingColored(img, None, 6, 6, 7, 21)
    if contrast:
        lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB)
        lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
        img = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    return img, angle


def prepare_scan_pdf(src: str | Path, ocr_pages: list[int], out: str | Path, dpi: int = 300,
                     deskew: bool = True, denoise: bool = True, contrast: bool = True) -> dict:
    """Ghi `out`: bản sao `src` với các trang `ocr_pages` (từ 0) thay bằng ảnh đã làm sạch."""
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image
    from pypdf import PdfReader, PdfWriter

    want = set(ocr_pages)
    doc = pdfium.PdfDocument(str(src))
    reader = PdfReader(str(src))
    writer = PdfWriter()
    angles: dict[int, float] = {}
    for i, page in enumerate(reader.pages):
        if i not in want:
            writer.add_page(page)
            continue
        pg = doc[i]
        w_pt, h_pt = pg.get_size()
        img = np.asarray(pg.render(scale=dpi / 72).to_pil().convert("RGB"))
        pg.close()
        img, angle = clean_image(img, deskew, denoise, contrast)
        angles[i] = round(angle, 1)
        buf = io.BytesIO()
        Image.fromarray(img).save(buf, "PDF", resolution=dpi)  # cùng kích thước trang (px / dpi × 72 điểm)
        added = writer.add_page(PdfReader(io.BytesIO(buf.getvalue())).pages[0])
        if abs(float(added.mediabox.width) - w_pt) > 0.5 or abs(float(added.mediabox.height) - h_pt) > 0.5:
            added.scale_to(w_pt, h_pt)  # pypdf 7: chỉ co được trang đã gắn vào writer
    doc.close()
    with open(out, "wb") as f:
        writer.write(f)
    return {"pages": len(want), "rotated": {p + 1: a for p, a in angles.items() if a}}
