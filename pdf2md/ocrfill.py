"""Vá dòng OCR bị sót trên trang ảnh (scan).

MinerU chỉ giữ chữ nằm trong khối bố cục nó nhận ra; dòng nằm ngoài khối (thường là dòng đầu của khung màu) bị
mất hẳn. Bước này OCR lại cả trang bằng RapidOCR (CPU), tìm dòng có trong ảnh mà không có trong Markdown của trang
rồi chèn lại ngay trước đoạn chứa dòng kế tiếp. Dòng chèn chỉ lấy từ OCR nên không có chữ bịa; dòng có điểm tin cậy
thấp được tô ==…== như các dòng OCR kém tin cậy khác.
"""
from __future__ import annotations

import re
import unicodedata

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

    def put(chunks: list[str]) -> None:
        for t in chunks:  # nửa sau của câu đoạn trước (p160 "…of these costs" + "should be capitalized…")
            prev = out[-1].rstrip() if out else ""
            if (t.lstrip("=")[:1].islower() and prev and prev[-1] not in ".!?:;"
                    and not prev.lstrip().startswith(("#", "<", "|", "!", ">"))):
                out[-1] = prev + " " + t
            else:
                out.append(t)

    for i, p in enumerate(paras):
        put(before.get(i, []))
        out.append(lead[i] + " " + p.lstrip() if i in lead else p)
    put(before.get(len(paras), []))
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


def _edge_sig(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def settle_edges(cache: dict[str, list[dict]]) -> set[str]:
    """Dải mép trang chỉ là header/footer khi chữ ở đó lặp lại giữa các trang. Dòng ở mép DƯỚI không lặp (và
    không phải số trang) là nội dung sát mép (p160 "should be capitalized…"): bỏ cờ "edge". Trả tập chữ chạy ở
    mép TRÊN lặp trên nhiều trang ("Your Notes", tên chương) để xoá khỏi Markdown nếu engine đã chép vào."""
    from collections import Counter

    top: Counter = Counter()
    bottom: Counter = Counter()
    for lines in cache.values():
        h = max((ln["bbox"][3] for ln in lines), default=0)
        for ln in lines:
            if ln.get("edge") and (sig := _edge_sig(ln["text"])):
                (top if ln["bbox"][1] < h / 2 else bottom)[sig] += 1
    n = len(cache)
    for lines in cache.values():
        h = max((ln["bbox"][3] for ln in lines), default=0)
        for ln in lines:
            sig = _edge_sig(ln["text"])
            if not ln.get("edge") or ln["bbox"][1] < h / 2:
                continue
            if sig and bottom[sig] < 2 and len(ln["text"]) >= 12:
                ln["edge"] = False
            elif _same_row(ln, [o for o in lines if not o.get("edge")]):  # ô số của hàng bảng sát mép (p1206)
                ln["edge"] = False
    return {s for s, c in top.items() if c >= max(2, 0.3 * n) and len(s) >= 3}


def drop_running_heads(md: str, running: set[str], first: int = 3, max_words: int = 6) -> tuple[str, list[str]]:
    """Xoá dòng đầu trang mà engine chép từ header chạy (tiêu đề "#### Your Notes" ở lề)."""
    lines = md.split("\n")
    seen, dropped = 0, []
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or s.startswith("<!--"):
            continue
        seen += 1
        if seen > first:
            break
        text = re.sub(r"^#+\s*", "", s)
        if len(text.split()) <= max_words and _edge_sig(text) in running:
            dropped.append(s)
            lines[i] = ""
    return "\n".join(lines), dropped


def stacked_pairs(lines: list[dict]) -> set[tuple[str, str]]:
    """Cặp (từ cuối dòng trên, từ đầu dòng dưới) của hai dòng OCR xếp chồng sát nhau cùng cột (một ô bảng/khung
    viết hai dòng: "Stand-alone selling" / "price") — bằng chứng để tách "sellingprice"."""
    out = set()
    for a in lines:
        for b in lines:
            ta, tb = a["bbox"], b["bbox"]
            h = ta[3] - ta[1]
            ov = min(ta[2], tb[2]) - max(ta[0], tb[0])
            if b is a or not (-0.3 * h <= tb[1] - ta[3] <= 0.6 * h) or ov < 0.3 * min(ta[2] - ta[0], tb[2] - tb[0]):
                continue
            wa, wb = re.findall(r"[a-z]+", a["text"].lower()), re.findall(r"[a-z]+", b["text"].lower())
            if wa and wb:
                out.add((wa[-1], wb[0]))
    return out


_BLANK_CELL = re.compile(r"(<td[^>]*>)\s*([.*·…]{1,4})\s*(</td>)")


def fill_blank_cells(md: str) -> str:
    """Bảng "điền chỗ trống": OCR đọc dấu "…" thành ".", "..", "**". Trong bảng đã có ít nhất 2 ô "…"/"...",
    các ô chỉ gồm dấu chấm/sao được đưa về "…"."""
    def fix(m: re.Match) -> str:
        table = m.group(0)
        cells = _BLANK_CELL.findall(table)
        if sum(c[1] in ("…", "...") for c in cells) < 2:
            return table
        table = _BLANK_CELL.sub(lambda c: c.group(1) + "…" + c.group(3), table)
        rows = re.findall(r"<tr>.*?</tr>", table, re.S)
        data = [c for r in rows[1:] for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)[1:]]
        if data and all(c.strip() in ("", "…") for c in data):  # cả bảng là ô để điền: ô rỗng cũng là "…"
            for r in rows[1:]:
                first = re.match(r"<tr>\s*<td[^>]*>.*?</td>", r, re.S)
                if first:
                    rest = re.sub(r"(<td[^>]*>)\s*(</td>)", r"\1…\2", r[first.end():])
                    table = table.replace(r, r[:first.end()] + rest, 1)
        return table

    return re.sub(r"<table.*?</table>", fix, md, flags=re.S)


