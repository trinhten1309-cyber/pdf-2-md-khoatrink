"""Bước 3 – Phân loại (3a), chuyển đổi (3b), kiểm tra (3c), thử lại / giữ ảnh (3d),
ảnh chụp (3e).

Kết quả mỗi hình lưu ngay vào `_work/figures/results/<ID>.json`, nên phiên bị ngắt
thì chạy lại chỉ xử lý các hình còn thiếu. Chỉ lưu kết quả xử lý trọn vẹn (kể cả
"VLM trả sai, giữ ảnh"); lỗi bất ngờ (hết bộ nhớ GPU, mất mạng…) chỉ ghi vào
`_work/figures/errors.jsonl` để lần chạy sau thử lại hình đó. Nạp VLM thất bại thì
dừng cả bước thay vì thử lại cho từng hình. Sửa `overrides.yaml` rồi chạy lại bước
này: hình nào có loại ghi đè khác với kết quả đã lưu sẽ được xử lý lại.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from . import prompts
from .classify import ask_checklist, classify
from .signals import WordCounter, count_words, horizontal_ink_ratio, image_features
from .types import (CHART, CONVERTED, DECOR, DESCRIBED, DIAGRAM, FAILED, FORMULA, KEEP, KEPT, PAGE, PHOTO,
                    Figure, FigureResult)
from .validate import MERMAID_TYPES, validate
from .vlm import extract_code

LANG_TO_FORMAT = {"html": "html", "mermaid": "mermaid", "latex": "latex", "tex": "latex",
                  "math": "latex", "markdown": "callout", "md": "callout"}
MAX_CONSECUTIVE_ERRORS = 5
MAX_INVENTED_WORDS = 2  # từ 2 từ không có trong hình/trang trở lên → coi là bịa (thử lại, rồi giữ ảnh/chép chữ)  # lỗi bất ngờ liên tiếp: nhiều khả năng lỗi môi trường, dừng lại


class VLMLoadError(RuntimeError):
    """Không nạp được VLM: dừng bước hình, không lưu kết quả cho hình nào."""


MAX_TOKENS = {"table": 4096, "chart": 3072, "diagram": 3072, "formula": 1024, "callout": 2048}
# Câu trả lời không cần dài hơn nhiều so với số chữ trong hình: giới hạn để VLM không lặp vô tận
# (lượt thử SBR: 2048+ token thẻ <div> lồng nhau cho một hình chỉ có dòng kẻ, ~5 phút/hình).
TOKENS_BASE, TOKENS_PER_WORD = 384, 24
_NOT_A_FIGURE_RE = re.compile(r"\b(not|no)\s+(a\s+)?(diagram|table|chart|formula|figure)\b", re.I)
# VLM chép nguyên mẫu "Answer format" trong prompt (lượt SBR cả sách p1072: "<p>One-sentence summary.</p>"
# kèm bảng số bịa 100/150/200 cho một hình quạt chỉ có 01/02/03).
_PLACEHOLDER_RE = re.compile(r"one-sentence summary|<p>\s*(?:…|\.\.\.)\s*</p>|^[>\s]*content\.\.\.\s*$|^[>\s]*\[!note\]\s*title\s*$",
                             re.I | re.M)


def token_budget(kind: str, words: int | None) -> int:
    cap = MAX_TOKENS.get(kind, 2048)
    if words is None:
        return cap
    return min(cap, TOKENS_BASE + TOKENS_PER_WORD * words)


def is_blank_lines(image: str, feats, words: int | None) -> bool:
    """Vùng để trống cho người học viết (dòng kẻ, dòng chấm, khung "Your Notes"): xám, rất ít màu,
    nền phẳng, gần như không có chữ, và gần như toàn bộ nét là đường ngang (sơ đồ có nét dọc)."""
    if feats is None or words is None or words > 2:
        return False
    if not (feats.is_grayscale and feats.n_colors <= 8 and feats.flat_ratio >= 0.6):
        return False
    return horizontal_ink_ratio(image) >= 0.93


def _visible_text(code: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", code)).strip()


def guess_format(lang: str, code: str, kind: str) -> str:
    if lang in LANG_TO_FORMAT:
        return LANG_TO_FORMAT[lang]
    s = code.lstrip()
    if s.startswith("<"):
        return "html"
    if s.startswith(MERMAID_TYPES):
        return "mermaid"
    if s.startswith(">"):
        return "callout"
    if kind == FORMULA:
        return "latex"
    return "html"


def results_dir(work_dir: Path) -> Path:
    return work_dir / "figures" / "results"


def load_results(work_dir: Path) -> dict[str, FigureResult]:
    out = {}
    d = results_dir(work_dir)
    if d.exists():
        for p in d.glob("*.json"):
            out[p.stem] = FigureResult(**json.loads(p.read_text(encoding="utf-8")))
    return out


def save_result(work_dir: Path, res: FigureResult) -> None:
    d = results_dir(work_dir)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{res.id}.json.tmp"
    tmp.write_text(json.dumps(res.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(d / f"{res.id}.json")


def log_error(work_dir: Path, fig_id: str, exc: BaseException) -> None:
    d = work_dir / "figures"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "errors.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": fig_id, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "error": repr(exc)}, ensure_ascii=False) + "\n")


def _free_gpu_memory() -> None:
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ trang bị nhận nhầm thành hình

class PageTexts:
    """Kích thước (pt) và lớp chữ của từng trang trong PDF đầu vào (pypdfium2, đi kèm marker-pdf)."""

    def __init__(self, pdf: str | Path | None):
        self.pdf = pdf
        self._doc = None
        self._cache: dict[int, tuple[float, float, str] | None] = {}

    def get(self, page: int) -> tuple[float, float, str] | None:
        if page in self._cache:
            return self._cache[page]
        info = None
        try:
            if self._doc is None and self.pdf and str(self.pdf).lower().endswith(".pdf"):
                import pypdfium2 as pdfium  # type: ignore

                self._doc = pdfium.PdfDocument(str(self.pdf))
            if self._doc is not None and 0 <= page < len(self._doc):
                pg = self._doc[page]
                w, h = pg.get_size()
                info = (w, h, pg.get_textpage().get_text_range())
        except Exception:  # noqa: BLE001 - không đọc được thì coi như không có lớp chữ
            info = None
        self._cache[page] = info
        return info


_TOKEN_RE = re.compile(r"[A-Za-zÀ-ỹ]{3,}|\d[\d,.]*\d|\d{2,}")
_IGNORE_TOKENS = {"your", "notes"}


def _tokens(text: str) -> set[str]:
    text = re.sub(r"<[^>]+>", " ", text)
    return {t.lower().replace(",", "").rstrip(".") for t in _TOKEN_RE.findall(text)} - _IGNORE_TOKENS


def check_page_output(output: str, page_text: str, min_coverage: float = 0.85) -> tuple[bool, str]:
    """Bản chép trang phải giữ gần hết chữ của lớp chữ PDF và không có số nào ngoài lớp chữ."""
    ref, out = _tokens(page_text), _tokens(output)
    if not ref:
        return False, "lớp chữ PDF rỗng"
    coverage = len(ref & out) / len(ref)
    invented = sorted(t for t in out - ref if t[0].isdigit())
    if invented:
        return False, f"có số không có trong trang: {', '.join(invented[:10])}"
    if coverage < min_coverage:
        missing = sorted(ref - out)[:15]
        return False, f"thiếu {1 - coverage:.0%} chữ của trang, vd: {', '.join(missing)}"
    return True, ""


# Cho phép đơn vị dính sau ("$26.6m", "1.5x"); không cho dính trước (id "B12", màu "#333").
_OUT_NUM_RE = re.compile(r"(?<![A-Za-z#_\d.,])\d[\d,.]*\d|(?<![A-Za-z#_\d.,])\d{2,}")
_STYLE_LINE_RE = re.compile(r"^\s*(?:style|classDef|linkStyle|class)\s.*$", re.M)
_CSS_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?(?:px|pt|em|rem|%)|\b(?:style|width|height|colspan|rowspan)"
                     r"\s*=\s*(?:\"[^\"]*\"|'[^']*'|\S+)", re.I)


_MERMAID_LABEL_RE = re.compile(r'(\[)"(.*?)"(\])|(\()"(.*?)"(\))|(\{)"(.*?)"(\})')


def fix_mermaid(code: str) -> str:
    """Sửa lỗi cú pháp Mermaid hay gặp của VLM: dấu " lồng trong nhãn (A["the \\"normal\\" level"]) → #quot;."""
    code = code.replace('\\"', "#quot;")

    def fix(m: re.Match) -> str:
        g = m.groups()
        i = 0 if g[0] else 3 if g[3] else 6
        o, inner, c = g[i:i + 3]
        return f'{o}"{inner.replace(chr(34), "#quot;")}"{c}'

    return _MERMAID_LABEL_RE.sub(fix, code)


