"""Bước 4 – Xử lý theo trang: đọc số trang in, bỏ header/footer lặp, nối từ bị gạch nối,
chuẩn hoá cấp tiêu đề, chèn dấu trang (quyết định 4).

Thứ tự quan trọng: đọc số trang in từ header/footer TRƯỚC khi xoá chúng.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .engines.base import PAGE_MARK, PAGE_MARK_RE

EDGE_LINES = 2          # số dòng đầu/cuối mỗi trang được xem là vùng header/footer
MAX_EDGE_LEN = 120      # dòng dài hơn thế thì không phải header/footer
MIN_DENSITY = 0.4       # header thật lặp trên >= 40% số trang trong khoảng nó xuất hiện
                        # (header chẵn/lẻ ~50%); nhãn nội dung như "Solution" thì rải rác.

# Nhãn nội dung hay đứng ở đầu/cuối trang trong sách ACCA: KHÔNG BAO GIỜ coi là header.
# So với dạng chuẩn (_signature: chữ thường, đã bỏ số ở đầu/cuối, vd "Example 3" → "example").
_CONTENT_LABEL_RE = re.compile(
    r"^(?:solutions?|suggested solutions?|answers?|required|requirements?|illustrations?|examples?|"
    r"worked examples?|activit(?:y|ies)|questions?|key terms?|key points?|exam focus points?|"
    r"exam focus|exam skills?|exam tips?|formulas? to learn|chapter roundup|chapter summary|"
    r"quick quiz|answers to quick quiz|case study|scenario|notes?|important|step|"
    r"test your understanding|essential reading|further reading|summary|introduction|"
    r"real life example|real world example)\b[\s\d.:)(-]*$", re.I)


@dataclass
class Page:
    index: int          # trang PDF, từ 0
    text: str
    printed: str | None = None


def split_pages(md: str) -> list[Page]:
    """Tách Markdown theo dấu `<!-- pdf2md:page N -->`."""
    parts = re.split(PAGE_MARK_RE, md)
    pages: list[Page] = []
    if parts[0].strip():
        pages.append(Page(-1, parts[0].strip()))
    for i in range(1, len(parts), 2):
        pages.append(Page(int(parts[i]), parts[i + 1].strip()))
    return pages


def join_pages(pages: list[Page]) -> str:
    out = []
    for p in pages:
        out.append((PAGE_MARK.format(p.index) + "\n\n" + p.text) if p.index >= 0 else p.text)
    return "\n\n".join(out).strip() + "\n"


# ------------------------------------------------------------------ header / footer

_ROMAN = r"(?=[ivxlcdm]+\b)m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"
_PAGE_ONLY_RE = re.compile(rf"^(?:page|trang|p\.)?\s*(\d{{1,4}}|{_ROMAN})$", re.I)
_EDGE_NUM_RE = re.compile(rf"^(\d{{1,4}}|{_ROMAN})\s*[|•·:–—-]?\s+\S|\S\s+[|•·:–—-]?\s*(\d{{1,4}}|{_ROMAN})$", re.I)
_LEAD_NUM_RE = re.compile(r"^\d{1,4}\s*[|•·:–—-]?\s+\S")


def _plain(line: str) -> str:
    """Bỏ định dạng Markdown/HTML đơn giản để so sánh dòng."""
    s = re.sub(r"<[^>]+>", " ", line)
    s = re.sub(r"^\s*#+\s*", "", s)
    s = re.sub(r"[*_`]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _signature(line: str) -> str:
    """Dạng chuẩn của dòng header/footer: bỏ số trang ở đầu/cuối dòng."""
    s = _plain(line).lower()
    s = re.sub(rf"^(?:page\s+)?(\d{{1,4}}|{_ROMAN})\s*[|•·:–—-]?\s+", "", s, flags=re.I)
    s = re.sub(rf"\s+[|•·:–—-]?\s*(?:page\s+)?(\d{{1,4}}|{_ROMAN})$", "", s, flags=re.I)
    return s


def _edge_positions(text: str) -> list[int]:
    lines = text.splitlines()
    nonempty = [i for i, ln in enumerate(lines) if ln.strip()]
    pos = nonempty[:EDGE_LINES] + nonempty[-EDGE_LINES:]
    out = []
    for i in dict.fromkeys(pos):
        ln = lines[i].strip()
        # Không coi tiêu đề Markdown là header lặp: "## Activity 3.1", "## Activity 3.2"…
        # có dạng chuẩn giống nhau nhưng là nội dung thật. (Dòng chỉ có số trang vẫn xét.)
        # Tiêu đề BẮT ĐẦU bằng số trang (vd "## **130** *Your Notes*") vẫn được xét như header;
        # tiêu đề có số ở cuối ("## Activity 3") là nội dung.
        if ln.startswith("#") and not is_page_number_line(ln) and not _LEAD_NUM_RE.match(_plain(ln)):
            continue
        if len(ln) <= MAX_EDGE_LEN and not ln.startswith(("<", "|", "![", "```", "$$")) \
                and "pdf2md:" not in ln:
            out.append(i)
    return out


def is_page_number_line(line: str) -> bool:
    return bool(_PAGE_ONLY_RE.match(_plain(line)))


def is_content_label(sig: str) -> bool:
    return bool(_CONTENT_LABEL_RE.match(sig))


def find_repeated(pages: list[Page], min_pages: int = 3, min_density: float = MIN_DENSITY) -> set[str]:
    """Các dòng (đã chuẩn hoá) là header/footer chạy: lặp ở vùng đầu/cuối của >= min_pages
    trang VÀ dày đặc trong khoảng trang nó xuất hiện (>= min_density). Nhãn nội dung
    (Solution, Required, Example 3…) không bao giờ được tính."""
    where: dict[str, list[int]] = {}
    for pos, p in enumerate(pages):
        lines = p.text.splitlines()
        sigs = {_signature(lines[i]) for i in _edge_positions(p.text)}
        for s in sigs:
            if len(s) >= 3 and not is_content_label(s):
                where.setdefault(s, []).append(pos)
    out = set()
    for s, positions in where.items():
        if len(positions) < min_pages:
            continue
        span = positions[-1] - positions[0] + 1
        if len(positions) / span >= min_density:
            out.add(s)
    return out


def _roman_to_int(s: str) -> int:
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    total, prev = 0, 0
    for ch in reversed(s.lower()):
        v = vals[ch]
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def _number_in(line: str) -> str | None:
    plain = _plain(line)
    m = _PAGE_ONLY_RE.match(plain) or _EDGE_NUM_RE.search(plain)
    if not m:
        return None
    return next(g for g in m.groups() if g)


def detect_printed_numbers(pages: list[Page], repeated: set[str]) -> dict[int, str]:
    """Đọc số trang in từ header/footer. Số Ả Rập được lọc theo độ lệch phổ biến nhất
    (số in − số trang PDF), để bỏ các số nhầm (số chương, năm…)."""
    # Mỗi trang có thể có nhiều ứng viên (vd "Chapter 3 | 57"): gom hết, dòng chỉ có số
    # trang được ưu tiên.
    cands: dict[int, list[tuple[str, bool]]] = {}
    for p in pages:
        if p.index < 0:
            continue
        lines = p.text.splitlines()
        for i in _edge_positions(p.text):
            ln = lines[i]
            pure = is_page_number_line(ln)
            if not (pure or _signature(ln) in repeated):
                continue
            num = _number_in(ln)
            if num and not (num.isdigit() and int(num) == 0):
                cands.setdefault(p.index, []).append((num, pure))
    cands = {k: sorted(v, key=lambda c: not c[1]) for k, v in cands.items()}

    out: dict[int, str] = {}
    offsets = Counter(int(v) - k for k, cs in cands.items() for v in {c for c, _ in cs} if v.isdigit())
    best = offsets.most_common(1)[0] if offsets else None
    if best and best[1] >= 2 and best[1] >= 0.3 * len(cands):
        for k, cs in cands.items():  # số Ả Rập khớp độ lệch phổ biến nhất
            if any(v.isdigit() and int(v) - k == best[0] for v, _ in cs):
                out[k] = str(k + best[0])
    elif len(cands) < 3:
        for k, cs in cands.items():  # quá ít trang để thống kê: chỉ tin dòng chỉ có số
            if cs[0][1] and cs[0][0].isdigit():
                out[k] = cs[0][0]
    first_arabic = min(out) if out else None
    for k, cs in cands.items():  # số La Mã cho phần đầu sách (trước trang Ả Rập đầu tiên)
        if k in out or (first_arabic is not None and k > first_arabic):
            continue
        roman = next((v for v, pure in cs if pure and not v.isdigit()), None)
        if roman and _roman_to_int(roman) > 0:
            out[k] = roman.lower()
    return out


def strip_headers(pages: list[Page], repeated: set[str]) -> list[tuple[int, str]]:
    """Xoá dòng header/footer lặp và dòng chỉ chứa số trang (chỉ ở vùng đầu/cuối trang).
    Trả về các dòng đã xoá (trang PDF từ 0, nội dung dòng) để ghi log soát lại."""
    removed: list[tuple[int, str]] = []
    for p in pages:
        lines = p.text.splitlines()
        drop = {i for i in _edge_positions(p.text)
                if is_page_number_line(lines[i]) or _signature(lines[i]) in repeated}
        removed += [(p.index, lines[i].strip()) for i in sorted(drop)]
        p.text = "\n".join(ln for i, ln in enumerate(lines) if i not in drop).strip()
    return removed


# ------------------------------------------------------------------ chữ

_HYPHEN_RE = re.compile(r"([A-Za-zÀ-ỹ]{2,})-\n[ \t]*([a-zà-ỹ]{2,})")


def dehyphenate(text: str) -> str:
    """Nối từ bị gạch nối cuối dòng: 'infor-\\nmation' → 'information'."""
    return _HYPHEN_RE.sub(r"\1\2", text)


def dehyphenate_across(pages: list[Page]) -> None:
    """Nối từ bị gạch nối ở cuối trang với phần còn lại ở đầu trang sau."""
    for a, b in zip(pages, pages[1:]):
        m = re.search(r"([A-Za-zÀ-ỹ]{2,})-\s*$", a.text)
        n = re.match(r"\s*([a-zà-ỹ]{2,})([.,;:!?)]*)(\s|$)", b.text)
        if m and n:
            a.text = a.text[:m.start()] + m.group(1) + n.group(1) + n.group(2)
            b.text = b.text[n.end():].lstrip()


_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$", re.M)


_NUMBERED_HEADINGS = [  # (mẫu đầu tiêu đề, cấp); mẫu sâu hơn đứng trước
    (re.compile(r"^(?:chapter|part)\s+\w+", re.I), 1),
    (re.compile(r"^\d+\.\d+\.\d+\.?\s+\S"), 5),
    (re.compile(r"^\d+\.\d+\.?\s+\S"), 4),
    (re.compile(r"^\d+\.\s+\S"), 3),
    (re.compile(r"^[IVXL]+\.\s+\S"), 2),
]


_NUM_ONLY_RE = re.compile(r"^(#{1,6})[ \t]+((?:\d+\.)*\d+\.?)[ \t]*$")
_FIG_MARKER_RE = re.compile(r"^<!-- pdf2md:figure \S+ -->$")


def _title_like(line: str) -> bool:
    """Dòng thường có thể là phần chữ của tiêu đề: ngắn, không kết thúc bằng dấu câu, không phải
    bảng/danh sách/ảnh."""
    t = line.strip()
    if not t or t[0] in "<|!>-*+$" or re.match(r"\d+[.)]\s", t):
        return False
    return len(t.split()) <= 14 and not t.endswith((".", ":", ";", ","))


def merge_number_only_headings(md: str) -> str:
    """Gộp tiêu đề chỉ có số ("# 5.3") với phần chữ ngay sau: tiêu đề kế tiếp, hoặc một dòng ngắn
    mà engine không nhận là tiêu đề. Bỏ qua dấu hình nằm giữa (biểu tượng nhỏ); dấu hình được
    chuyển xuống dưới tiêu đề đã gộp."""
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        m = _NUM_ONLY_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        j, markers = i + 1, []
        while j < len(lines) and (not lines[j].strip() or _FIG_MARKER_RE.match(lines[j].strip())):
            if lines[j].strip():
                markers.append(lines[j].strip())
            j += 1
        if j < len(lines):
            nxt = lines[j]
            h = _HEADING_RE.match(nxt)
            title = h.group(2).strip() if h else (nxt.strip() if _title_like(nxt) else None)
            if title and not _NUM_ONLY_RE.match(nxt):
                out.append(f"{m.group(1)} {m.group(2)} {title}")
                for mk in markers:
                    out += ["", mk]
                i = j + 1
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def level_headings_by_numbering(md: str) -> str:
    """Engine cho mọi tiêu đề cùng một cấp (vd MinerU: toàn "#"): đặt cấp theo cách đánh số
    CHAPTER → #, "II." → ##, "3." → ###, "3.1" → ####; tiêu đề không số thấp hơn tiêu đề có số
    gần nhất một cấp. Gộp tiêu đề chỉ có số với tiêu đề ngay sau ("# 3.1" + "# Initial…").
    Không đổi gì nếu các tiêu đề đã có nhiều cấp."""
    md = merge_number_only_headings(md)
    heads = list(_HEADING_RE.finditer(md))
    if not heads or Counter(len(m.group(1)) for m in heads).most_common(1)[0][1] < 0.8 * len(heads):
        return md
    last = 1

    def sub(m: re.Match) -> str:
        nonlocal last
        title = m.group(2).strip()
        plain = re.sub(r"[*_`]", "", title)
        for rx, lvl in _NUMBERED_HEADINGS:
            if rx.match(plain):
                last = lvl
                return "#" * lvl + " " + title
        return "#" * min(last + 1, 6) + " " + title

    return _HEADING_RE.sub(sub, md)


_DOUBLE_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(\1\.\d+(?:\.\d+)*\.?)\s*(.*)$")
_LEAD_NUM_RE = re.compile(r"^(?:(?:chapter|part)\s+\w+[:.]?|[IVXL]+\.|\d+(?:\.\d+)*\.?)\s*", re.I)


def _head_key(title: str) -> str:
    """Khoá so sánh tiêu đề: bỏ số mục đầu dòng, dấu, hoa/thường ("3.2 Ethical…" == "Ethical…")."""
    plain = re.sub(r"[*_`]", "", title).strip()
    return re.sub(r"[^a-z0-9]", "", _LEAD_NUM_RE.sub("", plain).lower()) or re.sub(r"[^a-z0-9]", "", plain.lower())


def dedupe_headings(md: str) -> str:
    """Slide in lại tiêu đề chương/mục ở đầu mỗi trang → cùng một tiêu đề lặp hàng chục lần, làm rối mục lục
    Obsidian. Với mỗi cụm tiêu đề liền nhau (chỉ cách bởi dòng trống/dấu trang), bỏ tiêu đề trùng với một
    tiêu đề đang mở (so theo chữ, bỏ số mục), rồi mới cập nhật trạng thái — nên cụm bị đảo thứ tự
    ("3.2.2…", "Ethical…", "3. Ethic code") vẫn gộp đúng. Đồng thời sửa tiêu đề dính hai số
    "3.2 3.2.2. Professional competence" → "##### 3.2.2. Professional competence"."""
    lines = md.split("\n")
    # Engine hay làm rơi số mục ở một trang ("Determine transaction price" thay vì "2.3 Determine…"): mượn
    # tiêu đề có số cùng tên ở gần đó (±400 dòng) để đặt đúng cấp và gộp được với các trang khác.
    numbered_at: dict[str, list[tuple[int, str, int]]] = {}
    for n, ln in enumerate(lines):
        hm = _HEADING_RE.match(ln)
        if hm:
            t = re.sub(r"[*_`]", "", hm.group(2).strip())
            dm = _DOUBLE_NUM_RE.match(t)
            t = f"{dm.group(2)} {dm.group(3)}".strip() if dm else t
            for rx, lvl in _NUMBERED_HEADINGS:
                if rx.match(t):
                    numbered_at.setdefault(_head_key(t), []).append((n, t, lvl))
                    break
    for n, ln in enumerate(lines):
        hm = _HEADING_RE.match(ln)
        if not hm:
            continue
        t = re.sub(r"[*_`]", "", hm.group(2).strip())
        if any(rx.match(t) for rx, _ in _NUMBERED_HEADINGS):
            continue
        near = [c for c in numbered_at.get(_head_key(t), []) if abs(c[0] - n) <= 400]
        if near:
            _, title, lvl = min(near, key=lambda c: abs(c[0] - n))
            lines[n] = "#" * lvl + " " + title
    open_: dict[int, str] = {}  # cấp → khoá tiêu đề đang mở
    numbered: dict[int, bool] = {}  # cấp → tiêu đề đang mở ở cấp đó có số mục không
    out: list[str] = []
    i = 0
    while i < len(lines):
        m = _HEADING_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        j = i  # gom cụm tiêu đề liền nhau
        while j < len(lines):
            s = lines[j].strip()
            if not s or s.startswith(("<div align=", "<!--")):
                j += 1
                continue
            if not _HEADING_RE.match(lines[j]):
                break
            j += 1
        seen_keys = set(open_.values())
        for k in range(i, j):
            hm = _HEADING_RE.match(lines[k])
            if not hm:
                out.append(lines[k])
                continue
            level, title = len(hm.group(1)), hm.group(2).strip()
            dm = _DOUBLE_NUM_RE.match(re.sub(r"[*_`]", "", title))
            if dm:
                title = f"{dm.group(2)} {dm.group(3)}".strip()
                level = min(6, 2 + dm.group(2).rstrip(".").count(".") + 1)
            key = _head_key(title)
            if key and key in seen_keys:
                continue
            is_num = any(rx.match(re.sub(r"[*_`]", "", title)) for rx, _ in _NUMBERED_HEADINGS)
            if not is_num:
                # Tiêu đề không số (nhãn "Treatment:", "Example 4…") nằm trong mục có số đang mở: không được
                # cao cấp hơn mục đó, nếu không nó "đóng" mục 2./2.3/2.3.1 và các trang sau in lại cả loạt.
                deepest = max((lv for lv in open_ if numbered.get(lv)), default=0)
                level = max(level, min(6, deepest + 1))
            for lv in [lv for lv in open_ if lv >= level]:
                seen_keys.discard(open_.pop(lv))  # mục cấp sâu hơn đã đóng: tiêu đề trùng tên sau đó là mục mới
                numbered.pop(lv, None)
            seen_keys.add(key)
            open_[level] = key
            numbered[level] = is_num
            out.append("#" * level + " " + title)
        i = j
    return "\n".join(out)


def normalize_headings(md: str) -> str:
    """Dồn cấp tiêu đề cho liên tục (vd chỉ dùng 2,3,5 → 1,2,3) và bỏ ** thừa."""
    levels = sorted({len(m.group(1)) for m in _HEADING_RE.finditer(md)})
    remap = {lvl: i + 1 for i, lvl in enumerate(levels)}

    def sub(m: re.Match) -> str:
        title = re.sub(r"^\*\*(.*)\*\*$", r"\1", m.group(2).strip())
        return "#" * remap[len(m.group(1))] + " " + title

    return _HEADING_RE.sub(sub, md)


# ------------------------------------------------------------------ dấu trang

def page_marker(index: int, printed: str | None, mode: str = "visible", show_printed: bool = True) -> str:
    """Dấu trang hiện được trong Obsidian nhưng không làm rối mục lục."""
    if mode == "off" or index < 0:
        return ""
    if printed and show_printed:
        label = f"Trang {printed} (PDF p.{index + 1})"
    else:
        label = f"PDF p.{index + 1}"
    if mode == "comment":
        return f"<!-- {label} -->"
    return f'<div align="right"><sub>— {label} —</sub></div>'


def process_pages(pages: list[Page], strip: bool = True, printed_offset: int | None = None,
                  body_start: int | None = None) -> list[tuple[int, str]]:
    """Đọc số trang in, xoá header/footer, nối gạch nối. Sửa `pages` tại chỗ.
    Trả về các dòng header/footer đã xoá (trang PDF từ 0, dòng).

    printed_offset/body_start (tuỳ chọn, từ config): số trang in = trang PDF (từ 1)
    + printed_offset cho các trang từ body_start (trang PDF, từ 1) trở đi; dùng khi
    engine không giữ lại header/footer.
    """
    repeated = find_repeated(pages)
    printed = detect_printed_numbers(pages, repeated)
    if printed_offset is not None:
        start = (body_start or 1) - 1
        for p in pages:
            if p.index >= start and p.index not in printed:
                n = p.index + 1 + printed_offset
                if n > 0:
                    printed[p.index] = str(n)
    for p in pages:
        p.printed = printed.get(p.index)
    removed = strip_headers(pages, repeated) if strip else []
    for p in pages:
        p.text = dehyphenate(p.text)
    dehyphenate_across(pages)
    return removed
