"""Các loại hình và kết quả xử lý."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Loại hình sau phân loại (PLAN 3a)
TABLE, FORMULA, DIAGRAM, CHART, CALLOUT, PHOTO, KEEP = (
    "table", "formula", "diagram", "chart", "callout", "photo", "keep_image")
# DECOR: logo, biểu tượng, mẩu header nhỏ → bỏ khỏi sách (không gọi VLM).
# PAGE: engine nhận nhầm cả trang có chữ thành một hình → chép lại cả trang (xem convert.convert_page).
DECOR, PAGE = "decoration", "page"
CONVERTIBLE = {TABLE, FORMULA, DIAGRAM, CHART, CALLOUT}
VALID_OVERRIDES = CONVERTIBLE | {PHOTO, KEEP, DECOR, PAGE}

# Trạng thái kết quả
CONVERTED, DESCRIBED, KEPT, FAILED = "converted", "described", "kept", "failed"


@dataclass
class Figure:
    id: str                    # fig_p057_03 (trang PDF tính từ 1)
    page: int                  # trang PDF, từ 0
    engine_type: str           # nhãn engine
    image: str                 # đường dẫn tương đối so với output_dir, vd assets/fig_p057_03.jpeg
    context_before: str = ""
    context_after: str = ""
    words: int | None = None
    text: str | None = None
    printed_page: str | None = None


@dataclass
class FigureResult:
    id: str
    kind: str                  # loại cuối cùng (table|...|photo|keep_image)
    status: str                # converted|described|kept|failed
    output: str = ""           # Markdown/HTML đã chuyển (hoặc câu mô tả với photo)
    format: str = ""           # html|mermaid|latex|callout|text
    signals: dict = field(default_factory=dict)
    attempts: int = 0
    errors: list[str] = field(default_factory=list)
    source: str = "auto"       # auto | override

    def to_dict(self) -> dict:
        return asdict(self)
