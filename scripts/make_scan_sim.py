"""Tạo PDF ảnh giả lập bản scan từ một PDF có lớp chữ: mỗi trang → ảnh xám, nghiêng, mờ, nhiễu, nền ngả,
nén JPEG, không còn lớp chữ. Dùng để thử đường OCR của pdf2md khi không có sẵn PDF scan thật.

    python scripts/make_scan_sim.py SRC.pdf OUT.pdf --pages 107,141,160 --native 437 --map OUT_map.json

Bản đầu (thử 2026-12-21) dùng tham số dưới đây — người dùng thấy ảnh "khê" (quá bẩn/xám, không giống scan thật).
KHÔNG commit PDF đầu ra hay PDF nguồn (tài liệu có bản quyền).
"""
import argparse
import json
import random

import cv2
import fitz
import numpy as np


def degrade(img: np.ndarray) -> np.ndarray:
    img = img.astype(np.float32)
    img = 255 - (255 - img) * random.uniform(0.75, 0.9)            # mực nhạt
    img = img * random.uniform(0.88, 0.95) + random.uniform(0, 8)  # nền giấy ngả xám
    h, w = img.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), random.uniform(-1.5, 1.5), 1.0)
    img = cv2.warpAffine(img, m, (w, h), borderValue=float(img[5, 5]))
    img = cv2.GaussianBlur(img, (3, 3), random.uniform(0.6, 1.0))
    img += np.random.normal(0, 7, img.shape)
    speck = np.random.rand(h, w) < 0.0008                           # chấm bụi
    img[speck] = np.random.uniform(40, 120, speck.sum())
    return np.clip(img, 0, 255).astype(np.uint8)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--pages", required=True, help="trang (từ 1), cách nhau dấu phẩy")
    ap.add_argument("--native", default="", help="trang giữ nguyên lớp chữ (thử định tuyến từng trang)")
    ap.add_argument("--map", help="ghi {chỉ số trang mới: trang gốc (từ 0)}")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--jpeg", type=int, default=55)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    random.seed(a.seed)
    np.random.seed(a.seed)
    pages = [int(p) for p in a.pages.split(",")]
    native = {int(p) for p in a.native.split(",") if p}
    src, out = fitz.open(a.src), fitz.open()
    for p in pages:
        pg = src[p - 1]
        if p in native:
            out.insert_pdf(src, from_page=p - 1, to_page=p - 1)
            continue
        pix = pg.get_pixmap(dpi=a.dpi, colorspace=fitz.csGRAY)
        img = degrade(np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w))
        _, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, a.jpeg])
        out.new_page(width=pg.rect.width, height=pg.rect.height).insert_image(pg.rect, stream=jpg.tobytes())
    out.save(a.out, deflate=True)
    if a.map:
        json.dump({str(i): p - 1 for i, p in enumerate(pages)}, open(a.map, "w"))


if __name__ == "__main__":
    main()
