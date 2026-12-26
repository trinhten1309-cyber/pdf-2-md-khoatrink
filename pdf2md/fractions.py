"""Phân số xếp chồng (tử trên, vạch ngang, mẫu dưới) mà engine trải thành một dòng.

Ví dụ SBR p385: PDF "($76m / 20 years x ⁶⁄₁₂)" → MinerU "x 612)" — đọc thành số 612. Lớp chữ PDF cho biết
tử và mẫu (hai số cỡ chữ nhỏ, cùng tâm ngang, sát nhau theo chiều dọc, có vạch kẻ ngang ở giữa); chỗ
tương ứng trong Markdown ("612", "75 90", "134.4 126") được viết lại thành "6/12", "75/90", "134.4/126".
"""
from __future__ import annotations

import re

_NUM = r"\$?[\d][\d,.]*%?"
_NUM_RE = re.compile(rf"{_NUM}")
# Phân số đứng sau phép nhân/chia hoặc mở ngoặc ("x 612", "× 112", "( 900,000 1,850,000").
_BEFORE = r"(?:[x×*/(]|\bof)\s*"


def page_fractions(page) -> list[tuple]:
    """Các cặp (tử, mẫu) trên một trang PyMuPDF; phân số biểu thức có thêm mẫu viết lại (xem _formula_fractions)."""
    spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
             if _NUM_RE.fullmatch(s["text"].strip())]
    if len(spans) < 2:
        return []
    bars = []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 0.8:
                bars.append((min(it[1].x, it[2].x), max(it[1].x, it[2].x), it[1].y))
            elif it[0] == "re" and it[1].height < 1.5:
                bars.append((it[1].x0, it[1].x1, (it[1].y0 + it[1].y1) / 2))
    out = []
    for a in spans:
        ax0, ay0, ax1, ay1 = a["bbox"]
        for c in spans:
            cx0, cy0, cx1, cy1 = c["bbox"]
            if c is a or abs((ax0 + ax1) / 2 - (cx0 + cx1) / 2) > 4 or not -2 < cy0 - ay1 < 4:
                continue
            mid_x = ((ax0 + ax1) / 2)
            if any(x0 - 1 <= mid_x <= x1 + 1 and ay1 - 3 <= y <= cy0 + 3 for x0, x1, y in bars):
                out.append((a["text"].strip(), c["text"].strip()))
    return out + _formula_fractions(page, bars)


_TERM = re.compile(r"[\d().,+\-%$ ]+")


def _formula_fractions(page, bars) -> list[tuple[str, str, str]]:
    """Phân số có mẫu là biểu thức, kèm số mũ ("1 / (1+0.08)^10", p697): gom các mẩu chữ số học nằm ngay trên
    và ngay dưới một vạch ngắn. Trả (tử, mẫu như engine trải ra "(1+0.08)10", mẫu viết lại "(1+0.08)^10")."""
    spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
             if s["text"].strip() and _TERM.fullmatch(s["text"].strip())]
    out = []
    for x0, x1, y in bars:
        if not 5 <= x1 - x0 <= 150:
            continue
        inside = [s for s in spans if s["bbox"][0] >= x0 - 3 and s["bbox"][2] <= x1 + 3]
        top = sorted((s for s in inside if y - 4 <= s["bbox"][3] <= y + 1.5), key=lambda s: s["bbox"][0])
        low = sorted((s for s in inside if y - 1 <= s["bbox"][1] <= y + 4), key=lambda s: s["bbox"][0])
        if not top or not low or (len(top) == 1 and len(low) == 1):  # 1 tử + 1 mẫu: phần trên đã bắt
            continue
        base = max(s["bbox"][1] for s in low)  # dòng chính của mẫu; mẩu nằm cao hơn là số mũ
        flat = "".join(s["text"].strip() for s in low)
        pretty = "".join(("^" if base - s["bbox"][1] > 1 else "") + s["text"].strip() for s in low)
        if len(top) > 2 or not (pretty != flat or re.search(r"\(\d[\d.,]*[+\-]", flat)):
            continue  # dòng cộng của bảng số (vạch kẻ dưới hàng) không phải phân số
        out.append(("".join(s["text"].strip() for s in top), flat, pretty))
    return out


def fix_fractions(md: str, fracs: list[tuple[str, str]]) -> str:
    """Viết lại "tử mẫu"/"tửmẫu" thành "tử/mẫu" ở phần chữ (không đụng SVG/HTML), mỗi phân số một lần."""
    for num, den, *pretty in fracs:
        n, d = (re.escape(x).replace(r"\$", r"\\?\$") for x in (num, den))
        pat = re.compile(rf"({_BEFORE})({n})[ \t]?({d})(?![\d,]|\.\d)")
        out = pretty[0] if pretty else None
        lines = md.split("\n")
        for i, line in enumerate(lines):
            if line.lstrip().startswith("<svg"):
                continue
            new = pat.sub(lambda m: f"{m.group(1)}{m.group(2)}/{out or m.group(3)}", line, count=1)
            if new != line:
                lines[i] = new
                break
        md = "\n".join(lines)
    return md