def drop_unconfirmed_low(md: str, lines: list[dict], counts: dict[str, int]) -> tuple[str, list[str]]:
    """Xoá đoạn engine đánh dấu kém tin cậy (`==…==`) khi không từ nào của nó có trong OCR phụ của trang lẫn chỗ
    khác trong sách — chữ rác đọc từ vệt mờ/dòng in đậm (p160 "==l alzabil==", dòng thật đã được chèn lại)."""
    seen = {w for ln in lines for w in re.findall(r"[a-z]+", ln["text"].lower())}
    dropped: list[str] = []

    def fix(m: re.Match) -> str:
        words = re.findall(r"[a-z]+", m.group(1).lower())
        if words and not any(w in seen or counts.get(w, 0) > 1 for w in words):
            dropped.append(m.group(0))
            return ""
        return m.group(0)

    out = re.sub(r" ?==([^=\n]+)==", fix, md)
    return out, dropped


def mark_bullets(img, lines: list[dict]) -> None:
    """Đánh dấu "bullet": True cho dòng có chấm tròn nhỏ ngay bên trái (dấu "•" mà OCR không đọc)."""
    import cv2
    import numpy as np

    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    for ln in lines:
        x0, y0, x1, y1 = (int(v) for v in ln["bbox"])
        h = y1 - y0
        left = max(0, x0 - 3 * h)
        area = gray[y0:y1, left:max(left, x0 - 2)]
        if area.size == 0 or h < 8:
            continue
        n, _, st, _ = cv2.connectedComponentsWithStats((area < 140).astype(np.uint8))
        comps = [s for s in st[1:] if s[4] >= 4]
        if not comps:
            continue
        x, y, w, hh, a = max(comps, key=lambda s: s[0] + s[2])  # cụm sát chữ nhất
        cy = (y + hh / 2) / h
        if 3 <= w <= 0.45 * h and 3 <= hh <= 0.45 * h and 0.6 <= w / hh <= 1.6 and a >= 0.5 * w * hh \
                and 0.25 <= cy <= 0.75 and area.shape[1] - (x + w) <= 2 * h:
            ln["bullet"] = True