_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>")
_KEEP_ATTR_RE = re.compile(r"\b(rowspan|colspan)\s*=\s*[\"']?(\d+)[\"']?", re.I)


def clean_html(code: str) -> str:
    """HTML trơn: bỏ mọi thuộc tính trang trí (style, class, màu, độ rộng, căn lề) trên mọi thẻ, chỉ giữ
    rowspan/colspan của ô bảng. Màu tự đặt làm chữ không đọc được trên giao diện tối của Obsidian (SBR p91)."""
    def tag(m: re.Match) -> str:
        close, name, attrs = m.groups()
        if close:
            return f"</{name.lower()}>"
        keep = "".join(f' {k.lower()}="{v}"' for k, v in _KEEP_ATTR_RE.findall(attrs)
                       if name.lower() in ("td", "th") and v != "1")
        selfclose = "/" if attrs.rstrip().endswith("/") else ""
        return f"<{name.lower()}{keep}{selfclose}>"
    return _TAG_RE.sub(tag, code)


def _strip_styling(code: str) -> str:
    """Bỏ phần trang trí (style/classDef Mermaid, màu, kích thước, thuộc tính HTML) trước khi đếm số."""
    return _CSS_RE.sub(" ", _STYLE_LINE_RE.sub(" ", code))


def _num_key(tok: str) -> str:
    return re.sub(r"[^\d]", "", tok)


