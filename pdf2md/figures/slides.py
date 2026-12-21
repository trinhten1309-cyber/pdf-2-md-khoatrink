"""Bước 3f – Chép lại CẢ SLIDE cho các trang có sơ đồ/bảng/biểu đồ.

Vì sao: engine bố cục (MinerU) cắt slide thành mảnh – chữ trong các ô thành đoạn văn riêng, phần "hình"
chỉ còn khung, số thứ tự 01/02/03 và các dấu phép tính. VLM nhìn mảnh hình rời rạc nên vẽ sơ đồ vô nghĩa
("01 → 02 → 03", "Requirement → 1, 2, 3") hoặc sai nghĩa (lượt SBR cả sách p162: công thức giá trị ghi sổ
"Carrying amount = Fair value − … − …" thành "= … = … =", cost model mất hẳn).

Ở đây VLM nhìn ảnh toàn trang (bỏ cột "Your Notes") kèm lớp chữ PDF của trang và viết lại cả trang thành
Markdown: quan hệ trong sơ đồ → danh sách lồng nhau, công thức → một dòng có dấu, bước đánh số → danh sách
đánh số kèm nội dung. Kết quả chỉ được dùng khi qua kiểm tra (đủ chữ của trang, không có số/chữ bịa so với
lớp chữ PDF + OCR ảnh trang); không qua thì giữ chữ của engine và ảnh hình hiện rõ (xem merge.render).

Kết quả từng trang lưu ở `_work/slides/<trang từ 0>.json` để phiên bị ngắt chạy lại chỉ làm trang còn thiếu.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from ..engines.base import PAGE_MARK_RE
from . import prompts
from .convert import _PLACEHOLDER_RE, _tokens, clean_html, invented_numbers, invented_words
from .types import CALLOUT, CHART, DIAGRAM, PAGE, TABLE, Figure, FigureResult
from .vlm import extract_code

SLIDE_KINDS = {DIAGRAM, CHART, TABLE, CALLOUT}
MAX_INVENTED_WORDS_PAGE = 3


def slides_dir(work_dir: Path) -> Path:
    return work_dir / "slides"


def load_slides(work_dir: Path) -> dict[int, dict]:
    d = slides_dir(work_dir)
    if not d.exists():
        return {}
    out = {int(p.stem): json.loads(p.read_text(encoding="utf-8")) for p in d.glob("*.json")}
    for rec in out.values():
        if rec.get("output"):
            rec["output"] = pad_markdown_tables(rec["output"])  # bản chép của phiên trước
    return out


def slide_pages(figures: list[Figure], results: dict[str, FigureResult], kinds: set[str] | None = None) -> list[int]:
    """Trang (từ 0) có ít nhất một hình thuộc loại cần chép lại cả trang; bỏ trang đã chép lại kiểu PAGE."""
    kinds = kinds or SLIDE_KINDS
    want, done = set(), set()
    for f in figures:
        r = results.get(f.id)
        if r is None:
            continue
        if r.kind == PAGE:
            done.add(f.page)
        elif r.kind in kinds:
            want.add(f.page)
    return sorted(want - done)


_HARD_BREAK_RE = re.compile(r"\S {2,}$", re.M)


def messy_pages(raw: str, min_breaks: int = 6) -> set[int]:
    """Trang (từ 0) mà chữ của engine bị ngắt dòng vụn (ô chú thích, cột hẹp: "Does this   \nevidence support   ")
    — đọc rất khó dù không có hình (lượt SBR p34, p35, p44)."""
    parts = re.split(PAGE_MARK_RE, raw)
    return {int(parts[i]) for i in range(1, len(parts), 2)
            if len(_HARD_BREAK_RE.findall(parts[i + 1])) >= min_breaks}


def render_page_image(pdf: str | Path, index: int, out: Path, scale: float = 2.0) -> str:
    """Ảnh trang (JPEG); bỏ cột "Your Notes" bên phải nếu trang có (slide SAPP/ACCA). Trả lớp chữ của trang."""
    import pypdfium2 as pdfium  # type: ignore

    doc = pdfium.PdfDocument(str(pdf))
    page = doc[index]
    text = page.get_textpage().get_text_range()
    im = page.render(scale=scale).to_pil().convert("RGB")
    if "your notes" in text.lower():
        w, h = im.size
        im = im.crop((0, 0, int(w * 0.64), h))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=85)
    doc.close()
    return text


def ocr_coverage(code: str, ocr_text: str) -> tuple[float | None, list[str]]:
    """Tỉ lệ chữ OCR (từ ≥3 chữ cái, số ≥2 chữ số) có trong bản chép. OCR hay dính chữ ("themeasurementdate")
    nên so chuỗi con trên bản chép đã bỏ dấu cách/ký hiệu. None nếu OCR gần như không có chữ."""
    flat = re.sub(r"[^a-z0-9]", "", re.sub(r"<[^>]+>", " ", code).lower())
    toks = {re.sub(r"[^a-z0-9]", "", t.lower()) for t in re.findall(r"[A-Za-z]{3,}[A-Za-z0-9]*|\d[\d.,]*\d", ocr_text)}
    toks = {t for t in toks if len(t) >= 2}
    if len(toks) < 10:
        return None, []
    missing = sorted(t for t in toks if t not in flat)
    return 1 - len(missing) / len(toks), missing


def pad_markdown_tables(md: str) -> str:
    """Bảng Markdown có hàng nhiều ô hơn hàng tiêu đề: Obsidian bỏ các ô thừa, mất cả cột số (p571: tiêu đề 2 ô,
    dữ liệu 3 ô → mất cột "(15,100)…"). Thêm ô trống vào đầu hàng tiêu đề và hàng kẻ cho đủ số cột."""
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        if (i + 1 < len(lines) and lines[i].lstrip().startswith("|")
                and re.fullmatch(r"\s*\|?(\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*\|?\s*", lines[i + 1])):
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            block = lines[i:j]

            def cells(row: str) -> list[str]:
                return row.strip().strip("|").split("|")

            width = max(len(cells(r)) for r in block[2:]) if j > i + 2 else 0
            head = cells(block[0])
            if width > len(head):
                extra = width - len(head)
                block[0] = "|" + "|".join([" "] * extra + head) + "|"
                block[1] = "|" + "|".join(["---"] * width) + "|"
            out += block
            i = j
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def lost_numbers(ocr_text: str, code: str) -> list[str]:
    """Số (≥2 chữ số) OCR đọc được trên ảnh trang mà bản chép không có. Bỏ số 0 đứng đầu: "$'000" (đơn vị) và
    huy hiệu "01", "02" không phải số liệu. Số OCR đọc thiếu một chữ số ("$100,00" của "$100,000") vẫn tính là có
    khi bản chép có số dài hơn một chữ số bắt đầu bằng nó."""
    def nums(text: str) -> set[str]:
        flat = re.sub(r"(?<=\d)[,.](?=\d)", "", re.sub(r"<[^>]+>", " ", text))
        return {n.lstrip("0") for n in re.findall(r"\d+", flat)}

    have = nums(code)
    return sorted(n for n in nums(ocr_text) - have
                  if len(n) >= 2 and not any(len(h) == len(n) + 1 and h.startswith(n) for h in have))


def scan_number_ok(num: str, code: str) -> bool:
    """Số bản chép có mà OCR phụ của ảnh trang không đọc ra, nhưng không phải số liệu bịa: đơn vị "$000",
    số hiệu chuẩn mực ("IAS 16"; chữ I mờ thì OCR/VLM đọc "lAS", "AS 16") và phân số tháng xếp chồng ("x 6/12", p385)."""
    if not num.strip("0"):
        return True
    n = re.escape(num)
    if re.search(rf"\b(?:I?AS|IFRS|IFRIC|SIC)\s?{n}\b", code):
        return True
    return num == "12" and re.search(r"\b(?:[1-9]|1[0-2])\s?/\s?12\b", code) is not None


def trouble_scan_pages(raw: str, ocr_pages: set[int], scan_lines: dict[str, list[dict]]) -> set[int]:
    """Trang ảnh (từ 0) mà chữ MinerU dễ sai nhất, nên chép lại cả trang bằng VLM (bản chép vẫn được soát với
    OCR phụ): có bảng (bảng không khung hay lệch hàng: p571, p584, p1039), có bảng số dựng được từ dòng OCR, hoặc
    có chỗ engine tô `==…==` kém tin cậy (chữ nhỏ đọc thành rác: p188, p385)."""
    from ..ocrfill import table_from_lines

    parts = re.split(PAGE_MARK_RE, raw)
    bodies = {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    out = set()
    for idx in ocr_pages:
        body = bodies.get(idx, "")
        lines = [dict(ln) for ln in scan_lines.get(str(idx), []) if not ln.get("edge")]
        if "<table" in body or re.search(r"==[^=\n]+==", body) or (lines and table_from_lines(lines)):
            out.add(idx)
    return out


def slide_problem(code: str, page_text: str, ocr_text: str | None, min_coverage: float = 0.8,
                  extra_ref: str = "") -> str | None:
    """Lý do không dùng được bản chép lại; None nếu đạt. `extra_ref`: chữ khác của trang (header/footer OCR) —
    không bắt buộc phải chép nhưng chép thì không tính là bịa."""
    if not code.strip():
        return "câu trả lời rỗng"
    if "```mermaid" in code or code.lstrip().startswith(("flowchart", "graph ")):
        return "không dùng Mermaid: viết quan hệ của sơ đồ thành danh sách lồng nhau"
    if _PLACEHOLDER_RE.search(code):
        return "câu trả lời chép nguyên mẫu trong prompt"
    ref = _tokens(page_text)
    if len(ref) >= 10:
        coverage = len(ref & _tokens(code)) / len(ref)
        if coverage < min_coverage:
            missing = sorted(ref - _tokens(code))[:15]
            return f"thiếu {1 - coverage:.0%} chữ của trang, vd: {', '.join(missing)}"
    elif ocr_text:  # trang scan/ảnh: không có lớp chữ → so với chữ OCR của ảnh trang
        coverage, missing = ocr_coverage(code, ocr_text)
        if coverage is not None and coverage < min_coverage:
            return f"thiếu {1 - coverage:.0%} chữ OCR của trang, vd: {', '.join(missing[:15])}"
        lost = lost_numbers(ocr_text, code)
        if lost:  # số liệu là phần không được mất (p594: bản chép bỏ "148")
            return f"thiếu số có trong ảnh trang: {', '.join(lost[:15])}"
    reference = page_text + "\n" + (ocr_text or "") + "\n" + extra_ref
    nums = invented_numbers(code, reference)
    if ocr_text and not page_text.strip():
        nums = [n for n in nums if not scan_number_ok(n, code)]
    if nums:
        return f"có số không có trong trang: {', '.join(nums[:10])}"
    words = invented_words(code, reference)
    if ocr_text and not page_text.strip():  # OCR ảnh hay dính chữ ("propertyplantandequipment"): tìm chuỗi con
        flat = re.sub(r"[^a-z0-9]", "", reference.lower())
        words = [w for w in words if re.sub(r"[^a-z0-9]", "", w.lower()) not in flat]
    if len(words) >= MAX_INVENTED_WORDS_PAGE:
        return f"có chữ không có trong trang: {', '.join(words[:12])} — không thêm tên nhóm, nhãn, mô tả biểu tượng"
    return None


def convert_slide(vlm, image: str, page_text: str, ocr_text: str | None, label: str, max_retries: int,
                  min_coverage: float, extra_ref: str = "") -> dict:
    original = prompts.render("slide", page=label, page_text=page_text[:6000])
    prompt = original
    res: dict = {"status": "failed", "errors": [], "attempts": 0}
    for attempt in range(max_retries + 1):
        res["attempts"] = attempt + 1
        answer = vlm.ask(image, prompt, max_new_tokens=4096)
        _lang, code = extract_code(answer)
        code = pad_markdown_tables(clean_html(code))
        err = slide_problem(code, page_text, ocr_text, min_coverage, extra_ref)
        if err is None:
            res.update(status="converted", output=code.strip())
            return res
        res["errors"].append(f"lần {attempt + 1}: {err}")
        res["rejected"] = code.strip()  # giữ bản chép bị loại: soát lại bằng CPU khi sửa bước kiểm (recheck_failed)
        prompt = prompts.render("retry", error=err, previous=answer[:4000], original=original)
    return res


def process_slides(cfg: dict, figures: list[Figure], results: dict[str, FigureResult], output_dir: Path,
                   work_dir: Path, get_vlm: Callable[[], object], word_counter=None,
                   deadline: float | None = None) -> dict[int, dict]:
    scfg = cfg.get("slides", {})
    done = load_slides(work_dir)
    if not scfg.get("enabled", True) or not cfg.get("input_pdf"):
        return done
    pages = set(slide_pages(figures, results, set(scfg.get("kinds") or SLIDE_KINDS)))
    raw_path = work_dir / "book_raw.md"
    if scfg.get("messy_min_breaks") and raw_path.exists():
        page_kind = {f.page for f in figures if (r := results.get(f.id)) is not None and r.kind == PAGE}
        pages |= messy_pages(raw_path.read_text(encoding="utf-8"), int(scfg["messy_min_breaks"])) - page_kind
    cached = work_dir / "ocr_lines.json"  # dòng OCR trang ảnh (bước vá dòng), bỏ header/footer
    scan_lines = json.loads(cached.read_text(encoding="utf-8")) if cached.exists() else {}
    listed = work_dir / "ocr_pages.json"
    if scfg.get("scan_trouble", True) and listed.exists() and raw_path.exists():
        pages |= trouble_scan_pages(raw_path.read_text(encoding="utf-8"),
                                    set(json.loads(listed.read_text(encoding="utf-8"))), scan_lines)
    from .layout import good_layouts
    layouts = good_layouts(work_dir)
    pages = sorted(pages - set(layouts))  # trang đã clone bố cục (CPU) không cần VLM
    if scfg.get("compare_scan"):  # chạy thử: chép lại cả trang sơ đồ ảnh đã clone bằng OpenCV để so hai cách
        pages = sorted(set(pages) | {p for p, r in layouts.items() if r.get("source") == "scan"})
    only = scfg.get("only_pages")
    if only:
        pages = [p for p in pages if p + 1 in set(only)]
    todo = [p for p in pages if p not in done or (scfg.get("retry_failed") and done[p].get("status") != "converted")]
    print(f"Slide: {len(pages)} trang có sơ đồ/bảng/biểu đồ hoặc chữ ngắt dòng vụn, {len(todo)} cần chép lại",
          flush=True)
    sdir = slides_dir(work_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    # Trang ảnh: chữ MinerU của trang là lần đọc thứ hai — chữ có trong đó không tính là bịa (OCR phụ bỏ sót cả
    # dòng đầu p385). Chỉ thêm vào tham chiếu "không bịa", không thành chữ bắt buộc phải chép.
    engine: dict[int, str] = {}
    if raw_path.exists() and scan_lines:
        parts = re.split(PAGE_MARK_RE, raw_path.read_text(encoding="utf-8"))
        engine = {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)
                  if parts[i + 1] and parts[i] in scan_lines}
    # bản chép bị loại lần trước: kiểm lại bằng bước kiểm hiện tại (CPU, không gọi VLM)
    for idx in [p for p in pages if done.get(p, {}).get("status") == "failed" and done[p].get("rejected")]:
        rec = done[idx]
        lines = scan_lines.get(str(idx)) or []
        ocr = " ".join(ln["text"] for ln in lines if not ln.get("edge")) if lines else None
        extra = " ".join(ln["text"] for ln in lines if ln.get("edge")) + " " + engine.get(idx, "")
        page_text = render_page_image(cfg["input_pdf"], idx, output_dir / rec["image"], float(scfg.get("scale", 2.0)))
        if slide_problem(rec["rejected"], page_text, ocr, float(scfg.get("min_coverage", 0.8)), extra) is None:
            rec.update(status="converted", output=rec.pop("rejected"), rechecked=True)
            (sdir / f"{idx}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            if idx in todo:
                todo.remove(idx)
            print(f"  trang {idx + 1}: bản chép bị loại trước đây nay đạt khi kiểm lại", flush=True)
    t0 = time.time()
    for i, idx in enumerate(todo, 1):
        if deadline is not None and time.time() > deadline:
            print(f"Hết thời gian cho phép: dừng ở {i - 1}/{len(todo)} trang. Chạy lại để làm tiếp.", flush=True)
            break
        rel = f"assets/slide_p{idx + 1:04d}.jpg"
        t_page = time.time()
        try:
            page_text = render_page_image(cfg["input_pdf"], idx, output_dir / rel, float(scfg.get("scale", 2.0)))
            lines = scan_lines.get(str(idx)) or []
            ocr = " ".join(ln["text"] for ln in lines if not ln.get("edge")) if lines else None
            extra = " ".join(ln["text"] for ln in lines if ln.get("edge")) + " " + engine.get(idx, "")
            if ocr is None and word_counter is not None:
                ocr = word_counter.text(str(output_dir / rel))
            res = convert_slide(get_vlm(), str(output_dir / rel), page_text, ocr, f"PDF {idx + 1}",
                                int(scfg.get("max_retries", 1)), float(scfg.get("min_coverage", 0.8)), extra)
        except Exception as exc:  # noqa: BLE001 - lỗi một trang không dừng cả sách; không lưu → lần sau thử lại
            print(f"  lỗi slide trang {idx + 1}: {exc!r}", flush=True)
            continue
        res.update(image=rel, seconds=round(time.time() - t_page, 1))
        (sdir / f"{idx}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        done[idx] = res
        if i % 10 == 0 or i == len(todo):
            rate = (time.time() - t0) / i
            ok = sum(1 for p in pages if done.get(p, {}).get("status") == "converted")
            print(f"  {i}/{len(todo)} trang, {rate:.1f}s/trang, đạt {ok}, còn ~{rate * (len(todo) - i) / 60:.0f} phút",
                  flush=True)
    return done


_HEADING_RE = re.compile(r"^(#{1,6})\s", re.M)


def normalize_slide_headings(md: str) -> str:
    """Tiêu đề slide bắt đầu từ cấp 2 (cấp 1 dành cho tên chương của cả sách)."""
    levels = [len(m.group(1)) for m in _HEADING_RE.finditer(md)]
    if not levels or min(levels) >= 2:
        return md
    shift = 2 - min(levels)
    return _HEADING_RE.sub(lambda m: "#" * min(6, len(m.group(1)) + shift) + " ", md)
