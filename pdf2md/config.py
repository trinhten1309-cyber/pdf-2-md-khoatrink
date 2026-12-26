"""Đọc config.yaml, gộp với giá trị mặc định (xem docs/PLAN.md, mục 5)."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "engine": "marker",
    "pages_per_batch": 50,
    "ocr": "auto",                      # auto | force | off
    "gpus": "auto",                     # auto | 0 | 1 | 2 ... (số GPU chạy song song)
    "time_budget_hours": None,          # vd 11 trên Kaggle (phiên tối đa ~12 giờ)
    "engine_options": {},               # tuỳ chọn riêng của engine (xem pdf2md/engines/*.py)
    "scan_prep": {                      # làm sạch trang ảnh (scan) trước OCR → _work/scan_clean.pdf
        "enabled": True,
        "dpi": 300,
        "deskew": True,
        "denoise": True,
        "contrast": True,
    },
    "ocr_fill": {                       # trang ảnh: OCR lại cả trang (RapidOCR, CPU) để chèn dòng MinerU bỏ sót
        "enabled": True,
        "dpi": 200,
    },
    "figures": {
        "enabled": True,
        "vlm": "Qwen/Qwen3-VL-8B-Instruct",
        "vlm_dtype": "float16",         # T4 không có bf16 thật
        "photo_min_words": 5,
        "photo_thresholds": {},         # đè PHOTO_THRESHOLDS trong figures/signals.py (chỉnh ở Giai đoạn 2)
        "keep_original_in_details": True,
        "max_retries": 1,
        "context_chars": 500,
        "min_side_px": 160,             # hình có cạnh dài < ngưỡng này là biểu tượng/logo → bỏ
        "min_area_px": 20000,           # hoặc diện tích (px) nhỏ hơn ngưỡng này → bỏ
        "min_short_side_px": 40,        # hoặc cạnh ngắn < ngưỡng này (đường kẻ, dải trang trí) → bỏ
        "full_page_ratio": 0.8,         # hình phủ >= 80% chiều rộng và cao của trang = cả trang
        "page_text_min_words": 25,      # ...và trang có >= 25 từ trong lớp chữ PDF → chép lại trang
        "engine_image_dpi": 192,        # DPI ảnh hình do engine cắt ra (Marker: 192)
        "missing_signal": "disagree",   # disagree | abstain: tín hiệu không đo được thì tính thế nào
    },
    "layout": {                         # bước 3f-a: clone bố cục sơ đồ/bảng từ lớp vector PDF (CPU, không VLM)
        "enabled": True,
        "only_pages": None,
        "redo": False,
        "scale": 1.5,
        "vector_pages": True,           # thêm trang sơ đồ vẽ bằng nét vector mà bước hình không bắt được
        "vector_min_rows": 2,           # ...nhận ra qua >= 2 hàng có khung chữ đặt cạnh nhau
    },
    "slides": {                         # bước 3f: chép lại cả slide cho trang có sơ đồ/bảng/biểu đồ
        "enabled": True,
        "kinds": ["diagram", "chart", "table", "callout"],
        "only_pages": None,             # danh sách trang PDF (từ 1) để thử; None = mọi trang đủ điều kiện
        "min_coverage": 0.8,            # bản chép phải giữ >= 80% chữ của lớp chữ PDF
        "max_retries": 1,
        "scale": 2.0,                   # độ phân giải ảnh trang (2.0 ≈ 144 dpi)
        "retry_failed": False,
        "messy_min_breaks": 6,          # trang có >= 6 dòng bị ngắt cứng (cột hẹp, ô chú thích) cũng chép lại
    },
    "photos": "describe",               # describe | drop | base64 | keep
    "pages": {
        "marker": "visible",            # visible | comment | off
        "show_printed_number": True,
        "strip_headers": True,
        "dedupe_headings": True,        # bỏ tiêu đề chương/mục slide in lại ở đầu mỗi trang (trùng mục đang mở)
        "heading_levels": "auto",       # auto: tiêu đề cùng một cấp → đặt cấp theo cách đánh số | off
        "printed_offset": None,         # dự phòng: số in = trang PDF + offset (khi engine bỏ header/footer)
        "body_start": None,             # trang PDF (từ 1) bắt đầu áp dụng printed_offset
    },
    "input_pdf": None,
    "output_dir": "output",
    "book_name": None,                  # mặc định = tên file đầu vào
    "overrides": "overrides.yaml",
}


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path | None = None, **overrides: Any) -> dict:
    """Đọc file YAML (nếu có) rồi đè thêm các tham số truyền vào."""
    data: dict = {}
    if path is not None and Path(path).exists():
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    cfg = _deep_merge(DEFAULTS, data)
    cfg = _deep_merge(cfg, {k: v for k, v in overrides.items() if v is not None})
    _validate(cfg)
    return cfg


def _validate(cfg: dict) -> None:
    if cfg["ocr"] not in {"auto", "force", "off"}:
        raise ValueError(f"ocr phải là auto|force|off, nhận được {cfg['ocr']!r}")
    if cfg["photos"] not in {"describe", "drop", "base64", "keep"}:
        raise ValueError(f"photos phải là describe|drop|base64|keep, nhận được {cfg['photos']!r}")
    if cfg["pages"]["marker"] not in {"visible", "comment", "off"}:
        raise ValueError("pages.marker phải là visible|comment|off")
    if cfg["figures"]["missing_signal"] not in {"disagree", "abstain"}:
        raise ValueError("figures.missing_signal phải là disagree|abstain")
    if int(cfg["pages_per_batch"]) < 1:
        raise ValueError("pages_per_batch phải >= 1")


def load_overrides(path: str | Path | None) -> dict[str, str]:
    """overrides.yaml: {fig_id: loại}. File không có thì trả {}."""
    if not path or not Path(path).exists():
        return {}
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    from .figures.types import VALID_OVERRIDES

    bad = {k: v for k, v in data.items() if v not in VALID_OVERRIDES}
    if bad:
        raise ValueError(f"overrides.yaml có loại không hợp lệ: {bad}. Hợp lệ: {sorted(VALID_OVERRIDES)}")
    return {str(k): str(v) for k, v in data.items()}
