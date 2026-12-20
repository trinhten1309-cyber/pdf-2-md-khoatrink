"""Vá dòng OCR bị sót trên trang ảnh (scan).

MinerU chỉ giữ chữ nằm trong khối bố cục nó nhận ra; dòng nằm ngoài khối (thường là dòng đầu của khung màu) bị
mất hẳn. Bước này OCR lại cả trang bằng RapidOCR (CPU), tìm dòng có trong ảnh mà không có trong Markdown của trang
rồi chèn lại ngay trước đoạn chứa dòng kế tiếp. Dòng chèn chỉ lấy từ OCR nên không có chữ bịa; dòng có điểm tin cậy
thấp được tô ==…== như các dòng OCR kém tin cậy khác.
"""
from __future__ import annotations

import re

_BADGE_GLUE = re.compile(r"^(#{1,6} )?(\d{1,2})(?=[A-Z][a-z]{2,})", re.M)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _present(n: str, page_norm: str) -> float:
    """Tỉ lệ cụm 6 ký tự của dòng `n` có trong chữ trang (1.0 = có đủ)."""
    if n in page_norm:
        return 1.0
    grams = {n[i:i + 6] for i in range(max(1, len(n) - 5))}
    return sum(g in page_norm for g in grams) / len(grams)


def _readable(text: str) -> bool:
    """RapidOCR hay dính chữ ("Accountedforinaccordance"): chỉ chèn dòng có khoảng trắng bình thường."""
    words = text.split()
    return len(words) >= 3 and max(len(w) for w in words) <= 16


def fill_page(md: str, lines: list[dict], min_chars: int = 12, low_below: float = 0.9) -> tuple[str, list[str]]:
    """Chèn các dòng OCR thiếu vào Markdown một trang.

    `lines`: dòng OCR theo thứ tự đọc, mỗi dòng {"text": str, "score": float}. Trả (Markdown mới, các dòng đã chèn).
    """
    page_norm = _norm(md)
    state = []  # (dòng, có trong trang?); dòng ngắn chỉ dùng làm mốc vị trí
    for ln in lines:
        n = _norm(ln["text"])
        if len(n) >= min_chars:
            state.append((ln, _present(n, page_norm) >= 0.5))
        elif len(n) >= 6 and n in page_norm:
            state.append((ln, True))
    paras = md.split("\n\n")
    before: dict[int, list[str]] = {}  # đoạn chèn riêng trước đoạn i
    lead: dict[int, str] = {}          # chữ nối vào đầu đoạn i (dòng thiếu là nửa đầu của câu)
    added: list[str] = []
    pending: list[str] = []
    for ln, ok in state:
        if not ok:
            if _readable(ln["text"]):
                t = ln["text"].strip()
                pending.append(f"=={t}==" if float(ln.get("score", 1)) < low_below else t)
            continue
        if pending:
            n = _norm(ln["text"])[:24]
            at = next((i for i, p in enumerate(paras) if n in _norm(p)), len(paras))
            text = " ".join(pending)
            k = _norm(paras[at]).find(n) if at < len(paras) else -1
            cont = ln["text"].lstrip()[:1].islower()  # dòng mốc viết thường = câu đang tiếp
            if cont and 0 <= k <= 2 and at not in lead and not paras[at].lstrip().startswith(("#", "<", "|", "!")):
                lead[at] = text
                if k:  # bỏ ký tự rác OCR trước mốc (vd "l the asset…")
                    paras[at] = re.sub(r"^\s*(?:[^A-Za-z0-9]*[A-Za-z0-9]){%d}\s*" % k, "", paras[at])
            else:
                before.setdefault(at, []).append(text)
            added += pending
            pending = []
    if pending:
        before.setdefault(len(paras), []).append(" ".join(pending))
        added += pending
    if not added:
        return md, []
    out: list[str] = []
    for i, p in enumerate(paras):
        out += before.get(i, [])
        out.append(lead[i] + " " + p.lstrip() if i in lead else p)
    out += before.get(len(paras), [])
    return "\n\n".join(out), added


def unglue_badges(md: str) -> str:
    """"1Operating" → "1 Operating": OCR dính số trong hình huy hiệu với chữ bên cạnh.
    Đoạn chỉ có một ký tự (OCR đọc biểu tượng thành "0", số trong vòng tròn) bị bỏ."""
    md = _BADGE_GLUE.sub(lambda m: (m.group(1) or "") + m.group(2) + " ", md)
    return re.sub(r"(?:^|\n\n)[^\s#<|]\s*(?=\n\n|$)", "", md)


_TOKEN = re.compile(r"[A-Za-z]{6,}")
_TAG = re.compile(r"(<[^>]*>)")


def bigrams(text: str) -> set[tuple[str, str]]:
    """Các cặp từ liền nhau (chữ thường) có dấu cách trong văn bản."""
    words = re.findall(r"[A-Za-z]+|[^\sA-Za-z]", text.lower())
    return {(a, b) for a, b in zip(words, words[1:]) if a.isalpha() and b.isalpha()}


def unglue_words(md: str, pairs: set[tuple[str, str]]) -> str:
    """"Performanceobligation" → "Performance obligation": chỉ tách khi cặp từ có dấu cách xuất hiện ở chỗ khác
    trong tài liệu, nên từ thật (vd "notwithstanding") không bao giờ bị tách."""

    def fix(m: re.Match) -> str:
        w = m.group(0)
        low = w.lower()
        for i in range(len(w) - 2, 1, -1):
            if (low[:i], low[i:]) in pairs:
                return w[:i] + " " + w[i:]
        return w

    out = []
    for line in md.split("\n"):
        if line.lstrip().startswith(("![", "<!--")):
            out.append(line)
            continue
        out.append("".join(p if _TAG.fullmatch(p) else _TOKEN.sub(fix, p) for p in _TAG.split(line)))
    return "\n".join(out)


class PageOCR:
    """OCR cả trang PDF bằng RapidOCR; trả dòng theo thứ tự đọc, bỏ dải header/footer."""

    def __init__(self, pdf, dpi: int = 200, band: tuple[float, float] = (0.08, 0.95)):
        import pypdfium2 as pdfium
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        self.doc = pdfium.PdfDocument(str(pdf))
        self.ocr = RapidOCR()
        self.scale = dpi / 72
        self.band = band

    def lines(self, index: int) -> list[dict]:
        import numpy as np

        img = np.array(self.doc[index].render(scale=self.scale).to_pil().convert("RGB"))
        h = img.shape[0]
        res, _ = self.ocr(img)
        out = []
        for box, text, score in res or []:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            if not (self.band[0] * h <= min(ys) and max(ys) <= self.band[1] * h):
                continue
            out.append({"text": text, "score": float(score), "y": min(ys), "x": min(xs),
                        "h": max(ys) - min(ys)})
        # thứ tự đọc: theo hàng (gom các dòng cao gần bằng nhau), rồi trái → phải
        out.sort(key=lambda r: (round(r["y"] / max(r["h"], 1)), r["x"]))
        return out
