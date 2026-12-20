"""Clone sơ đồ trong ẢNH (trang scan, không có lớp vector) thành SVG: dò hình bằng OpenCV + đặt chữ OCR.

Cách làm: xoá chữ khỏi ảnh (inpaint theo khung chữ OCR) → màu nền = màu phổ biến nhất → điểm khác màu nền
gom thành vài mức xám (k-means) → mỗi mức tìm đường viền: gần chữ nhật thì vẽ khung gọn, không thì đa giác
(mũi tên, chevron, lục giác); nét mảnh dài (ngoặc, đường nối) vẽ thành đường. Chữ đặt lại đúng toạ độ OCR.

Chữ trong SVG chỉ lấy từ OCR nên không có chữ bịa; độ đúng của chữ = độ đúng của OCR (dòng kém tin cậy được
tô nền vàng để người đọc soát).
"""
from __future__ import annotations

import html

LOW_CONF_FILL = "#fff3a0"


def trace_shapes(img, text_boxes: list[tuple[float, float, float, float]], k: int = 4) -> list[tuple[float, str]]:
    """[(diện tích, phần tử SVG)] các hình trong ảnh RGB (numpy), toạ độ theo điểm ảnh."""
    import cv2
    import numpy as np

    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    for x0, y0, x1, y1 in text_boxes:
        cv2.rectangle(mask, (int(x0), int(y0)), (int(x1), int(y1)), 255, -1)
    mask = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    clean = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA) if mask.any() else img
    blur = cv2.GaussianBlur(clean, (5, 5), 0).astype(np.int16)
    q = (blur // 8).reshape(-1, 3)
    mode = int(np.bincount(q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]).argmax())
    bg = np.array([mode // 1024, (mode // 32) % 32, mode % 32]) * 8 + 4
    fg = np.abs(blur - bg).sum(2) > 18
    gray = cv2.cvtColor(blur.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    vals = gray[fg].reshape(-1, 1).astype(np.float32)
    shapes: list[tuple[float, str]] = []
    if len(vals) < 500:
        return shapes
    k = min(k, len(np.unique(vals)))
    _, lab, cen = cv2.kmeans(vals, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1), 3,
                             cv2.KMEANS_PP_CENTERS)
    labels = np.full(gray.shape, -1, np.int32)
    labels[fg] = lab.ravel()
    for ci in range(k):
        m = cv2.morphologyEx((labels == ci).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        g = float(cen.ravel()[ci])
        v = int(255 * (0.5 + 0.5 * g / 255))
        color = f"#{v:02x}{v:02x}{v:02x}"
        for c in cnts:
            a = cv2.contourArea(c)
            x, y, bw, bh = cv2.boundingRect(c)
            if a < 150:
                if cv2.arcLength(c, False) > 40 and g < 200:  # nét mảnh: ngoặc, đường nối
                    ap = cv2.approxPolyDP(c, 1.5, False)
                    d = "M" + "L".join(f"{p[0][0]} {p[0][1]}" for p in ap)
                    shapes.append((a, f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5"/>'))
                continue
            if a / (bw * bh) > 0.85:
                d = f"M{x} {y}h{bw}v{bh}h{-bw}Z"
            else:
                ap = cv2.approxPolyDP(c, 0.01 * cv2.arcLength(c, True), True)
                d = "M" + "L".join(f"{p[0][0]} {p[0][1]}" for p in ap) + "Z"
            shapes.append((a, f'<path d="{d}" fill="{color}"/>'))
    shapes.sort(key=lambda s: -s[0])  # hình lớn (nền khung) vẽ trước
    return shapes


def cv_clone_svg(img, lines: list[dict]) -> str:
    """SVG của ảnh `img` (RGB numpy) với các dòng OCR `lines`: {"bbox": (x0, y0, x1, y1) theo điểm ảnh,
    "text": str, "low": bool (kém tin cậy), "bold": bool}."""
    h, w = img.shape[:2]
    shapes = trace_shapes(img, [ln["bbox"] for ln in lines])
    marks, texts = [], []
    for ln in sorted(lines, key=lambda r: (round(r["bbox"][1] / 12), r["bbox"][0])):
        x0, y0, x1, y1 = ln["bbox"]
        hh = y1 - y0
        if ln.get("low"):
            marks.append(f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{x1 - x0:.0f}" height="{hh:.0f}" '
                         f'fill="{LOW_CONF_FILL}"/>')
        bold = ' font-weight="bold"' if ln.get("bold") else ""
        texts.append(f'<text x="{x0:.0f}" y="{y1 - 0.22 * hh:.0f}" font-size="{0.75 * hh:.1f}"{bold} '
                     f'textLength="{x1 - x0:.0f}" lengthAdjust="spacing">{html.escape(ln["text"])}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" '
            f'style="background:#fff;max-width:{w}px" font-family="Arial, Helvetica, sans-serif">'
            + "".join(s for _, s in shapes) + "".join(marks) + '<g fill="#111">' + "".join(texts) + "</g></svg>")
