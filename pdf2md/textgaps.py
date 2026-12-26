"""Trang có lớp chữ: chèn lại dòng chữ engine bỏ sót (SBR p1230 mất "(i) Calculate…", "(ii) Calculate…").

Chỉ nhận dòng mất hẳn: ≥4 từ chữ cái và không cụm 3 từ liền nhau nào của dòng có trong Markdown của trang. Dòng chỉ
bị ngắt, đổi thứ tự hay dính phân số thì không tính. Bỏ qua trang có bảng hoặc hình: ở đó chữ nằm trong hình, còn bảng
hỏng do figures/layout.py dựng lại từ nét vẽ.
"""
from __future__ import annotations

import re

NOTES_X = 272   # cột "Your Notes" của slide (như figures/layout.py)
HEADER_Y = 50   # tên chương, số trang và tiêu đề lớn đầu slide
MAX_GAP = 25    # khoảng trống giữa hai từ rộng hơn mức này: hai cột đặt cạnh nhau, không phải một câu


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _missing(words: list[str], text: str, known: str = "") -> bool:
    ws = [w for w in map(_norm, words) if w]
    if sum(len(w) > 1 and w.isalpha() for w in ws) < 4 or "".join(ws) in text + known:
        return False
    return not any("".join(ws[i:i + 3]) in text for i in range(len(ws) - 2))


def _pdf_lines(ppage) -> list[str]:
    words = ppage.extract_words(x_tolerance=1.5)
    x_max = NOTES_X if any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in words) else ppage.width
    rows: list[list[dict]] = []
    words = [w for w in words if w["x0"] < x_max and w["top"] >= HEADER_Y]
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        row = next((r for r in reversed(rows[-4:]) if abs(r[0]["top"] - w["top"]) < 2.5), None)
        if row is None:
            rows.append([w])
        else:
            row.append(w)
    lines = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        body = row[1:] if re.fullmatch(r"\(?\w{1,4}[.)]|[•▪-]", row[0]["text"]) else row  # sau số thứ tự được cách rộng
        if any(b["x0"] - a["x1"] > MAX_GAP and re.search(r"[A-Za-z]{2}", b["text"]) for a, b in zip(body, body[1:])):
            continue
        lines.append(" ".join(w["text"] for w in row))
    return lines


def insert_missing(md: str, lines: list[str], known: str = "") -> tuple[str, list[str]]:
    """Chèn các dòng PDF mất hẳn, mỗi dòng một đoạn, trước đoạn chứa dòng PDF kế tiếp còn có trong Markdown."""
    text = _norm(re.sub(r"<!--.*?-->|<[^>]+>", " ", md))
    known = _norm(known)
    paras = md.split("\n\n")
    added: list[str] = []
    pending: list[str] = []

    def put(at: int) -> None:
        paras[at:at] = [t.replace("$", "\\$") for t in pending]
        added.extend(pending)
        pending.clear()

    for line in lines:
        if _missing(line.split(), text, known):
            pending.append(line)
        elif pending and len(key := _norm(line)) >= 6 and key in text:
            put(next((i for i, p in enumerate(paras) if key[:24] in _norm(p)), len(paras)))
    if pending:
        end = len(paras)
        while end and not paras[end - 1].strip():
            end -= 1
        put(end)
    return "\n\n".join(paras), added


def fill_text_gaps(pages, pdf: str, doc, removed=()) -> int:
    """Chèn dòng bị sót vào `pages` (sửa tại chỗ), trả số dòng đã chèn. `doc`: tài liệu PyMuPDF; `removed`: (trang,
    dòng) đã bỏ vì là tiêu đề lặp. Lọc nhanh bằng PyMuPDF (chữ có thể dính), trang nghi ngờ mới đọc lại bằng pdfplumber."""
    try:
        import pdfplumber
    except ImportError:
        return 0
    gone: dict[int, str] = {}
    for i, line in removed:
        gone[i] = gone.get(i, "") + " " + line
    todo = []
    for p in pages:
        if not 0 <= p.index < len(doc) or not p.text.strip() or re.search(r"<table|!\[|^\|.*\|$", p.text, re.M):
            continue
        text = _norm(p.text) + _norm(gone.get(p.index, ""))
        for b in doc[p.index].get_text("blocks"):
            if b[1] >= HEADER_Y and any(len(k := _norm(ln)) >= 15 and k not in text for ln in b[4].split("\n")):
                todo.append(p)
                break
    if not todo:
        return 0
    headings = "\n".join(re.findall(r"(?m)^#+ .*$", "\n".join(p.text for p in pages)))
    n = 0
    with pdfplumber.open(pdf) as pl:
        for p in todo:
            page = pl.pages[p.index]
            p.text, added = insert_missing(p.text, _pdf_lines(page), gone.get(p.index, "") + headings)
            page.flush_cache()
            n += len(added)
            for line in added:
                print(f"  trang {p.index + 1}: {line[:80]}", flush=True)
    return n