def invented_numbers(output: str, reference: str) -> list[str]:
    """Số (≥ 2 chữ số) trong câu trả lời mà không có trong chữ tham chiếu (OCR của hình + lớp chữ trang).

    So theo chữ số thuần (bỏ dấu , . ) để "1,200" ≙ "1200"; số một chữ số bỏ qua (nhãn bước 1, 2, 3).
    """
    ref = {_num_key(t) for t in _tokens(reference) if t[0].isdigit()}
    ref_digits = " ".join(ref)
    out = sorted({t.replace(",", "").rstrip(".") for t in _OUT_NUM_RE.findall(_strip_styling(output))})
    return [t for t in out if _num_key(t) not in ref and f" {_num_key(t)} " not in f" {ref_digits} "]


def text_layer_markdown(page_text: str) -> str:
    """Phương án cuối: chữ của lớp chữ PDF, mỗi dòng một dòng (bỏ dòng 'Your Notes'/số trang)."""
    lines = []
    for ln in page_text.splitlines():
        ln = ln.strip()
        if not ln or re.fullmatch(r"(?:\d+\s*)?your notes(?:\s*\d+)?|\d{1,4}", ln, re.I):
            continue
        lines.append(ln)
    return "  \n".join(lines)


def convert_page(vlm, image: str, fig: Figure, page_text: str, max_retries: int, res: FigureResult) -> None:
    label = fig.printed_page or f"PDF {fig.page + 1}"
    original = prompts.render("page", page=label, page_text=page_text[:6000])
    prompt = original
    for attempt in range(max_retries + 1):
        res.attempts = attempt + 1
        answer = vlm.ask(image, prompt, max_new_tokens=4096)
        _lang, code = extract_code(answer)
        ok, err = check_page_output(code, page_text)
        res.signals.setdefault("validators", []).append("page_text")
        if ok:
            res.status, res.output, res.format = CONVERTED, code, "markdown"
            return
        res.errors.append(f"lần {attempt + 1} (page): {err}")
        prompt = prompts.render("retry", error=err, previous=answer[:4000], original=original)
    # Không tin được bản VLM: dùng nguyên lớp chữ PDF (đúng chữ, mất bố cục) + ảnh gốc để đối chiếu.
    res.status, res.output, res.format = CONVERTED, text_layer_markdown(page_text), "markdown"
    res.signals["fallback"] = "text_layer"


