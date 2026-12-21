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


def trace_shapes(img, text_boxes: list[tuple[float, float, float, float]], k: int = 6) -> list[tuple[float, str, tuple]]:
    """[(diện tích, phần tử SVG, (x0, y0, x1, y1))] các hình trong ảnh RGB (numpy), toạ độ theo điểm ảnh."""
    import cv2
    import numpy as np

    h, w = img.shape[:2]
    # Xoá chữ: tô khung chữ bằng màu trung vị của viền ngay quanh nó (inpaint kéo vệt tia trên nền nhiễu — p141).
    clean = img.copy()
    for x0, y0, x1, y1 in text_boxes:
        x0, y0, x1, y1 = max(int(x0) - 3, 0), max(int(y0) - 3, 0), min(int(x1) + 3, w), min(int(y1) + 3, h)
        if x1 <= x0 or y1 <= y0:
            continue
        ring = np.concatenate([img[max(y0 - 3, 0):y0, x0:x1].reshape(-1, 3), img[y1:y1 + 3, x0:x1].reshape(-1, 3),
                               img[y0:y1, max(x0 - 3, 0):x0].reshape(-1, 3), img[y0:y1, x1:x1 + 3].reshape(-1, 3)])
        if len(ring):
            clean[y0:y1, x0:x1] = np.median(ring, axis=0).astype(img.dtype)
    clean = cv2.medianBlur(clean, 5)  # nhiễu hạt, chấm bụi của bản scan
    sharp = cv2.GaussianBlur(clean, (5, 5), 0).astype(np.int16)
    # Khung nền nhạt gần màu giấy bị nhiễu làm vỡ vụn thành hình nêm (p141): màu khối lấy từ ảnh làm mịn mạnh;
    # nét viền mảnh (khung chỉ có viền, p445) lấy từ ảnh ít mịn để không bị xoá mất.
    smooth = cv2.bilateralFilter(cv2.GaussianBlur(clean, (0, 0), 2.5), 9, 30, 9).astype(np.int16)
    q = (smooth // 8).reshape(-1, 3)
    mode = int(np.bincount(q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]).argmax())
    bg = np.array([mode // 1024, (mode // 32) % 32, mode % 32]) * 8 + 4
    diff = np.abs(smooth - bg).sum(2)
    near = diff[diff < 40]  # độ lệch của nền quanh màu nền: ảnh nhiễu → ngưỡng cao hơn
    thr = max(18, 3 * float(near.std()) if near.size else 18)
    # viền xám nhạt của bản scan mờ chỉ lệch ~20 (p445): nhận khi là đoạn thẳng ngang/dọc dài, không phải đốm nhiễu
    weak = ((np.abs(sharp - bg).sum(2) > 18) & (diff <= thr)).astype(np.uint8)
    run = max(15, min(h, w) // 30)
    line = (cv2.morphologyEx(weak, cv2.MORPH_OPEN, np.ones((1, run), np.uint8))
            | cv2.morphologyEx(weak, cv2.MORPH_OPEN, np.ones((run, 1), np.uint8))).astype(bool)
    fg = (diff > thr) | line
    blur = np.where(line[..., None], sharp, smooth)
    blur8 = blur.astype(np.uint8)
    lab_img = cv2.cvtColor(blur8, cv2.COLOR_RGB2LAB)
    vals = lab_img[fg].reshape(-1, 3).astype(np.float32)
    shapes: list[tuple[float, str, tuple]] = []
    if len(vals) < 500:
        return shapes
    k = min(k, len(np.unique(vals, axis=0)))
    cv2.setRNGSeed(0)  # cùng ảnh → cùng kết quả
    _, lab, _ = cv2.kmeans(vals, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1), 3,
                           cv2.KMEANS_PP_CENTERS)
    labels = np.full((h, w), -1, np.int32)
    labels[fg] = lab.ravel()
    for ci in range(k):
        m = cv2.morphologyEx((labels == ci).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            a = cv2.contourArea(c)
            x, y, bw, bh = cv2.boundingRect(c)
            cm = np.zeros((h, w), np.uint8)
            cv2.drawContours(cm, [c], -1, 255, -1 if a >= 150 else 2)
            cm &= (labels == ci).astype(np.uint8) * 255
            if not cm.any():
                continue
            r, g, b = (int(v) for v in cv2.mean(blur8, mask=cm)[:3])
            color = f"#{r:02x}{g:02x}{b:02x}"
            if a < 150:
                if cv2.arcLength(c, False) > 40 and (r + g + b) / 3 < 200:  # nét mảnh: ngoặc, đường nối
                    ap = cv2.approxPolyDP(c, 1.5, False)
                    d = "M" + "L".join(f"{p[0][0]} {p[0][1]}" for p in ap)
                    shapes.append((a, f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5"/>',
                                   (x, y, x + bw, y + bh)))
                continue
            if a / (bw * bh) > 0.85:
                d = f"M{x} {y}h{bw}v{bh}h{-bw}Z"
            else:
                hull = cv2.contourArea(cv2.convexHull(c))
                if hull and a / hull < 0.6 and abs(np.array([r, g, b]) - bg).sum() < 2.5 * thr:
                    continue  # mảng loang nhạt, méo (nhiễu nền, bóng mờ) — không phải hình vẽ
                ap = cv2.approxPolyDP(c, 0.01 * cv2.arcLength(c, True), True)
                d = "M" + "L".join(f"{p[0][0]} {p[0][1]}" for p in ap) + "Z"
            shapes.append((a, f'<path d="{d}" fill="{color}"/>', (x, y, x + bw, y + bh)))
    shapes.sort(key=lambda s: -s[0])  # hình lớn (nền khung) vẽ trước
    return shapes


def _ink(img, bbox) -> tuple[str | None, bool]:
    """Màu chữ (None = đen/xám đậm) và chữ đậm hay không, đo trong khung chữ của ảnh gốc."""
    import numpy as np

    x0, y0, x1, y1 = (int(round(v)) for v in bbox)
    crop = img[max(y0, 0):y1, max(x0, 0):x1].reshape(-1, 3).astype(np.int16)
    if crop.size == 0:
        return None, False
    luma = crop.mean(1)
    dark = crop[luma < np.percentile(luma, 15) + 1]
    bg = np.median(luma)
    ink = (luma < bg - 0.45 * (bg - luma.min())).mean()
    r, g, b = (int(v) for v in dark.mean(0))
    colored = max(r, g, b) - min(r, g, b) > 60
    return (f"#{r:02x}{g:02x}{b:02x}" if colored else None), ink > 0.24


def cv_clone_svg(img, lines: list[dict], hide: list | None = None) -> str:
    """SVG của ảnh `img` (RGB numpy) với các dòng OCR `lines`: {"bbox": (x0, y0, x1, y1) theo điểm ảnh,
    "text": str, "low": bool (kém tin cậy), "bold": bool}. `hide`: khung chữ khác cần xoá khỏi ảnh (không vẽ)."""
    h, w = img.shape[:2]
    shapes = trace_shapes(img, [ln["bbox"] for ln in lines] + list(hide or []))
    marks, texts = [], []
    for ln in sorted(lines, key=lambda r: (round(r["bbox"][1] / 12), r["bbox"][0])):
        x0, y0, x1, y1 = ln["bbox"]
        hh, ww = y1 - y0, x1 - x0
        if ln.get("low"):
            marks.append(f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{ww:.0f}" height="{hh:.0f}" '
                         f'fill="{LOW_CONF_FILL}"/>')
        color, bold = _ink(img, ln["bbox"])
        attrs = (' font-weight="bold"' if bold or ln.get("bold") else "") + (f' fill="{color}"' if color else "")
        if hh > 2.5 * ww and len(ln["text"]) > 3:  # chữ dọc (nhãn cột "Initial cost of PPE"): đọc từ dưới lên
            fs = min(max(hh / (0.52 * len(ln["text"])), 0.55 * ww), 0.85 * ww)
            bx, by = x1 - 0.24 * ww, y1
            texts.append(f'<text x="{bx:.0f}" y="{by:.0f}" font-size="{fs:.1f}"{attrs} textLength="{hh:.0f}" '
                         f'lengthAdjust="spacingAndGlyphs" transform="rotate(-90 {bx:.0f} {by:.0f})">'
                         f'{_esc(ln["text"])}</text>')
            continue
        if len(ln["text"]) <= 2:  # số trong huy hiệu: đủ cao, không kéo giãn
            texts.append(f'<text x="{(x0 + x1) / 2:.0f}" y="{y1 - 0.05 * hh:.0f}" font-size="{1.05 * hh:.1f}"{attrs} '
                         f'text-anchor="middle">{_esc(ln["text"])}</text>')
            continue
        fs = min(max(ww / (0.52 * max(len(ln["text"]), 1)), 0.55 * hh), 0.85 * hh)
        texts.append(f'<text x="{x0:.0f}" y="{y1 - 0.24 * hh:.0f}" font-size="{fs:.1f}"{attrs} '
                     f'textLength="{ww:.0f}" lengthAdjust="spacingAndGlyphs">{_esc(ln["text"])}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" '
            f'style="background:#fff;max-width:{w}px" font-family="Arial, Helvetica, sans-serif">'
            + "".join(s[1] for s in shapes) + "".join(marks) + '<g fill="#111">' + "".join(texts) + "</g></svg>")


def _center_in(t, b) -> bool:
    cx, cy = (t[0] + t[2]) / 2, (t[1] + t[3]) / 2
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def diagram_region(img, lines: list[dict], shapes=None, min_boxes: int = 3, top: float = 0.12,
                   stop: list | None = None):
    """Vùng sơ đồ (x0, y0, x1, y1) nếu trang ảnh có >= `min_boxes` khung tô màu hẹp chứa chữ (ô của sơ đồ),
    không thì None. Khung rộng cả trang (đoạn văn tô nền, nền ví dụ) không tính là ô sơ đồ.
    `stop`: khung chữ tiêu đề trang (đã có trong Markdown); vùng không lan sang hình chứa chúng."""
    stop = stop or []
    h, w = img.shape[:2]
    if shapes is None:
        shapes = trace_shapes(img, [ln["bbox"] for ln in lines])
    boxes = []
    for a, _, b in shapes:
        bw, bh = b[2] - b[0], b[3] - b[1]
        if b[1] < top * h or not (0.1 * w <= bw < 0.45 * w) or bh > 0.3 * h or a < 0.7 * bw * bh:
            continue
        if any(_center_in(ln["bbox"], b) for ln in lines):
            boxes.append(b)
    if len(boxes) < min_boxes:
        return None
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    # mở rộng ra các hình lớn chạm vùng (khung bao quanh, mũi tên, nền ví dụ) hoặc xếp sát trên/dưới vùng
    # (các ô cùng cột của sơ đồ, p160), rồi chữ bên cạnh ô
    gap = 0.02 * h
    grown = True
    while grown:
        grown = False
        for a, _, b in shapes:
            if a < 0.001 * w * h or b[1] < top * h:
                continue
            if b[0] >= x0 and b[1] >= y0 and b[2] <= x1 and b[3] <= y1:
                continue
            if any(_center_in(t, b) for t in stop):
                continue
            x_ov = min(b[2], x1) - max(b[0], x0)
            # hình chỉ chạm mép vùng mà phần lớn nằm ngoài (bóng mờ, nhiễu ở cột ghi chú — p141) không kéo vùng ra
            wraps = b[0] <= x0 and b[2] >= x1
            touches = (x_ov >= 0.5 * (b[2] - b[0]) or wraps) and b[1] < y1 and b[3] > y0
            stacked = x_ov > 0.5 * min(b[2] - b[0], x1 - x0) and (0 <= b[1] - y1 <= gap or 0 <= y0 - b[3] <= gap)
            if touches or stacked:
                x0, y0, x1, y1 = min(x0, b[0]), min(y0, b[1]), max(x1, b[2]), max(y1, b[3])
                grown = True
    for ln in sorted(lines, key=lambda r: r["bbox"][0]):  # lời giải thích đặt cạnh ô (p869)
        t = ln["bbox"]
        if t[1] >= y0 - 2 and t[3] <= y1 + 2 and x1 - 2 <= t[0] < x1 + 0.2 * w and _center_y_overlaps(t, boxes):
            x1 = max(x1, t[2])
    # dòng chữ nối tiếp ngay dưới (đoạn giải thích dài hơn ô) và dòng bị mép vùng cắt ngang
    grown = True
    while grown:
        grown = False
        for ln in lines:
            t = ln["bbox"]
            lh = t[3] - t[1]
            inside = _mostly_in(t, (x0, y0, x1, y1))
            below = x0 <= t[0] < x1 and 0 <= t[1] - y1 <= 0.8 * lh and any(
                abs(o["bbox"][0] - t[0]) < lh and 0 <= t[1] - o["bbox"][3] <= 0.8 * lh for o in lines)
            if (inside or below) and (t[0] < x0 or t[1] < y0 or t[2] > x1 or t[3] > y1):
                x0, y0, x1, y1 = min(x0, t[0]), min(y0, t[1]), max(x1, t[2]), max(y1, t[3])
                grown = True
    return (max(0, x0 - 6), max(0, y0 - 6), min(w, x1 + 6), min(h, y1 + 6))


def _mostly_in(t, b, frac: float = 0.6) -> bool:
    ix = max(0.0, min(t[2], b[2]) - max(t[0], b[0]))
    iy = max(0.0, min(t[3], b[3]) - max(t[1], b[1]))
    return ix * iy >= frac * max((t[2] - t[0]) * (t[3] - t[1]), 1)


def _center_y_overlaps(t, boxes) -> bool:
    cy = (t[1] + t[3]) / 2
    return any(b[1] <= cy <= b[3] for b in boxes)


def clone_scan_page(img, lines: list[dict], min_boxes: int = 3, headings: set[str] | None = None) -> dict | None:
    """Clone sơ đồ trên một trang ảnh: {"html": svg, "region": (x0, y0, x1, y1), "text": [dòng]} hoặc None.
    `headings`: tiêu đề của trang (chữ thường, chỉ chữ+số) — giữ ở Markdown, không đưa vào sơ đồ."""
    import re

    def key(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())

    shapes = trace_shapes(img, [ln["bbox"] for ln in lines])
    h, w = img.shape[:2]
    cells = [b for a, _, b in shapes
             if 0.1 * w <= b[2] - b[0] < 0.45 * w and b[3] - b[1] <= 0.3 * h and a >= 0.7 * (b[2] - b[0]) * (b[3] - b[1])]
    # nhãn ô sơ đồ mà MinerU coi là tiêu đề ("#### 1 Operating") vẫn là chữ của sơ đồ, không phải tiêu đề trang
    heads = [ln for ln in lines if headings and key(ln["text"]) in headings
             and not any(_center_in(ln["bbox"], b) for b in cells)]
    lines = [ln for ln in lines if ln not in heads]
    region = diagram_region(img, lines, shapes, min_boxes, stop=[ln["bbox"] for ln in heads])
    if region is None:
        return None
    x0, y0, x1, y1 = (int(v) for v in region)
    for hd in heads:  # tiêu đề nằm ở mép trên vùng: cắt vùng xuống dưới tiêu đề
        t = hd["bbox"]
        if t[0] < x1 and t[2] > x0 and t[1] <= y0 + 0.5 * (t[3] - t[1]) and t[3] < y1:
            y0 = max(y0, int(t[3]) + 2)
    region = (x0, y0, x1, y1)
    crop = img[y0:y1, x0:x1].copy()
    inside = [dict(ln, bbox=(ln["bbox"][0] - x0, ln["bbox"][1] - y0, ln["bbox"][2] - x0, ln["bbox"][3] - y0))
              for ln in lines if _mostly_in(ln["bbox"], region)]
    hide = [(t[0] - x0, t[1] - y0, t[2] - x0, t[3] - y0) for t in (hd["bbox"] for hd in heads)]
    return {"html": cv_clone_svg(crop, inside, hide), "region": region, "text": [ln["text"] for ln in inside]}


def _esc(text: str) -> str:
    """Thoát HTML, và cả * _ để trình đọc Markdown không biến chữ trong SVG thành nghiêng/đậm."""
    return html.escape(text).replace("*", "&#42;").replace("_", "&#95;")
