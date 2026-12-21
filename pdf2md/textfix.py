"""Sửa chữ bị dính liền (engine nối hai dòng của một ô bảng mà không có dấu cách).

Ví dụ lượt thử SBR (MinerU): "fullfair value" → "full fair value", "Lease liabilityFair value"
→ "Lease liability Fair value", "787,800900,000" → "787,800 900,000". Chỉ tách khi từ bị dính
KHÔNG có trong lớp chữ của trang PDF, còn cả hai nửa đều có → không bao giờ đổi chữ đúng.
"""
from __future__ import annotations

import re

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019\-]*[A-Za-z]|\d[\d,.]*\d")
_TAG_RE = re.compile(r"(<[^>]*>)")


def vocabulary(page_text: str) -> set[str]:
    """Các từ (chữ thường) và số có trong lớp chữ của trang; từ ghép có gạch nối được giữ cả
    nguyên từ lẫn từng phần."""
    text = re.sub(r"-[ \t]*\r?\n[ \t]*", "-", page_text.replace("\u2019", "'").replace("\u2018", "'"))
    vocab = set()
    for w in _WORD_RE.findall(text):
        w = w.lower()
        vocab.add(w)
        vocab.update(x for x in w.split("-") if x)
    return vocab


def _split(word: str, vocab: set[str]) -> str | None:
    low = word.lower().replace("\u2019", "'")  # cùng độ dài: vị trí tách dùng lại cho từ gốc
    if len(low) < 4 or low in vocab:
        return None
    digits = low[0].isdigit()
    if not digits:
        for i in range(2, len(low) - 1):  # từ ghép mất một gạch nối: "right-ofuse" → "right-of-use"
            if low[i - 1] != "-" and low[i] != "-" and low[:i] + "-" + low[i:] in vocab:
                return word[:i] + "-" + word[i:]
    best = None
    for i in range(2, len(low) - 1):
        left, right = low[:i], low[i:]
        if digits and (left.endswith((",", ".")) or right.startswith((",", "."))):
            continue
        if left in vocab and right in vocab:
            score = min(len(left), len(right))
            if best is None or score > best[0]:
                best = (score, i)
    if best is not None:
        return word[:best[1]] + " " + word[best[1]:]
    if digits:
        return None
    cuts = _segment(low, vocab)  # nhiều từ dính: "shouldbereclassified" → "should be reclassified"
    if not cuts:
        return None
    return " ".join(word[a:b] for a, b in zip([0] + cuts, cuts + [len(word)]))


def _segment(low: str, vocab: set[str], max_parts: int = 6) -> list[int] | None:
    """Vị trí cắt chia `low` thành ít mảnh nhất (2..max_parts), mỗi mảnh là một từ có trong trang (hoặc "a")."""
    n = len(low)
    best: list[list[int] | None] = [None] * (n + 1)
    best[0] = []
    for j in range(1, n + 1):
        for i in range(0, j):
            piece = low[i:j]
            if best[i] is not None and (piece in vocab or piece == "a") and (best[j] is None or len(best[i]) + 1 < len(best[j])):
                best[j] = best[i] + [i]
    cuts = best[n]
    if cuts is None or not (2 <= len(cuts) <= max_parts):
        return None
    return cuts[1:]


def split_joined_words(md: str, vocab: set[str]) -> str:
    """Tách từ dính liền trong phần chữ (không đụng vào thẻ HTML, dấu hình, đường dẫn ảnh)."""
    if not vocab:
        return md

    def fix_text(seg: str) -> str:
        return _WORD_RE.sub(lambda m: _split(m.group(0), vocab) or m.group(0), seg)

    out = []
    for line in md.split("\n"):
        if line.lstrip().startswith(("![", "<!--")) or "](" in line:
            out.append(line)
            continue
        out.append("".join(p if _TAG_RE.fullmatch(p) else fix_text(p) for p in _TAG_RE.split(line)))
    return "\n".join(out)


_BULLET_RUN_RE = re.compile(r"\s+•\s+(?=\S)")


def bullet_lists(md: str) -> str:
    """Dòng bắt đầu bằng "•" thành mục danh sách Markdown; nhiều gạch đầu dòng engine nối vào một dòng
    ("• Cost model • Fair value model") được tách mỗi mục một dòng."""
    out = []
    for line in md.split("\n"):
        if line.startswith("• "):
            out.append("\n".join("- " + p.strip() for p in _BULLET_RUN_RE.split(line[2:]) if p.strip()))
        else:
            out.append(line)
    return "\n".join(out)