def classify_by_size(image: str, fig: Figure, fcfg: dict, page_texts: PageTexts | None) -> tuple[str | None, dict]:
    """DECOR (logo, biểu tượng nhỏ) hoặc PAGE (cả trang có chữ bị nhận thành hình); None nếu không phải."""
    from PIL import Image

    with Image.open(image) as im:
        w, h = im.size
    info = {"size": [w, h]}
    if max(w, h) < int(fcfg.get("min_side_px", 160)) or w * h < int(fcfg.get("min_area_px", 20000)) \
            or min(w, h) < int(fcfg.get("min_short_side_px", 40)):
        return DECOR, info
    pt = page_texts.get(fig.page) if page_texts else None
    if pt:
        pw, ph, text = pt
        scale = float(fcfg.get("engine_image_dpi", 192)) / 72
        ratio = float(fcfg.get("full_page_ratio", 0.8))
        n_words = len(re.findall(r"[A-Za-zÀ-ỹ]{2,}", text))
        info["page_words"] = n_words
        if w >= ratio * pw * scale and h >= ratio * ph * scale \
                and n_words >= int(fcfg.get("page_text_min_words", 25)):
            return PAGE, info
    return None, info


_WORD_RE = re.compile(r"[A-Za-zÀ-ỹ]{4,}")
# Từ khoá cú pháp Mermaid/HTML/callout, không phải nội dung hình.
_SYNTAX_WORDS = {"flowchart", "graph", "subgraph", "classdef", "class", "style", "linkstyle", "direction",
                 "fill", "stroke", "width", "color", "dasharray", "circle", "note", "abstract", "example",
                 "important", "info", "tip", "quote", "table", "thead", "tbody", "colspan", "rowspan", "align",
                 "center", "left", "right", "middle", "bold", "font", "weight", "solid", "dashed", "none",
                 "shape", "rect", "round", "rounded", "diamond", "sequencediagram", "mindmap", "root",
                 "pie", "title", "timeline", "quadrantchart", "block", "columns", "space"}


_MERMAID_TEXT_RE = re.compile(r'"([^"]*)"|\|([^|]*)\||\[([^\]"]*)\]|\(([^)"]*)\)|\{([^}"]*)\}')


def _content_text(code: str) -> str:
    """Phần chữ người đọc thấy: nhãn Mermaid (không tính id nút "hasJointControl", từ khoá), ô bảng HTML;
    bỏ câu tóm tắt <p>…</p> của biểu đồ (lời diễn giải theo yêu cầu prompt, không phải chữ chép từ hình)."""
    code = _strip_styling(code)
    first = code.lstrip().split("\n", 1)[0].strip()
    if first.startswith(MERMAID_TYPES):
        code = " ".join(" ".join(g for g in m.groups() if g) for m in _MERMAID_TEXT_RE.finditer(code))
    code = re.sub(r"<p>.*?</p>", " ", code, flags=re.S)
    return re.sub(r"<[^>]+>", " ", code)


def invented_words(output: str, reference: str) -> list[str]:
    """Từ (≥ 4 chữ cái) trong câu trả lời không có trong chữ tham chiếu (OCR hình + lớp chữ trang).

    So khớp chuỗi con trên chữ tham chiếu đã bỏ khoảng trắng (OCR hay dính chữ: "Fairvaluelesscosts"),
    chấp nhận biến thể số nhiều / -ed / -ing. Lượt SBR p28: VLM tự viết cả quy trình "Audit planning
    and ethical review → Identify the ethical issue" không có trong hình."""
    ref = re.sub(r"[^a-zà-ỹ]", "", reference.lower())
    out = set()
    for w in _WORD_RE.findall(_content_text(output)):
        lw = w.lower()
        if lw in _SYNTAX_WORDS:
            continue
        stems = {lw, re.sub(r"(es|s|ed|ing|ly)$", "", lw), lw[:-1]}
        if not any(len(st) >= 4 and st in ref for st in stems):
            out.add(lw)
    return sorted(out)


MIN_IMAGE_COVERAGE = 0.6
_OCR_WORD_RE = re.compile(r"[A-Za-zÀ-ỹ]{4,}")


def missing_image_words(code: str, image_text: str | None, min_words: int = 12) -> tuple[float, list[str]] | None:
    """Tỉ lệ chữ OCR của hình (từ ≥ 4 chữ cái) có mặt trong câu trả lời, và các từ thiếu. None nếu hình ít
    chữ. So khớp chuỗi con trên câu trả lời đã bỏ khoảng trắng vì OCR hay dính chữ. Lượt SBR p196: luồng 4
    hàng + dòng thời gian bị "chart" tóm thành bảng 3 dòng, mất gần hết chữ mà không bị loại."""
    if not image_text:
        return None
    words = {w.lower() for w in _OCR_WORD_RE.findall(image_text)} - _IGNORE_TOKENS
    if len(words) < min_words:
        return None
    out = re.sub(r"[^a-zà-ỹ]", "", re.sub(r"<[^>]+>", " ", _strip_styling(code)).lower())
    missing = sorted(w for w in words if w not in out)
    return 1 - len(missing) / len(words), missing