def split_bullets(md: str, lines: list[dict]) -> str:
    """Đoạn mà engine gộp các ý gạch đầu dòng thành một (p1058): tách lại thành danh sách "- …" theo các dòng
    OCR có chấm đầu dòng. Cần ít nhất 2 ý khớp trong cùng một đoạn."""
    keys = [_norm(ln["text"])[:14] for ln in lines if ln.get("bullet")]
    keys = [k for k in keys if len(k) >= 6]
    if len(keys) < 2:
        return md
    out = []
    for para in md.split("\n\n"):
        s = para.strip()
        if not s or s.startswith(("#", "<", "|", "!", ">", "-", "*")) or "\n" in s:
            out.append(para)
            continue
        words = s.split(" ")
        tails = ["".join(_norm(w) for w in words[i:i + 8]) for i in range(len(words))]
        cuts, start = [], 0
        for k in keys:
            i = next((i for i in range(start, len(words)) if tails[i].startswith(k)), None)
            if i is not None:
                cuts.append(i)
                start = i + 1
        if len(cuts) < 2:
            out.append(para)
            continue
        parts = [" ".join(words[:cuts[0]])] if cuts[0] else []
        items = [" ".join(words[a:b]) for a, b in zip(cuts, cuts[1:] + [len(words)])]
        out.append("\n\n".join(parts + ["\n".join(f"- {t}" for t in items)]))
    return "\n\n".join(out)


def _same_row(ln: dict, others: list[dict]) -> bool:
    cy, hh = (ln["bbox"][1] + ln["bbox"][3]) / 2, ln["bbox"][3] - ln["bbox"][1]
    return any(abs((o["bbox"][1] + o["bbox"][3]) / 2 - cy) < 0.5 * hh for o in others)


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
        mark_bullets(img, out)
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
            text = unicodedata.normalize("NFKC", text).strip()
            if re.fullmatch(r"[0-9]{1,2}", text) and float(score) >= 0.2:
                out.append({"text": text, "score": float(score), "edge": False, "badge": True,
                            "y": b[1], "x": b[0], "h": b[3] - b[1], "bbox": b})
        return out


def snap_to_text(lines: list[dict], text: str, min_ratio: float = 0.75) -> None:
    """Thay chữ từng dòng RapidOCR (vị trí đúng, chữ hay dính/sai: "IAs12Income", "s50") bằng đoạn giống nhất
    trong chữ MinerU của trang (chữ tốt hơn) khi đủ giống. Sửa tại chỗ."""
    from difflib import SequenceMatcher

    text = re.sub(r"<!--.*?-->|<[^>]+>", " ", text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!$|])", r"\1", text)  # bỏ dấu thoát Markdown: \$50 → $50
    # chữ engine kém tin cậy (==…==) không dùng để thay ("orrebate (*)" không thành "rebat")
    text = re.sub(r"==[^=\n]+==", " \x00 ", text)
    words = re.sub(r"(?m)^#+\s|==", " ", text).split()
    norms = [_norm(w) for w in words]
    edge = re.compile(r"^[(\[\"']+|[.,;:!?)\]\"']+$")
    known = {edge.sub("", w) for w in words}
    known_low = {w.lower() for w in known}
    for ln in lines:
        target = _norm(ln["text"])
        if len(target) < 4:
            continue
        toks = [edge.sub("", t) for t in ln["text"].split()]
        if len(toks) >= 2 and all(t in known for t in toks if t):
            continue  # mọi từ (đúng hoa/thường) đã có trong chữ trang: dòng RapidOCR đã đúng
        # từ OCR đã gặp trong trang phải còn trong đoạn thay ("… orrebate (*)" không thành "… rebat" mất "(*)")
        keep = {t.lower() for t in toks if t and t.lower() in known_low}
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
                if "\x00" in raw or not keep <= {edge.sub("", w).lower() for w in words[i:i + n]}:
                    continue
                tie = SequenceMatcher(None, ln["text"], raw, autojunk=False).ratio()
                if (r, tie) > best[:2]:
                    best = (r, tie, raw)
        if best[2]:
            ln["text"] = best[2]


_NUM = re.compile(r"\d[\d,.]*")


