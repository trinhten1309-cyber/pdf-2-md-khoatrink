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

    firsts: dict[str, set[str]] = {}
    for a, b in pairs:
        firsts.setdefault(a, set()).add(b)

    def seg(low: str, prev: str | None, memo: dict) -> list[str] | None:
        """Chia `low` thành các từ sao cho mỗi cặp liền nhau (kể cả với `prev`) đã gặp trong tài liệu."""
        if not low:
            return []
        key = (low, prev)
        if key not in memo:
            memo[key] = None
            for i in range(len(low) if prev is not None else len(low) - 2, 1, -1):
                w = low[:i]
                if prev is not None and w not in firsts.get(prev, ()):
                    continue
                if prev is None and w not in firsts:
                    continue
                rest = seg(low[i:], w, memo)
                if rest is not None:
                    memo[key] = [w] + rest
                    break
        return memo[key]

    def fix(m: re.Match) -> str:
        w = m.group(0)
        parts = seg(w.lower(), None, {})
        if not parts or len(parts) < 2:
            return w
        out, k = [], 0
        for p in parts:
            out.append(w[k:k + len(p)])
            k += len(p)
        return " ".join(out)

    out = []
    for line in md.split("\n"):
        if line.lstrip().startswith(("![", "<!--")):
            out.append(line)
            continue
        out.append("".join(p if _TAG.fullmatch(p) else _TOKEN.sub(fix, p) for p in _TAG.split(line)))
    return "\n".join(out)


class PageOCR:
    """OCR cả trang PDF bằng RapidOCR; trả dòng theo thứ tự đọc, dòng trong dải header/footer có "edge": True."""

    def __init__(self, pdf, dpi: int = 200, band: tuple[float, float] = (0.08, 0.95)):
        import pypdfium2 as pdfium
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        self.doc = pdfium.PdfDocument(str(pdf))
        self.ocr = RapidOCR()
        self.scale = dpi / 72
        self.band = band

    def image(self, index: int):
        import numpy as np

        return np.array(self.doc[index].render(scale=self.scale).to_pil().convert("RGB"))

    def lines(self, index: int, img=None) -> list[dict]:
        img = self.image(index) if img is None else img
        h = img.shape[0]
        res, _ = self.ocr(img)
        out = []
        for box, text, score in res or []:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            edge = not (self.band[0] * h <= min(ys) and max(ys) <= self.band[1] * h)
            out.append({"text": text, "score": float(score), "edge": edge, "y": min(ys), "x": min(xs),
                        "h": max(ys) - min(ys), "bbox": (min(xs), min(ys), max(xs), max(ys))})
        # thứ tự đọc: theo hàng (gom các dòng cao gần bằng nhau), rồi trái → phải
        out.sort(key=lambda r: (round(r["y"] / max(r["h"], 1)), r["x"]))
        return out


    def badge_digits(self, img, lines: list[dict], top: float = 0.12) -> list[dict]:
        """Số đứng một mình (trong huy hiệu tròn/lục giác) mà bước dò chữ bỏ qua: tìm cụm điểm mực nhỏ ngoài
        các dòng đã có, nhận dạng riêng từng cụm, chỉ giữ kết quả là số 1–2 chữ số."""
        import cv2
        import numpy as np

        h = img.shape[0]
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
        ink = ((gray < 150) | ((hsv[..., 1] > 90) & (hsv[..., 2] < 200))).astype(np.uint8)
        for ln in lines:
            x0, y0, x1, y1 = (int(v) for v in ln["bbox"])
            ink[max(0, y0 - 3):y1 + 3, max(0, x0 - 3):x1 + 3] = 0
        n, _, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        boxes, crops = [], []
        for i in range(1, n):
            x, y, w, bh, a = (int(v) for v in st[i])
            if not (12 <= bh <= 40 and 3 <= w <= 0.9 * bh and a >= 15 and y > top * h):
                continue
            c = img[max(0, y - 6):y + bh + 6, max(0, x - 6):x + w + 6]
            c = cv2.resize(c, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            crops.append(np.ascontiguousarray(cv2.copyMakeBorder(c, 0, 0, 24, 24, cv2.BORDER_REPLICATE)))
            boxes.append((x, y, x + w, y + bh))
        if not crops:
            return []
        rec = self.ocr.text_recognizer(crops)[0]
        out = []
        for b, (text, score) in zip(boxes, rec):
            text = text.strip()
            if re.fullmatch(r"\d{1,2}", text) and float(score) >= 0.2:
                out.append({"text": text, "score": float(score), "edge": False, "badge": True,
                            "y": b[1], "x": b[0], "h": b[3] - b[1], "bbox": b})
        return out


def snap_to_text(lines: list[dict], text: str, min_ratio: float = 0.75) -> None:
    """Thay chữ từng dòng RapidOCR (vị trí đúng, chữ hay dính/sai: "IAs12Income", "s50") bằng đoạn giống nhất
    trong chữ MinerU của trang (chữ tốt hơn) khi đủ giống. Sửa tại chỗ."""
    from difflib import SequenceMatcher

    text = re.sub(r"<!--.*?-->|<[^>]+>", " ", text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!$|])", r"\1", text)  # bỏ dấu thoát Markdown: \$50 → $50
    words = re.sub(r"(?m)^#+\s|==", " ", text).split()
    norms = [_norm(w) for w in words]
    edge = re.compile(r"^[(\[\"']+|[.,;:!?)\]\"']+$")
    known = {edge.sub("", w) for w in words}
    for ln in lines:
        target = _norm(ln["text"])
        if len(target) < 4:
            continue
        toks = [edge.sub("", t) for t in ln["text"].split()]
        if len(toks) >= 2 and all(t in known for t in toks if t):
            continue  # mọi từ (đúng hoa/thường) đã có trong chữ trang: dòng RapidOCR đã đúng
        need = min_ratio if len(target) >= 15 else 0.9  # nhãn ngắn: "Operating" không được thành "operations"
        best = (need, -1.0, None)
        n_guess = max(1, len(ln["text"].split()))
        for i in range(len(words)):
            j = i if norms[i] else i + 1  # cho phép mở đầu bằng dấu ("(*) Less …")
            if j >= len(words) or not norms[j] or not target.startswith(norms[j][:2]):
                continue
            for n in range(max(1, n_guess - 2), n_guess + 6):
                cand = "".join(norms[i:i + n])
                if len(cand) > len(target) * 1.4:
                    break
                if abs(len(cand) - len(target)) > max(2, 0.1 * len(target)):
                    continue  # không thay cả dòng bằng đoạn ngắn/dài hẳn ("Initial cost of PPE" → "initial cost of")
                r = SequenceMatcher(None, target, cand, autojunk=False).ratio()
                if r < best[0]:
                    continue
                raw = " ".join(words[i:i + n])
                tie = SequenceMatcher(None, ln["text"], raw, autojunk=False).ratio()
                if (r, tie) > best[:2]:
                    best = (r, tie, raw)
        if best[2]:
            ln["text"] = best[2]