def output_problem(code: str, ref_text: str | None, image_text: str | None = None) -> str | None:
    """Lỗi nội dung không phụ thuộc định dạng: chép mẫu trong prompt, số/chữ không có trong hình/trang,
    hoặc bỏ sót nhiều chữ của hình."""
    if _PLACEHOLDER_RE.search(code):
        return "câu trả lời chép nguyên mẫu trong prompt (vd 'One-sentence summary'), không phải nội dung hình"
    cov = missing_image_words(code, image_text)
    if cov and cov[0] < MIN_IMAGE_COVERAGE:
        return (f"thiếu {1 - cov[0]:.0%} chữ của hình, vd: {', '.join(cov[1][:12])} — chép đủ mọi chữ trong hình, "
                "không tóm tắt")
    if ref_text:
        inv = invented_numbers(code, ref_text)
        if inv:
            return f"có số không có trong hình: {', '.join(inv[:10])} — chỉ chép số in trong hình, không tự đặt số"
        words = invented_words(code, ref_text)
        if len(words) >= MAX_INVENTED_WORDS:
            return (f"có chữ không có trong hình: {', '.join(words[:12])} — chỉ chép chữ in trong hình, "
                    "không tự đặt tên nhóm/nhãn/bước")
    return None


def convert_structured(vlm, image: str, fig: Figure, kind: str, max_retries: int,
                       res: FigureResult, image_words: int | None = None,
                       ref_text: str | None = None, image_text: str | None = None) -> None:
    """3b–3d: gọi VLM theo prompt của loại hình, kiểm tra, thử lại khi lỗi."""
    label = fig.printed_page or f"PDF {fig.page + 1}"
    original = prompts.render(kind, page=label, context_before=fig.context_before,
                              context_after=fig.context_after)
    prompt = original
    for attempt in range(max_retries + 1):
        res.attempts = attempt + 1
        answer = vlm.ask(image, prompt, max_new_tokens=token_budget(kind, image_words))
        lang, code = extract_code(answer)
        fmt = guess_format(lang, code, kind)
        if fmt == "mermaid":
            code = fix_mermaid(code)
        ok, err, method = validate(fmt, code, kind)
        res.signals.setdefault("validators", []).append(method)
        if ok and fmt != "mermaid" and (_NOT_A_FIGURE_RE.search(code) or not _visible_text(code)):
            ok, err = False, "câu trả lời không có nội dung của hình"
        if ok and image_words is not None and image_words < 5 and len(_tokens(code)) > 40:
            # Hình gần như không có chữ mà câu trả lời rất dài: VLM chép phần văn bản xung quanh.
            ok, err = False, "hình gần như không có chữ nhưng câu trả lời dài: không chép văn bản xung quanh"
        if ok:
            problem = output_problem(code, ref_text, image_text)
            if problem:
                ok, err = False, problem
                res.signals.setdefault("validators", []).append("grounding")
        if ok:
            res.status, res.output, res.format = CONVERTED, code, fmt
            return
        res.errors.append(f"lần {attempt + 1} ({fmt}): {err}")
        prompt = prompts.render("retry", error=err, previous=answer[:4000], original=original)
    if kind in (DIAGRAM, CHART) and (image_words or 0) >= 5 and transcribe_text(vlm, image, fig, label, res,
                                                                                image_words, ref_text, image_text):
        return
    res.status = FAILED  # 3d: vẫn lỗi thì GIỮ ẢNH