def _cells(table_html: str) -> list[str]:
    return [re.sub(r"<[^>]+>", " ", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", table_html, re.S)]


def grid_from_lines(lines: list[dict]) -> list[list[str]]:
    """Dựng lưới bảng từ vị trí các dòng OCR: cột = các dải x không chồng nhau, hàng = các dòng cùng độ cao."""
    if not lines:
        return []
    spans = sorted((ln["bbox"][0], ln["bbox"][2]) for ln in lines)
    cols: list[list[float]] = []
    for a, b in spans:
        if cols and a <= cols[-1][1] + 4:
            cols[-1][1] = max(cols[-1][1], b)
        else:
            cols.append([a, b])
    rows: list[list[dict]] = []
    for ln in sorted(lines, key=lambda r: (r["bbox"][1] + r["bbox"][3]) / 2):
        cy = (ln["bbox"][1] + ln["bbox"][3]) / 2
        hh = ln["bbox"][3] - ln["bbox"][1]
        if rows:
            last = rows[-1]
            ly = sum((r["bbox"][1] + r["bbox"][3]) / 2 for r in last) / len(last)
            if abs(cy - ly) < 0.5 * hh:
                last.append(ln)
                continue
        rows.append([ln])
    grid = []
    for row in rows:
        cells = [""] * len(cols)
        for ln in sorted(row, key=lambda r: r["bbox"][0]):
            cx = (ln["bbox"][0] + ln["bbox"][2]) / 2
            k = next(i for i, c in enumerate(cols) if c[0] - 5 <= cx <= c[1] + 5) if any(
                c[0] - 5 <= cx <= c[1] + 5 for c in cols) else 0
            cells[k] = (cells[k] + " " + ln["text"]).strip()
        grid.append(cells)
    return grid


def _rows(lines: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for ln in sorted(lines, key=lambda r: (r["bbox"][1] + r["bbox"][3]) / 2):
        cy = (ln["bbox"][1] + ln["bbox"][3]) / 2
        hh = ln["bbox"][3] - ln["bbox"][1]
        if rows:
            last = rows[-1]
            ly = sum((r["bbox"][1] + r["bbox"][3]) / 2 for r in last) / len(last)
            if abs(cy - ly) < 0.5 * hh:
                last.append(ln)
                continue
        rows.append([ln])
    return [sorted(r, key=lambda x: x["bbox"][0]) for r in rows]


def _is_num(text: str) -> bool:
    return bool(re.fullmatch(r"[($]?-?\d[\d,.]*%?\)?|[-–—]", text.strip()))


def table_from_lines(lines: list[dict], top: float = 0.12, min_numeric_rows: int = 3) -> str | None:
    """Bảng số liệu trên trang ảnh mà engine trải thành dòng chữ: tìm dãy hàng liền nhau, mỗi hàng có >= 2 ô cách xa
    nhau và nhiều hàng có ô số; dựng bảng HTML theo cột (dải x) và hàng (độ cao) của dòng OCR."""
    body = [ln for ln in lines if not ln.get("edge")]
    if not body:
        return None
    page_h = max(ln["bbox"][3] for ln in body)
    rows = [r for r in _rows(body) if r[0]["bbox"][1] >= top * page_h]

    def split(row: list[dict]) -> bool:
        hh = max(x["bbox"][3] - x["bbox"][1] for x in row)
        return len(row) >= 2 and any(b["bbox"][0] - a["bbox"][2] > 1.5 * hh for a, b in zip(row, row[1:]))

    best: list[list[dict]] = []
    run: list[list[dict]] = []
    def lone(row: list[dict], ref: dict) -> bool:
        return len(row) == 1 and not _is_num(row[0]["text"]) and abs(row[0]["bbox"][0] - ref["bbox"][0]) < 20

    def label_row(i: int) -> bool:
        """Nhãn đứng một mình ("Non-current assets", "Satisfied by") theo sau (tối đa 2 nhãn nữa) là hàng có số."""
        if len(rows[i]) != 1:
            return False
        j = i + 1
        while j < len(rows) and j <= i + (2 if run else 0) and lone(rows[j], rows[i][0]):
            j += 1
        return (j < len(rows) and split(rows[j]) and lone(rows[i], run[0][0] if run else rows[j][0])
                and rows[i][0]["bbox"][2] < min(x["bbox"][0] for x in rows[j][1:]))  # nằm gọn trong cột nhãn

    def subtotal(row: list[dict]) -> bool:
        """Số đứng một mình thẳng cột số của bảng (dòng cộng "388", p1039)."""
        return len(row) == 1 and bool(run) and _is_num(row[0]["text"]) and any(
            _is_num(x["text"]) and abs(x["bbox"][2] - row[0]["bbox"][2]) < 25 for r in run for x in r[1:])

    for i, row in enumerate(rows):
        if split(row) or label_row(i) or subtotal(row):
            run.append(row)
        else:
            if sum(any(_is_num(x["text"]) for x in r) for r in run) > sum(any(_is_num(x["text"]) for x in r) for r in best):
                best = run
            run = []
    if sum(any(_is_num(x["text"]) for x in r) for r in run) > sum(any(_is_num(x["text"]) for x in r) for r in best):
        best = run
    if sum(any(_is_num(x["text"]) for x in r) for r in best) < min_numeric_rows:
        return None
    flat = [x for r in best for x in r]
    spans = sorted((x["bbox"][0], x["bbox"][2]) for x in flat)
    cols: list[list[float]] = []
    for a, b in spans:
        if cols and a <= cols[-1][1] + 6:
            cols[-1][1] = max(cols[-1][1], b)
        else:
            cols.append([a, b])
    if len(cols) < 2:
        return None
    k = rows.index(best[0])
    if k and all(len(x["text"]) <= 6 and any(c[0] - 6 <= x["bbox"][0] and x["bbox"][2] <= c[1] + 6 for c in cols)
                 for x in rows[k - 1]):
        best = [rows[k - 1]] + best  # hàng đơn vị ("$m") ngay trên bảng
    import html as _html

    out = []
    for row in best:
        cells = [""] * len(cols)
        for x in row:
            cx = (x["bbox"][0] + x["bbox"][2]) / 2
            k = min(range(len(cols)), key=lambda i: 0 if cols[i][0] <= cx <= cols[i][1] else
                    min(abs(cx - cols[i][0]), abs(cx - cols[i][1])))
            cells[k] = (cells[k] + " " + x["text"]).strip()
        out.append("<tr>" + "".join(f"<td>{_html.escape(c)}</td>" for c in cells) + "</tr>")
    return "<table>" + "".join(out) + "</table>"


def word_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for w in re.findall(r"[a-z]+", text.lower()):
        counts[w] = counts.get(w, 0) + 1
    return counts


def _respace(word: str, sizes: list[int]) -> str:
    """Chèn dấu cách vào `word` theo độ dài từng mảnh, giữ nguyên hoa/thường của chữ gốc."""
    out, pos = [], 0
    for n in sizes:
        out.append(word[pos:pos + n])
        pos += n
    return " ".join(out)


def repair_words(md: str, lines: list[dict], counts: dict[str, int],
                 min_similarity: float = 0.6) -> tuple[str, list[tuple[str, str]]]:
    """Sửa từ MinerU đọc sai bằng dòng OCR phụ cùng chỗ: chỉ thay một đoạn khi mọi từ chữ của MinerU trong đoạn đó
    không gặp ở đâu khác trong sách (lỗi đọc: "sel", "syradeiscuntb") còn từ của OCR phụ thì đã gặp. Trả
    (Markdown mới, [(cũ, mới)])."""
    from difflib import SequenceMatcher

    ocr_words: list[str] = []
    starts = {0}  # chỉ số từ bắt đầu một dòng OCR
    for ln in lines:
        ocr_words += ln["text"].split()
        starts.add(len(ocr_words))
    ocr_low = [_norm(w) for w in ocr_words]

    def known(w: str) -> bool:
        return all(counts.get(p, 0) >= 1 for p in re.findall(r"[a-z]+", w.lower()))

    def odd(w: str) -> bool:
        parts = re.findall(r"[a-z]+", w.lower())
        return bool(parts) and all(counts.get(p, 0) <= 1 for p in parts)

    fixes: list[tuple[str, str]] = []
    out = []
    for para in md.split("\n\n"):
        s = para.strip()
        if not s or s.startswith(("#", "<", "|", "!", ">")):
            out.append(para)
            continue
        words = para.split(" ")
        low = [_norm(w) for w in words]
        sm = SequenceMatcher(None, low, ocr_low, autojunk=False)
        if not any(b.size >= 2 for b in sm.get_matching_blocks()):
            out.append(para)  # không có chỗ khớp chắc chắn với OCR phụ
            continue
        new = list(words)

        def whole(i1: int, i2: int, j1: int, j2: int) -> bool:
            """Thay cả cụm từ MinerU bằng cụm OCR phụ; True nếu đã thay."""
            if j1 >= j2:
                return False
            old, rep = words[i1:i2], list(ocr_words[j1:j2])
            if "".join(old) == "".join(rep) and len(rep) <= len(old):
                return False  # chỉ khác dấu cách mà OCR phụ lại dính chữ hơn ("(eg, legal" → "(eg,legal"): giữ MinerU
            alpha_old = [w for w in old if re.search(r"[A-Za-z]", w)]
            if not alpha_old or not all(odd(w) for w in alpha_old):
                return False
            if not all(known(w) for w in rep if re.search(r"[A-Za-z]", w)):
                return False
            # Chữ đọc sai vẫn giống chữ thật ("revaluatin" → "revaluation", 0.95). Khớp nhầm sang dòng OCR khác thì
            # không ("remeasured" → "depreciated" 0.48, "Recalculate" → "Make a corresponding…" 0.19): giữ MinerU.
            if SequenceMatcher(None, _norm(" ".join(old)), _norm(" ".join(rep))).ratio() < min_similarity:
                return False
            if old[0].startswith("==") and not rep[0].startswith("=="):  # giữ dấu đánh dấu kém tin cậy của engine
                rep[0] = "==" + rep[0]
            if old[-1].endswith("==") and not rep[-1].endswith("=="):
                rep[-1] += "=="
            new[i1:i2] = rep
            fixes.append((" ".join(old), " ".join(rep)))
            return True

        def split_each(i1: int, i2: int, j1: int, j2: int) -> None:
            """Không thay được cả cụm: tách từng từ lạ mà OCR phụ viết tách ("ora" → "or a")."""
            for i in range(i2 - 1, i1 - 1, -1):
                core = _norm(words[i])
                if not odd(words[i]) or len(core) < 3:
                    continue
                for j in range(j1, j2):
                    k = next((k for k in (2, 3) if j + k <= j2 and "".join(ocr_low[j:j + k]) == core), None)
                    if k and all(known(w) for w in ocr_words[j:j + k]):
                        m = re.match(r"^(\W*)(.*?)(\W*)$", words[i])
                        sizes = [len(w) for w in ocr_low[j:j + k]]
                        body = m.group(2)
                        spaced = _respace(body, sizes) if _norm(body) == body.lower() else " ".join(ocr_low[j:j + k])
                        new[i] = m.group(1) + spaced + m.group(3)
                        fixes.append((words[i], new[i]))
                        break

        for tag, i1, i2, j1, j2 in reversed(sm.get_opcodes()):
            if tag != "replace":
                continue
            limit = 3 * (i2 - i1) + 2
            if j2 - j1 > limit and i1 == 0:  # đầu đoạn: lấy các dòng OCR liền trước phần khớp
                j1 = min((k for k in starts if j2 - limit <= k < j2), default=j2)
            elif j2 - j1 > limit and i2 == len(words):  # cuối đoạn: các dòng OCR liền sau
                j2 = max((k for k in starts if j1 < k <= j1 + limit), default=j1)
            if j2 - j1 > limit or not whole(i1, i2, j1, j2):
                split_each(i1, i2, j1, j2)
        out.append(" ".join(new))
    return "\n\n".join(out), fixes


_NUMBERED = re.compile(r"^\s*(\d+(?:\.\d+)*\.?)\s*(\S.*)$")


def heading_levels(md: str) -> dict[int, int]:
    """Cấp tiêu đề thường dùng cho từng độ sâu đánh số ("3." → 1, "3.1" → 2) trong Markdown."""
    seen: dict[int, dict[int, int]] = {}
    for hashes, num in re.findall(r"(?m)^(#+)\s+(\d+(?:\.\d+)*)\.?\s", md):
        d = num.count(".") + 1
        seen.setdefault(d, {}).setdefault(len(hashes), 0)
        seen[d][len(hashes)] += 1
    return {d: max(c, key=c.get) for d, c in seen.items()}


def restore_heading_numbers(md: str, lines: list[dict], levels: dict[int, int]) -> str:
    """Tiêu đề in trên dải màu: MinerU hay mất số ("1. The definition…" → "The definition…") hoặc mất cả
    dạng tiêu đề. Dòng OCR phụ có số + đúng phần chữ đó → trả lại số (và cấp tiêu đề theo độ sâu số)."""
    numbered = {}
    for ln in lines:
        m = _NUMBERED.match(ln["text"])
        if m and len(_norm(m.group(2))) >= 8:
            numbered.setdefault(_norm(m.group(2)), m.group(1).rstrip("."))
    if not numbered:
        return md
    out = []
    rows = md.split("\n")

    def listy(r: str) -> bool:
        return bool(re.match(r"^\s*(\d+[.)]|[-*+])\s", r))

    for i, row in enumerate(rows):
        m = re.match(r"^(#+)\s+(.*)$", row)
        text = m.group(2) if m else row.strip()
        num = numbered.get(_norm(text)) if text and not _NUMBERED.match(text) else None
        n2 = _NUMBERED.match(text) if text and not m else None
        if n2 and "." not in n2.group(1).rstrip(".") and numbered.get(_norm(n2.group(2))) == n2.group(1).rstrip(".") \
                and 1 in levels and len(text.split()) <= 12 and not text.endswith((".", ":", ";")) \
                and not any(listy(rows[j]) for j in (i - 2, i - 1, i + 1, i + 2) if 0 <= j < len(rows)):
            # "3. Statement of profit or loss…" đứng riêng, đúng dòng có số trên ảnh: là tiêu đề băng màu, không
            # phải danh sách đánh số (trình đọc Markdown đánh lại thành "1.")
            row = f"{'#' * levels[1]} {text}"
        if num:
            depth = num.count(".") + 1
            hashes = m.group(1) if m else "#" * levels.get(depth, min(depth + 1, 6))
            row = f"{hashes} {num}. {text}" if depth == 1 else f"{hashes} {num} {text}"
        out.append(row)
    return "\n".join(out)


# Số tiền một chữ số vẫn soát khi có "$" trước hoặc đơn vị sau ("$7 million" đọc thiếu từ "$77 million", p385).
_MD_NUM = re.compile(r"(?<![\w.,])(\\?\$\s?)?(\d[\d,]*(?:\.\d+)?)"
                     r"(?:(\s?(?:million|billion|bn|m|%))(?![a-z])|(?![^\WxX]|,|\.\d))")  # "36x100/80": x dính sau số vẫn là phép nhân
_OCR_NUM = re.compile(r"\d[\d,.oO]*")


def _ocr_num(s: str) -> str:
    """Số OCR đọc "0" thành "o" ("s3,o0o"): giữ "o" cuối khi đủ nhóm nghìn, không thì là chữ dính sau ("8omillion")."""
    s = s.rstrip(".,")
    while s[-1:] in ("o", "O") and not re.search(r"[.,][\doO]{3}$", s):
        s = s[:-1].rstrip(".,")
    return s


def _num_key(s: str) -> str:
    s = re.sub(r"[oO]", "0", s)
    s = re.sub(r"\.(?=\d{3}(?!\d))", "", s).replace(",", "")  # dấu nghìn (OCR hay đọc "," thành ".")
    return s.rstrip(".,")


def _ctx(text: str, start: int, end: int, n: int = 3) -> tuple[str, str]:
    """`n` ký tự chữ/số ngay trước và ngay sau (bỏ dấu cách, chữ thường) — chữ OCR hay dính liền."""
    before = re.sub(r"[^a-z0-9]", "", text[max(0, start - 4 * n):start].lower())[-n:]
    after = re.sub(r"[^a-z0-9]", "", text[end:end + 4 * n].lower())[:n]
    return before, after


def check_numbers(md: str, lines: list[dict], min_ocr_numbers: int = 5) -> tuple[str, list[tuple[str, str]], list[str]]:
    """Soát số của trang ảnh với số OCR phụ (RapidOCR) của cùng trang. Số trong Markdown không có trong OCR:
    nếu OCR có đúng một số giống nó (chứa nhau hoặc lệch một chữ số), cùng chữ đứng trước/sau, và số đó trong
    OCR nhiều hơn trong Markdown → thay (p385 "$7 million" → "$77 million", p983 "$143,0000" → "$143,000");
    không thì tô ==số== để người đọc soát. Trả (Markdown mới, [(cũ, mới)], [số đã tô])."""
    from collections import Counter
    from difflib import SequenceMatcher

    ocr_text = "\n".join(ln["text"] for ln in lines)
    found = []  # (key, chữ gốc, trước, sau)
    for m in _OCR_NUM.finditer(ocr_text):
        t = _ocr_num(m.group())
        b, a = _ctx(ocr_text, m.start(), m.start() + len(t))
        found.append((_num_key(t), t, b.rstrip("s"), a))  # "s" trước số thường là "$" đọc sai
    ocr_norm = re.sub(r"[^a-z0-9]", "", ocr_text.lower())
    if len(found) < min_ocr_numbers:
        return md, [], []
    ocr_count = Counter(k for k, *_ in found)
    md_count = Counter(_num_key(m.group(2)) for m in _MD_NUM.finditer(md))
    fixed: list[tuple[str, str]] = []
    marked: list[str] = []

    def similar(a: str, b: str) -> bool:
        return a in b or b in a or (len(a) == len(b) and SequenceMatcher(None, a, b).ratio() >= 0.75)

    def fix_line(line: str) -> str:
        if line.lstrip().startswith(("<!--", "<svg", "<div", "![", "#")):  # tiêu đề: số mục, không phải số liệu
            return line
        plain = re.sub(r"<[^>]*>", lambda t: " " * len(t.group()), line)
        # chỉ soát chữ ngoài thẻ HTML, ngoài link ảnh và ngoài đoạn đã tô
        keep = [(m.start(), m.end()) for m in re.finditer(r"<[^>]*>|!\[[^\]]*\]\([^)]*\)|==[^=\n]+==|<mark>.*?</mark>", line)]
        out, pos = [], 0
        for m in _MD_NUM.finditer(line):
            if any(s <= m.start() < e for s, e in keep):
                continue
            num = m.group(2)
            key = _num_key(num)
            if not (len(re.sub(r"\D", "", num)) >= 2 or m.group(1) or m.group(3)) or ocr_count[key] \
                    or not key.strip("0.,"):  # "$000" là đơn vị cột
                continue
            b, a = _ctx(plain, m.start(2), m.end(2))
            b = b[:-1] if m.group(1) and b.endswith("s") else b
            cands = {k: t for k, t, ob, oa in found
                     if k != key and similar(k, key) and ocr_count[k] > md_count[k] and ((b and ob == b) or (a and oa == a))}
            out.append(line[pos:m.start(2)])
            if len(cands) == 1:
                k, t = next(iter(cands.items()))
                new = re.sub(r"(?<=\d)[oO]|[oO](?=\d)", "0", t)
                new = re.sub(r"\.(?=\d{3}(?!\d))", ",", new) if "." not in key else new
                fixed.append((num, new))
                md_count[k] += 1
                out.append(new)
            else:
                b5, a5 = _ctx(plain, m.start(2), m.end(2), 5)
                # chỉ tô khi OCR có đọc chữ quanh số (đọc ra số khác); OCR bỏ sót cả dòng thì không kết luận được
                if not ((len(b5) == 5 and re.search(re.escape(b5) + r"s?[0-9o]", ocr_norm))
                        or (len(a5) == 5 and re.search(r"[0-9o]" + re.escape(a5), ocr_norm))):
                    out.append(num)
                    pos = m.end(2)
                    continue
                marked.append(num)
                out.append(f"<mark>{num}</mark>" if "<td" in line else f"=={num}==")
            pos = m.end(2)
        out.append(line[pos:])
        return "".join(out)

    return "\n".join(fix_line(ln) for ln in md.split("\n")), fixed, marked
