"""Bước 0 – Router: nhận dạng định dạng, PDF scan hay PDF điện tử."""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path

OFFICE_EXTS = {".docx", ".pptx", ".xlsx", ".xls", ".epub", ".html", ".htm"}
PDF_EXTS = {".pdf"}


@dataclass
class RouteDecision:
    kind: str            # "pdf" | "office"
    force_ocr: bool      # chỉ có nghĩa với PDF
    reason: str
    total_pages: int | None = None
    ocr_pages: list[int] | None = None  # file lẫn: các trang (từ 0) cần OCR; None = theo force_ocr cho cả file


_WORD_RE = re.compile(r"[A-Za-zÀ-ỹ]{2,}")


def text_quality(text: str) -> float:
    """Tỉ lệ ký tự thuộc 'từ đọc được' trên tổng ký tự không trắng (0..1).

    Lớp chữ rác (do OCR cũ hỏng, font không có bảng mã) thường toàn ký tự lạ,
    nên tỉ lệ này thấp.
    """
    stripped = re.sub(r"\s+", "", text)
    if not stripped:
        return 0.0
    good = sum(len(m) for m in _WORD_RE.findall(text))
    return good / len(stripped)


def has_text_layer(pdf_path: str | Path, sample: int = 10, min_chars: int = 200,
                   min_quality: float = 0.6, seed: int = 0) -> tuple[bool, str, int]:
    """Đọc ngẫu nhiên ~`sample` trang bằng pypdf.

    Trả (có_lớp_chữ_tốt, lý_do, tổng_số_trang). Coi là PDF điện tử khi đa số trang
    mẫu có >= min_chars ký tự và chất lượng chữ >= min_quality.
    """
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    n = len(reader.pages)
    if n == 0:
        return False, "PDF rỗng", 0
    rng = random.Random(seed)
    idx = sorted(rng.sample(range(n), min(sample, n)))
    good_pages = 0
    for i in idx:
        try:
            text = reader.pages[i].extract_text() or ""
        except Exception:  # noqa: BLE001 - trang lỗi coi như không có chữ
            text = ""
        if len(text.strip()) >= min_chars and text_quality(text) >= min_quality:
            good_pages += 1
    ok = good_pages >= max(1, int(len(idx) * 0.6))
    reason = f"{good_pages}/{len(idx)} trang mẫu có lớp chữ đọc được"
    return ok, reason, n


def page_needs_ocr(page, min_chars: int = 40, min_quality: float = 0.6) -> bool:
    """Trang (pypdfium2) cần OCR: không có lớp chữ đọc được VÀ có nội dung để đọc — ảnh phủ >= 30% trang
    (scan/ảnh chụp) hoặc nhiều nét vẽ (chữ đã bị chuyển thành đường cong). Trang trắng thì không."""
    import pypdfium2.raw as raw

    tp = page.get_textpage()
    text = tp.get_text_range()
    tp.close()
    if len(text.strip()) >= min_chars and text_quality(text) >= min_quality:
        return False
    w, h = page.get_size()
    img_area, n_path = 0.0, 0
    for obj in page.get_objects(max_depth=3):
        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
            x0, y0, x1, y1 = obj.get_bounds()
            img_area += max(0.0, min(x1, w) - max(x0, 0)) * max(0.0, min(y1, h) - max(y0, 0))
        elif obj.type == raw.FPDF_PAGEOBJ_PATH:
            n_path += 1
    return img_area >= 0.3 * w * h or n_path >= 200


def ocr_page_list(pdf_path: str | Path) -> tuple[list[int], int]:
    """(các trang từ 0 cần OCR, tổng số trang) — xét TỪNG trang, nên file lẫn trang điện tử và trang scan
    (vd sách scan có vài trang chèn bản điện tử) đi đúng đường cho mỗi trang."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        out = []
        for i in range(len(doc)):
            page = doc[i]
            if page_needs_ocr(page):
                out.append(i)
            page.close()
        return out, len(doc)
    finally:
        doc.close()


def route(path: str | Path, ocr: str = "auto") -> RouteDecision:
    path = Path(path)
    ext = path.suffix.lower()
    if ext in OFFICE_EXTS:
        return RouteDecision("office", False, f"định dạng {ext} → MarkItDown/Pandoc")
    if ext not in PDF_EXTS:
        raise ValueError(f"Chưa hỗ trợ định dạng {ext}")
    if ocr == "force":
        from pypdf import PdfReader
        return RouteDecision("pdf", True, "ocr=force", len(PdfReader(str(path)).pages))
    if ocr == "off":
        from pypdf import PdfReader
        return RouteDecision("pdf", False, "ocr=off", len(PdfReader(str(path)).pages))
    try:
        need, n = ocr_page_list(path)
    except ImportError:  # không có pypdfium2: quyết định cho cả file theo trang mẫu
        ok, reason, n = has_text_layer(path)
        if ok:
            return RouteDecision("pdf", False, f"PDF điện tử ({reason}) → tắt OCR", n)
        return RouteDecision("pdf", True, f"PDF scan ({reason}) → bật OCR", n)
    if not need:
        return RouteDecision("pdf", False, f"PDF điện tử (mọi {n} trang có lớp chữ) → tắt OCR", n)
    if len(need) == n:
        return RouteDecision("pdf", True, f"PDF scan/ảnh (cả {n} trang không có lớp chữ) → bật OCR", n)
    return RouteDecision("pdf", False, f"PDF lẫn: {len(need)}/{n} trang là ảnh → OCR riêng các trang đó", n,
                         ocr_pages=need)