def transcribe_text(vlm, image: str, fig: Figure, label: str, res: FigureResult, image_words: int | None,
                    ref_text: str | None, image_text: str | None = None) -> bool:
    """Phương án cuối cho sơ đồ có chữ mà không chuyển được: chép chữ thành callout để không mất chữ
    (lượt SBR cả sách: 11 sơ đồ Mermaid sai cú pháp → giữ ảnh, mất cả đoạn chữ, vd p802 độ phủ 11%)."""
    res.attempts += 1
    answer = vlm.ask(image, prompts.render("transcribe", page=label, context_before=fig.context_before,
                                           context_after=fig.context_after),
                     max_new_tokens=token_budget("callout", image_words))
    _lang, code = extract_code(answer)
    ok, err, method = validate("callout", code, "callout")
    res.signals.setdefault("validators", []).append(method)
    if ok:
        err = output_problem(code, ref_text, image_text) or ""
        ok = not err
    if ok:
        res.status, res.output, res.format = CONVERTED, code, "callout"
        res.signals["fallback"] = "transcribe"
        return True
    res.errors.append(f"chép chữ (callout): {err}")
    return False


def process_figure(fig: Figure, output_dir: Path, cfg: dict, get_vlm: Callable,
                   override: str | None, word_counter: WordCounter | None,
                   page_texts: PageTexts | None = None) -> FigureResult:
    fcfg = cfg.get("figures", {})
    image = str(output_dir / fig.image)
    res = FigureResult(id=fig.id, kind=KEEP, status=KEPT)
    words = None
    image_text = None
    size_kind, size_info = classify_by_size(image, fig, fcfg, page_texts) if not override else (None, {})

    if override:
        res.kind, res.source = override, "override"
    elif size_kind:
        res.kind, res.signals = size_kind, size_info
    else:
        try:
            feats = image_features(image)
        except Exception as exc:  # noqa: BLE001
            feats = None
            res.errors.append(f"không tính được đặc trưng ảnh: {exc}")
        words = fig.words if fig.words is not None else count_words(fig.text)
        image_text = fig.text
        if (words is None or image_text is None) and word_counter is not None:
            image_text = word_counter.text(image)
            if words is None:
                words = count_words(image_text)
        res.signals.update(size_info)
        if is_blank_lines(image, feats, words):
            res.kind, res.signals = DECOR, {**size_info, "words": words, "blank_lines": True}
            return res
        checklist = None
        if fig.engine_type.lower() not in ("table", "equation", "formula", "form"):
            checklist, raw = ask_checklist(get_vlm(), image)
            if checklist is None:
                res.errors.append(f"VLM trả lời checklist sai định dạng: {raw[:200]!r}")
        thresholds = fcfg.get("photo_thresholds") or {}
        c = classify(fig.engine_type, words, feats, checklist,
                     min_words=int(fcfg.get("photo_min_words", 5)),
                     missing_signal=fcfg.get("missing_signal", "disagree"), thresholds=thresholds)
        res.kind, res.signals = c.kind, c.to_dict()
        res.signals.update(size_info)

    if res.kind in (KEEP, DECOR):
        res.status = KEPT
    elif res.kind == PAGE:
        pt = page_texts.get(fig.page) if page_texts else None
        if pt is None:
            res.status = KEPT
            res.errors.append("không đọc được lớp chữ của trang")
        else:
            convert_page(get_vlm(), image, fig, pt[2], int(fcfg.get("max_retries", 1)), res)
    elif res.kind == PHOTO:
        if cfg.get("photos", "describe") == "describe":
            label = fig.printed_page or f"PDF {fig.page + 1}"
            desc = get_vlm().ask(image, prompts.render(
                "photo", page=label, context_before=fig.context_before,
                context_after=fig.context_after), max_new_tokens=256)
            lang, desc = extract_code(desc)
            res.status, res.output, res.format = DESCRIBED, desc.strip(), "text"
        else:
            res.status = KEPT
    elif words == 0 and res.kind != FORMULA:
        # Không có chữ nào để chép: VLM chỉ có thể bịa (lượt thử SBR) → giữ ảnh, không gọi VLM.
        res.status = KEPT
        res.errors.append("hình không có chữ: giữ ảnh gốc")
    else:
        convert_structured(get_vlm(), image, fig, res.kind, int(fcfg.get("max_retries", 1)), res,
                           image_words=words, ref_text=grounding_text(image_text, fig, page_texts),
                           image_text=image_text)
    return res


def grounding_text(image_text: str | None, fig: Figure, page_texts: PageTexts | None) -> str | None:
    """Chữ tham chiếu để kiểm tra số: OCR của hình + lớp chữ của trang. Không OCR được hình → None
    (không kiểm tra, tránh loại oan số chỉ có trong ảnh raster)."""
    if image_text is None:
        return None
    pt = page_texts.get(fig.page) if page_texts else None
    return "\n".join([image_text, pt[2] if pt else ""])


