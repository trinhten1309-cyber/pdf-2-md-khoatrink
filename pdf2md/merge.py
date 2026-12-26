"""Bước 4 – Gộp các batch, và bước dựng file .md cuối cùng.

collect():  gộp batch → `_work/book_raw.md` (hình thay bằng `<!-- pdf2md:figure ID -->`,
            còn giữ dấu trang thô), `_work/figures.json`, `_work/pages.json`,
            ảnh chép vào `<output>/assets/<ID>.<ext>`.
render():   thay dấu hình bằng kết quả bước 3 và dấu trang bằng nhãn hiển thị → `<book>.md`.

Logic đổi tên ảnh để không trùng giữa các batch lấy từ legacy/merge_marker_batches.py,
nhưng tên mới là ID hình (fig_p057_03) nên ổn định giữa các lần chạy.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path

from .engines.base import PAGE_MARK, PAGE_MARK_RE, read_blocks
from .figures.convert import clean_html
from .figures.types import CALLOUT, CHART, CONVERTED, DECOR, DESCRIBED, DIAGRAM, PHOTO, TABLE, Figure, FigureResult

from .pages import (Page, dedupe_headings, join_pages, level_headings_by_numbering, normalize_headings,
                    page_marker, process_pages, split_pages)
from .photos import image_link, original_block, render_photo
from .textfix import bullet_lists

LAYOUT_KINDS = {DIAGRAM, CHART, TABLE, CALLOUT}

FIG_TOKEN = "<!-- pdf2md:figure {} -->"
FIG_TOKEN_RE = re.compile(r"<!-- pdf2md:figure (\S+) -->")
MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")


def _fig_id(page: int, k: int) -> str:
    return f"fig_p{page + 1:03d}_{k:02d}"


def _plain_context(text: str) -> str:
    text = FIG_TOKEN_RE.sub(" ", text)
    text = re.sub(PAGE_MARK_RE, " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _fix_joined_words(pages: list[Page], pdf: str, removed: list[tuple[int, str]] = ()) -> None:
    """Tách chữ bị engine nối liền, đối chiếu với lớp chữ của từng trang PDF (nếu có)."""
    from .figures.convert import PageTexts
    from .textfix import split_joined_words, vocabulary

    try:
        texts = PageTexts(pdf)
    except Exception:  # noqa: BLE001  (không phải PDF / không đọc được: bỏ qua bước này)
        return
    for p in pages:
        pt = texts.get(p.index) if p.index >= 0 else None
        if pt and pt[2].strip():
            p.text = split_joined_words(p.text, vocabulary(pt[2]))
    try:  # phân số xếp chồng bị trải phẳng ("x 612" → "x 6/12")
        import pymupdf

        from .fractions import fix_fractions, page_fractions
        doc = pymupdf.open(pdf)
    except Exception:  # noqa: BLE001
        return
    for p in pages:
        if 0 <= p.index < len(doc):
            fr = page_fractions(doc[p.index])
            if fr:
                p.text = fix_fractions(p.text, fr)
    from .textgaps import fill_text_gaps
    n = fill_text_gaps(pages, pdf, doc, removed)
    if n:
        print(f"Chèn {n} dòng chữ engine bỏ sót (lấy từ lớp chữ PDF)", flush=True)


def _fill_ocr_gaps(pages: list[Page], cfg: dict, work_dir: Path) -> None:
    """Trang ảnh: OCR lại cả trang (CPU) để chèn dòng MinerU bỏ sót; tách số huy hiệu dính chữ ("1Operating").
    Ghi các dòng đã chèn vào `_work/ocr_filled.tsv` để soát."""
    listed = work_dir / "ocr_pages.json"
    ocr_pages = set(json.loads(listed.read_text(encoding="utf-8"))) if listed.exists() else set()
    todo = [p for p in pages if p.index in ocr_pages]
    if not todo:
        return
    from .ocrfill import (PageOCR, bigrams, check_numbers, drop_running_heads, drop_unconfirmed_low, fill_blank_cells,
                          fill_page, heading_levels, repair_words, restore_heading_numbers, settle_edges, split_bullets,
                          stacked_pairs, unglue_badges, unglue_words, word_counts)

    src = work_dir / "scan_clean.pdf"
    src = src if src.exists() else Path(cfg.get("input_pdf") or "")
    cache: dict[str, list] = {}
    try:
        ocr = PageOCR(src, int(cfg.get("ocr_fill", {}).get("dpi", 200)))
        for p in todo:
            cache[str(p.index)] = ocr.lines(p.index)
    except Exception as e:  # noqa: BLE001 — thiếu rapidocr/pypdfium2 hoặc không mở được PDF
        print(f"Bỏ qua vá dòng OCR thiếu: {e}", flush=True)
    # cặp từ có dấu cách ở chỗ khác (chữ engine + chữ OCR phụ) là bằng chứng để tách chữ dính
    pairs = bigrams("\n".join([p.text for p in pages] + [ln["text"] for v in cache.values() for ln in v]))
    for v in cache.values():
        pairs |= stacked_pairs(v)
    for p in todo:
        p.text = fill_blank_cells(unglue_words(unglue_badges(p.text), pairs))
    if not cache:
        return
    rows = []
    running = settle_edges(cache)
    for p in todo:
        p.text, dropped = drop_running_heads(p.text, running)
        rows += [f"{p.index + 1}\txoá\t{a}\n" for a in dropped]
    counts = word_counts("\n".join(p.text for p in pages))
    levels = heading_levels("\n".join(p.text for p in pages))
    for p in todo:
        body = [ln for ln in cache[str(p.index)] if not ln["edge"]]
        p.text = restore_heading_numbers(p.text, body, levels)
        p.text, fixed = repair_words(p.text, body, counts)
        p.text, added = fill_page(p.text, body)
        p.text, junk = drop_unconfirmed_low(p.text, body, counts)
        rows += [f"{p.index + 1}\txoá\t{a}\n" for a in junk]
        p.text, nums, doubt = check_numbers(p.text, body)
        rows += [f"{p.index + 1}\tsố\t{a}\t→ {b}\n" for a, b in nums]
        rows += [f"{p.index + 1}\tsố?\t{a}\n" for a in doubt]
        p.text = unglue_words(split_bullets(p.text, body), pairs)
        p.text = re.sub(r"(?m)^(#+ .*)$", lambda m: re.sub(r"(?<=\S) {2,}(?=\S)", " ", m.group(1)), p.text)
        rows += [f"{p.index + 1}\tsửa\t{a}\t→ {b}\n" for a, b in fixed]
        rows += [f"{p.index + 1}\tthêm\t{a}\n" for a in added]
    (work_dir / "ocr_lines.json").write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    (work_dir / "ocr_filled.tsv").write_text("".join(rows), encoding="utf-8")
    if rows:
        print(f"Vá/sửa {len(rows)} chỗ OCR trên {len(todo)} trang ảnh (xem _work/ocr_filled.tsv)", flush=True)


def collect(batch_dirs: list[Path], output_dir: Path, work_dir: Path, cfg: dict) -> list[Figure]:
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    assets = output_dir / "assets"
    assets.mkdir(exist_ok=True)

    pages: list[Page] = []
    page_batch: list[Path] = []
    blocks_by_img: dict[tuple[Path, str], object] = {}
    for bdir in batch_dirs:
        for b in read_blocks(bdir):
            blocks_by_img[(bdir, Path(b.image_path).name)] = b
        for p in split_pages((bdir / "batch.md").read_text(encoding="utf-8")):
            # batch cũ: dấu tô `==` đặt sau dấu thoát (`\==$6,000==`) — đưa dấu thoát vào trong
            p.text = re.sub(r"\\==(?=[^=\n]+==)", r"==\\", p.text)
            pages.append(p)
            page_batch.append(bdir)

    pcfg = cfg.get("pages", {})
    removed = process_pages(pages, strip=pcfg.get("strip_headers", True),
                            printed_offset=pcfg.get("printed_offset"), body_start=pcfg.get("body_start"))
    # Soát lại: mọi dòng header/footer/số trang đã xoá, mỗi dòng "trang PDF (từ 1) <TAB> nội dung".
    (work_dir / "stripped_lines.tsv").write_text(
        "".join(f"{i + 1}\t{ln}\n" for i, ln in removed), encoding="utf-8")
    if removed:
        print(f"Đã xoá {len(removed)} dòng header/footer/số trang (xem _work/stripped_lines.tsv)", flush=True)

    if pcfg.get("fix_joined_words", True) and cfg.get("input_pdf"):
        _fix_joined_words(pages, cfg["input_pdf"], removed)

    if cfg.get("ocr_fill", {}).get("enabled", True):
        _fill_ocr_gaps(pages, cfg, work_dir)

    figures: list[Figure] = []
    for p, bdir in zip(pages, page_batch):
        k = 0

        def repl(m: re.Match) -> str:
            nonlocal k
            name = Path(m.group(2)).name
            src = bdir / "images" / name
            if not src.exists():
                return m.group(0)  # ảnh ngoài (URL…) thì giữ nguyên
            k += 1
            page = max(p.index, 0)
            fid = _fig_id(page, k)
            while any(f.id == fid for f in figures):  # trang -1 (office) hoặc trùng
                k += 1
                fid = _fig_id(page, k)
            dst = assets / f"{fid}{src.suffix.lower()}"
            shutil.copy2(src, dst)
            blk = blocks_by_img.get((bdir, name))
            figures.append(Figure(
                id=fid, page=page, engine_type=getattr(blk, "type", "Picture"),
                image=f"assets/{dst.name}", words=getattr(blk, "words", None),
                text=getattr(blk, "text", None), printed_page=p.printed))
            return "\n\n" + FIG_TOKEN.format(fid) + "\n\n"

        p.text = MD_IMG_RE.sub(repl, p.text)

    raw = join_pages(pages)
    if pcfg.get("heading_levels", "auto") != "off":
        raw = level_headings_by_numbering(raw)
    raw = normalize_headings(raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)

    n_ctx = int(cfg.get("figures", {}).get("context_chars", 500))
    by_id = {f.id: f for f in figures}
    for m in FIG_TOKEN_RE.finditer(raw):
        f = by_id[m.group(1)]
        f.context_before = _plain_context(raw[max(0, m.start() - 4 * n_ctx):m.start()])[-n_ctx:]
        f.context_after = _plain_context(raw[m.end():m.end() + 4 * n_ctx])[:n_ctx]

    (work_dir / "book_raw.md").write_text(raw, encoding="utf-8")
    (work_dir / "figures.json").write_text(
        json.dumps([asdict(f) for f in figures], ensure_ascii=False, indent=1), encoding="utf-8")
    (work_dir / "pages.json").write_text(
        json.dumps({str(p.index): p.printed for p in pages}, ensure_ascii=False, indent=1), encoding="utf-8")
    return figures


def load_figures(work_dir: Path) -> list[Figure]:
    path = work_dir / "figures.json"
    if not path.exists():
        return []
    return [Figure(**d) for d in json.loads(path.read_text(encoding="utf-8"))]


def page_label(fig: Figure) -> str:
    return f"trang {fig.printed_page}" if fig.printed_page else f"PDF p.{fig.page + 1}"


def render_figure(fig: Figure, res: FigureResult | None, cfg: dict, output_dir: Path,
                  uncertain: bool = False) -> str:
    keep = cfg.get("figures", {}).get("keep_original_in_details", True)
    label = page_label(fig)
    if res is None:
        return image_link(fig.id, fig.image)
    if res.kind == DECOR:
        return ""  # logo, biểu tượng: bỏ khỏi sách (ảnh vẫn ở assets/ nếu cần xem lại)
    if res.kind == PHOTO:
        return render_photo(fig.id, fig.image, res.output if res.status == DESCRIBED else None,
                            label, cfg.get("photos", "describe"), output_dir, keep)
    if res.status != CONVERTED:
        return image_link(fig.id, fig.image)
    out = res.output.strip()
    # VLM lặp vô nghĩa ("```markdown\n> [!note]\n>\n>…", p1374): không có chữ nào thì giữ ảnh
    if not re.search(r"\w", re.sub(r"```\w*|<[^>]+>|\[![a-z]+\]", "", out)):
        return image_link(fig.id, fig.image)
    if res.format == "mermaid":
        body = f"```mermaid\n{out}\n```"
    elif res.format == "latex":
        body = f"$$\n{out.strip('$').strip()}\n$$"
    elif res.format == "html":
        body = re.sub(r"\n\s*\n", "\n", clean_html(out))
    elif res.format == "markdown":  # trang chép lại: HTML trong Markdown không được có dòng trống
        body = re.sub(r"<table\b.*?</table>", lambda m: re.sub(r"\n\s*\n", "\n", clean_html(m.group(0))), out,
                      flags=re.S)
    else:  # callout
        body = out
    if uncertain:
        # Trang có sơ đồ mà bản chép lại cả slide không qua kiểm tra: ảnh gốc hiện rõ, bản chuyển tự động
        # (hay sai cấu trúc/mũi tên) chỉ để trong khung gập, có cảnh báo.
        folded = "\n".join("> " + ln if ln else ">" for ln in body.splitlines())
        return (image_link(fig.id, fig.image) + f"\n\n> [!warning]- Bản chuyển tự động ({label}, có thể sai)\n"
                + folded)
    if keep:
        body += "\n\n" + original_block(fig.image, label)
    return body


def replace_slide_pages(raw: str, good: dict[int, dict]) -> str:
    """Thay nội dung các trang đã chép lại cả slide (giữ dấu trang); ảnh trang gốc để trong khung gập."""
    from .figures.slides import normalize_slide_headings

    parts = re.split(f"({PAGE_MARK_RE})", raw)
    # parts: [trước trang đầu, dấu, số trang, nội dung, dấu, số trang, nội dung, ...]
    out = [parts[0]]
    for i in range(1, len(parts), 3):
        mark, idx, body = parts[i], int(parts[i + 1]), parts[i + 2]
        s = good.get(idx)
        if s:
            body = ("\n\n" + normalize_slide_headings(s["output"]) + "\n\n"
                    + original_block(s["image"], f"slide PDF p.{idx + 1}") + "\n\n")
        out += [mark, body]
    return "".join(out)


_TABLE_SEP_RE = re.compile(r"^\|?[\s:|-]+\|[\s:|-]*$")


def _norm(text: str) -> str:
    import html as _html
    return re.sub(r"[^a-z0-9]", "", _html.unescape(re.sub(r"<[^>]+>", " ", text)).lower())


def strip_cloned_text(body: str, clone_html: str, mark: str | None = None, bag: bool = False,
                      outside: list[str] | None = None, rebuilt: bool = False) -> str:
    """Bỏ các dòng chữ của engine mà sơ đồ clone (SVG/bảng) đã chứa — tránh nội dung sơ đồ hiện hai lần
    (một lần trải phẳng, một lần trong hình). Giữ tiêu đề, dấu hình, dấu trang và chữ nằm ngoài sơ đồ.

    Một dòng coi là trùng khi ≥80% cặp từ liền nhau của nó (ghép không dấu cách, nên khớp cả chữ PDF
    thiếu dấu cách như "thefinancial") có trong chữ của bản clone; dòng 1–2 từ thì phải khớp nguyên dòng.
    `mark`: chèn vào chỗ dòng đầu tiên bị bỏ (vị trí sơ đồ trong trang), hoặc cuối trang nếu không bỏ dòng nào.
    `bag`: bảng dựng từ OCR — engine trải bảng theo thứ tự khác ("Intangible assets 23 388 Current assets…"), nên
    dòng có mọi từ/số đều nằm trong bảng cũng bị bỏ.
    `rebuilt`: bản clone dựng lại bảng engine đọc hỏng — bỏ bảng cũ khi ≥60% từ/số của nó có trong bản clone (phần
    còn lại là chữ OCR sai), và bỏ dòng chỉ gồm từ/số của bảng như `bag`.
    `outside`: các dòng chữ PDF nằm ngoài bản clone — dòng Markdown trùng chúng luôn được giữ."""
    target = _norm(clone_html)
    out_text = "".join(_norm(t) for t in outside or ())  # nối liền: đoạn nhiều dòng PDF vẫn khớp
    clone_words = set(re.findall(r"[a-z0-9]+", re.sub(r"<[^>]+>", " ", clone_html).lower()))
    table_words = clone_words if bag or rebuilt else set()
    text_words = set(re.findall(r"[a-z0-9]+", " ".join(re.findall(r">([^<]+)<", clone_html)).lower()))
    groups = {_norm(g) for g in re.findall(r"<g>(.*?)</g>|<text[^>]*>(.*?)</text>", clone_html)
              for g in g if g}  # chữ từng ô/dòng của bản clone
    lines = groups | {_norm(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", clone_html)}
    out: list[str] = []
    dropped_prev = False
    marked = mark is None

    def drop() -> None:
        nonlocal marked
        if not marked:
            out.extend(["", mark, ""])
            marked = True
    badge = re.compile(r"^(?:\d{1,2}\s+)+(?=[A-Za-z])")  # số thứ tự trong ô tròn/lục giác ("##### 1 7 Operating")
    for line in body.split("\n"):
        s = line.strip()
        full = re.sub(r"^#+\s*", "", s) if s.startswith("#") else ""
        label = badge.sub("", full)
        # Nhãn ngắn không số: chỉ cần có trong chữ clone. Tiêu đề có số ("3 Financing category") thì phải
        # trùng nguyên một ô — câu trong sơ đồ có thể chứa nó ("…or financing category", p872).
        # Tiêu đề dài: là phần đầu một ô (tên ô + nội dung ô cùng một khối chữ, p563 "Step 1: …").
        n = _norm(label)
        if label != full:
            hit = n in groups
        elif len(label.split()) > 4:
            hit = any(g.startswith(n) for g in groups)
        else:  # trùng nguyên một dòng/ô hoặc là đầu một ô — không tính khi chỉ lọt trong câu khác
            hit = n in lines or any(g.startswith(n) for g in groups)  # (p482 "…of initial measurement")
        if label and not re.match(r"(?i)(example|\d|[IVXL]+\.)", label) and len(n) >= 3 and hit:
            drop()
            continue  # nhãn trong sơ đồ bị engine coi là tiêu đề ("### Treatment:", "###### Note:")
        if not s or s.startswith(("#", "<!--")) or FIG_TOKEN_RE.search(s):
            out.append(line)
            dropped_prev = False if s else dropped_prev
            continue
        if _TABLE_SEP_RE.match(s):
            if not dropped_prev:
                out.append(line)
            continue
        words = [w for w in (_norm(w) for w in badge.sub("", re.sub(r"<[^>]+>", " ", s)).split()) if w]
        toks = re.findall(r"[a-z0-9]+", re.sub(r"<[^>]+>", " ", s).lower())
        # bảng engine mà mọi chữ/số đều có trong bản clone: bảng mất nhãn hàng đã dựng lại bằng SVG (p1002)
        words_in = table_words or (clone_words if s.startswith("<table") else set())
        if words_in and toks and all(t in words_in for t in toks) and any(t[0].isdigit() for t in toks):
            drop()
            dropped_prev = True
            continue
        if rebuilt and s.startswith("<table") and toks and sum(t in clone_words for t in toks) >= 0.6 * len(toks):
            drop()
            dropped_prev = True
            continue
        if len(words) >= 3:
            pairs = [a + b for a, b in zip(words, words[1:])]
            hits = sum(p in target for p in pairs)
            dup = hits >= 0.8 * len(pairs)
            if not dup and len(words) >= 8 and hits >= 0.5 * len(pairs):
                # chữ căn đều trong SVG bị tách thành từng từ/cụm, thứ tự lẫn (p1245): đủ mọi từ là trùng
                dup = sum(t in text_words for t in toks) >= 0.95 * len(toks)
        else:
            n = "".join(words)
            dup = len(n) >= 4 and n in target
        n_line = _norm(re.sub(r"^(?:[-*•▪❖]\s+|\d+\.\s+)", "", s))
        if dup and len(n_line) >= 4 and n_line in out_text:
            dup = False  # chữ này cũng nằm ngoài sơ đồ (gạch đầu dòng phía trên hình)
        if dup:
            drop()
            dropped_prev = True
            continue
        out.append(line)
        dropped_prev = False
    if not marked:
        out.extend(["", mark, ""])
    return "\n".join(out)


def _strip_layout_pages(raw: str, pages: dict[int, str], marks: dict[int, str] | None = None,
                        bags: set[int] | None = None, outside: dict[int, list[str]] | None = None,
                        rebuilt: set[int] | None = None) -> str:
    marks = marks or {}
    outside = outside or {}
    bags = bags or set()
    parts = re.split(PAGE_MARK_RE, raw)  # [trước trang đầu, số, nội dung, số, nội dung, ...]
    for i in range(1, len(parts) - 1, 2):
        idx = int(parts[i])
        if idx in pages:
            parts[i + 1] = strip_cloned_text(parts[i + 1], pages[idx], marks.get(idx), idx in bags,
                                              outside.get(idx), idx in (rebuilt or ()))
    out = [parts[0]]
    for i in range(1, len(parts) - 1, 2):
        out += [PAGE_MARK.format(parts[i]), parts[i + 1]]
    return "".join(out)


def render(work_dir: Path, output_dir: Path, cfg: dict, results: dict[str, FigureResult],
           book_name: str, slides: dict[int, dict] | None = None, layouts: dict[int, dict] | None = None) -> Path:
    raw = (work_dir / "book_raw.md").read_text(encoding="utf-8")
    figures = {f.id: f for f in load_figures(work_dir)}
    printed = json.loads((work_dir / "pages.json").read_text(encoding="utf-8"))
    pcfg = cfg.get("pages", {})
    slides = slides or {}
    layouts = layouts or {}
    # Trang clone bố cục (chữ lấy thẳng từ PDF) được ưu tiên hơn bản chép lại bằng VLM.
    good = {i: s for i, s in slides.items() if s.get("status") == "converted" and s.get("output") and i not in layouts}
    if good:
        raw = replace_slide_pages(raw, good)

    layout_fig: dict[int, str] = {}  # trang → hình (sơ đồ/bảng đầu tiên) được thay bằng bảng clone
    for fid in FIG_TOKEN_RE.findall(raw):
        f, r = figures.get(fid), results.get(fid)
        if f and r and f.page in layouts and f.page not in good and r.kind in LAYOUT_KINDS:
            layout_fig.setdefault(f.page, fid)
    # Sơ đồ vẽ bằng nét vector không có dấu hình trong chữ engine: đặt bản clone vào chỗ chữ của sơ đồ.
    vector = {p for p, lay in layouts.items() if lay.get("source") in ("vector", "scan") and p not in layout_fig and p not in good}
    vmark = "<!-- pdf2md:layout {} -->"
    if layout_fig or vector:
        raw = _strip_layout_pages(raw, {p: layouts[p]["html"] for p in set(layout_fig) | vector},
                                  {p: vmark.format(p) for p in vector},
                                  {p for p in vector if layouts[p].get("source") == "scan" and layouts[p].get("kind") == "table"},
                                  {p: layouts[p].get("outside") or [] for p in set(layout_fig) | vector},
                                  {p for p in vector if layouts[p].get("rebuilt")})
        for p in vector:
            raw = raw.replace(vmark.format(p), layouts[p]["html"] + "\n\n"
                              + original_block(layouts[p].get("image") or "", f"slide PDF p.{p + 1}"), 1)

    def fig_sub(m: re.Match) -> str:
        fid = m.group(1)
        fig = figures.get(fid)
        if not fig:
            return ""
        if fig.page in layout_fig and (r := results.get(fid)) is not None and r.kind in LAYOUT_KINDS:
            if layout_fig[fig.page] != fid:
                return ""  # bảng clone đã gồm cả trang sơ đồ
            lay = layouts[fig.page]
            return lay["html"] + "\n\n" + original_block(lay.get("image") or fig.image, f"slide PDF p.{fig.page + 1}")
        uncertain = fig.page in slides and fig.page not in good
        return render_figure(fig, results.get(fid), cfg, output_dir, uncertain=uncertain)

    def page_sub(m: re.Match) -> str:
        idx = int(m.group(1))
        return page_marker(idx, printed.get(str(idx)), pcfg.get("marker", "visible"),
                           pcfg.get("show_printed_number", True))

    md = FIG_TOKEN_RE.sub(fig_sub, raw)
    md = re.sub(PAGE_MARK_RE, page_sub, md)
    if pcfg.get("dedupe_headings", True):
        md = dedupe_headings(md)
    md = bullet_lists(md)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    out = output_dir / f"{book_name}.md"
    out.write_text(md, encoding="utf-8")
    return out
