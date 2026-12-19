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
from .types import (CONVERTED, DECOR, DESCRIBED, FAILED, FORMULA, KEEP, KEPT, PAGE, PHOTO,
                    Figure, FigureResult)
from .validate import MERMAID_TYPES, validate
from .vlm import extract_code

LANG_TO_FORMAT = {"html": "html", "mermaid": "mermaid", "latex": "latex", "tex": "latex",
                  "math": "latex", "markdown": "callout", "md": "callout"}
MAX_CONSECUTIVE_ERRORS = 5  # lỗi bất ngờ liên tiếp: nhiều khả năng lỗi môi trường, dừng lại


class VLMLoadError(RuntimeError):
    """Không nạp được VLM: dừng bước hình, không lưu kết quả cho hình nào."""


MAX_TOKENS = {"table": 4096, "chart": 3072, "diagram": 3072, "formula": 1024, "callout": 2048}
# Câu trả lời không cần dài hơn nhiều so với số chữ trong hình: giới hạn để VLM không lặp vô tận
# (lượt thử SBR: 2048+ token thẻ <div> lồng nhau cho một hình chỉ có dòng kẻ, ~5 phút/hình).
TOKENS_BASE, TOKENS_PER_WORD = 384, 24
_NOT_A_FIGURE_RE = re.compile(r"\b(not|no)\s+(a\s+)?(diagram|table|chart|formula|figure)\b", re.I)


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


def convert_structured(vlm, image: str, fig: Figure, kind: str, max_retries: int,
                       res: FigureResult, image_words: int | None = None) -> None:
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
        ok, err, method = validate(fmt, code, kind)
        res.signals.setdefault("validators", []).append(method)
        if ok and fmt != "mermaid" and (_NOT_A_FIGURE_RE.search(code) or not _visible_text(code)):
            ok, err = False, "câu trả lời không có nội dung của hình"
        if ok and image_words is not None and image_words < 5 and len(_tokens(code)) > 40:
            # Hình gần như không có chữ mà câu trả lời rất dài: VLM chép phần văn bản xung quanh.
            ok, err = False, "hình gần như không có chữ nhưng câu trả lời dài: không chép văn bản xung quanh"
        if ok:
            res.status, res.output, res.format = CONVERTED, code, fmt
            return
        res.errors.append(f"lần {attempt + 1} ({fmt}): {err}")
        prompt = prompts.render("retry", error=err, previous=answer[:4000], original=original)
    res.status = FAILED  # 3d: vẫn lỗi thì GIỮ ẢNH


def process_figure(fig: Figure, output_dir: Path, cfg: dict, get_vlm: Callable,
                   override: str | None, word_counter: WordCounter | None,
                   page_texts: PageTexts | None = None) -> FigureResult:
    fcfg = cfg.get("figures", {})
    image = str(output_dir / fig.image)
    res = FigureResult(id=fig.id, kind=KEEP, status=KEPT)
    words = None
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
        if words is None and word_counter is not None:
            words = word_counter(image)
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
                           image_words=words)
    return res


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
    print(f"Hình: {len(figures)} tổng, {len(todo)} cần xử lý", flush=True)
    page_texts = PageTexts(cfg.get("input_pdf"))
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