def cached_has_problem(fig: Figure, res: FigureResult, output_dir: Path, word_counter: WordCounter | None,
                       page_texts: PageTexts | None) -> str | None:
    """Kiểm tra lại kết quả đã lưu (từ phiên trước, trước khi có kiểm tra số) để xử lý lại hình bịa số."""
    if res.status != CONVERTED or res.kind in (PAGE, FORMULA) or res.source == "override" or not res.output:
        return None
    image_text = fig.text
    if image_text is None and word_counter is not None:
        try:
            image_text = word_counter.text(str(output_dir / fig.image))
        except Exception:  # noqa: BLE001
            image_text = None
    return output_problem(res.output, grounding_text(image_text, fig, page_texts), image_text)


def process_figures(figures: list[Figure], output_dir: Path, work_dir: Path, cfg: dict,
                    vlm_factory: Callable[[], object], overrides: dict[str, str] | None = None,
                    only: set[str] | None = None, force: bool = False,
                    word_counter: WordCounter | None = None,
                    deadline: float | None = None) -> dict[str, FigureResult]:
    overrides = overrides or {}
    results = load_results(work_dir)
    vlm_box: list = []

    def get_vlm():
        if not vlm_box:
            print("Đang nạp VLM…", flush=True)
            try:
                vlm_box.append(vlm_factory())
            except Exception as exc:  # noqa: BLE001
                raise VLMLoadError(f"Không nạp được VLM: {exc!r}") from exc
        return vlm_box[0]

    todo = []
    for fig in figures:
        if only and fig.id not in only:
            continue
        cached = results.get(fig.id)
        ov = overrides.get(fig.id)
        stale = cached is None or force or (ov is not None and (cached.source != "override" or cached.kind != ov)) \
            or (ov is None and cached.source == "override")
        if stale:
            todo.append(fig)
    page_texts = PageTexts(cfg.get("input_pdf"))
    redo = 0
    retry_failed = bool(cfg.get("figures", {}).get("retry_failed"))
    for fig in figures:
        cached = results.get(fig.id)
        if cached is None or fig in todo or (only and fig.id not in only):
            continue
        problem = cached_has_problem(fig, cached, output_dir, word_counter, page_texts)
        if not problem and retry_failed and cached.status == FAILED:
            problem = "lần trước không chuyển được (figures.retry_failed)"
        if problem:
            todo.append(fig)
            redo += 1
            print(f"  xử lý lại {fig.id}: {problem[:120]}", flush=True)
    print(f"Hình: {len(figures)} tổng, {len(todo)} cần xử lý ({redo} hình đã lưu bị kiểm tra lại không đạt)",
          flush=True)
    t0 = time.time()
    errors_in_row = 0
    for i, fig in enumerate(todo, 1):
        if deadline is not None and time.time() > deadline:
            print(f"Hết thời gian cho phép: dừng ở {i - 1}/{len(todo)} hình. Chạy lại để làm tiếp.", flush=True)
            break
        try:
            t_fig = time.time()
            res = process_figure(fig, output_dir, cfg, get_vlm, overrides.get(fig.id), word_counter,
                                 page_texts)
            res.signals["seconds"] = round(time.time() - t_fig, 1)
        except VLMLoadError:
            raise
        except Exception as exc:  # noqa: BLE001 - lỗi một hình không dừng cả sách
            # KHÔNG lưu vào results/: lần chạy sau sẽ thử lại hình này (bản cũ, nếu có, giữ nguyên).
            log_error(work_dir, fig.id, exc)
            print(f"  lỗi hình {fig.id}: {exc!r} (sẽ thử lại ở lần chạy sau)", flush=True)
            _free_gpu_memory()
            errors_in_row += 1
            if errors_in_row >= MAX_CONSECUTIVE_ERRORS:
                print(f"{errors_in_row} hình lỗi liên tiếp: dừng bước hình. Xem _work/figures/errors.jsonl, "
                      "sửa nguyên nhân rồi chạy lại.", flush=True)
                break
            continue
        errors_in_row = 0
        save_result(work_dir, res)
        results[fig.id] = res
        if i % 10 == 0 or i == len(todo):
            rate = (time.time() - t0) / i
            print(f"  {i}/{len(todo)} hình, {rate:.1f}s/hình, còn ~{rate * (len(todo) - i) / 60:.0f} phút",
                  flush=True)
    return results
