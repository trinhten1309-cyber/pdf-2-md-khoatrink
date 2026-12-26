"""Tín hiệu 2 và 3 của bộ phân loại (PLAN 3a): số chữ trong vùng hình, đặc trưng ảnh.

Mọi hàm chạy trên CPU. OpenCV là tuỳ chọn: thiếu OpenCV thì dùng numpy (chậm hơn,
kết quả gần tương đương). Ngưỡng mặc định ở `PHOTO_THRESHOLDS` sẽ được chỉnh lại
trên bộ hình mẫu ở Giai đoạn 2 (xem pdf2md/tools/eval_figures.py).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

try:  # pragma: no cover - phụ thuộc môi trường
    import cv2  # type: ignore
except ImportError:  # pragma: no cover
    cv2 = None

MAX_SIDE = 512  # thu nhỏ ảnh trước khi tính để nhanh và ổn định giữa các DPI

PHOTO_THRESHOLDS = {
    "min_colors": 150,          # ảnh chụp có nhiều màu (đếm trên lưới màu 16 mức/kênh)
    "max_flat_ratio": 0.55,     # sơ đồ có nhiều vùng màu phẳng
    "max_line_density": 0.012,  # sơ đồ/bảng/biểu đồ có nhiều đường thẳng ngang/dọc
    "strong_flat_ratio": 0.35,  # ảnh rất "nhiễu" (ảnh chụp thành phố…): nới hai ngưỡng dưới
    "strong_min_colors": 100,
    "strong_max_line_density": 0.03,
}


@dataclass
class ImageFeatures:
    width: int
    height: int
    n_colors: int          # số ô màu (16×16×16) chiếm >= 0.05% điểm ảnh
    flat_ratio: float      # tỉ lệ điểm ảnh gần như không có gradient
    line_density: float    # tỉ lệ điểm ảnh thuộc đường thẳng ngang/dọc dài
    is_grayscale: bool

    def to_dict(self) -> dict:
        return asdict(self)


def load_image(path: str | Path) -> np.ndarray:
    """Đọc ảnh RGB uint8, thu nhỏ để cạnh dài <= MAX_SIDE."""
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        scale = MAX_SIDE / max(im.size)
        if scale < 1:
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        return np.asarray(im, dtype=np.uint8)


def _gray(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.float32)


def _long_runs(mask: np.ndarray, min_len: int, axis: int) -> np.ndarray:
    """Điểm thuộc các đoạn liên tục dài >= min_len theo hàng (axis=1) hoặc cột (axis=0)."""
    if axis == 0:
        return _long_runs(mask.T, min_len, 1).T
    if cv2 is not None:
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (min_len, 1))
        return cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, k) > 0
    out = np.zeros(mask.shape, dtype=bool)
    d = np.diff(np.pad(mask.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    rs, cs = np.nonzero(d == 1)    # điểm bắt đầu mỗi đoạn (theo thứ tự hàng)
    _, ce = np.nonzero(d == -1)    # điểm kết thúc tương ứng
    long = (ce - cs) >= min_len
    for r, s, e in zip(rs[long], cs[long], ce[long]):
        out[r, s:e] = True
    return out


def _line_mask(gray: np.ndarray, min_len: int, edge: float = 40.0) -> np.ndarray:
    """Điểm ảnh thuộc đường thẳng ngang/dọc dài >= min_len.

    Dựa trên biên (gradient mạnh) thay vì vùng mực, để mảng tối lớn trong ảnh chụp
    không bị tính là đường kẻ: đường ngang tạo biên |gy| lớn chạy dài theo hàng,
    đường dọc tạo biên |gx| lớn chạy dài theo cột. Hai cạnh của một nét kẻ được dàn
    ra 1 điểm ảnh để nét mảnh vẫn liền mạch.
    """
    g = gray.astype(np.float32)
    gy = np.zeros_like(g)
    gx = np.zeros_like(g)
    gy[1:, :] = np.abs(np.diff(g, axis=0))
    gx[:, 1:] = np.abs(np.diff(g, axis=1))
    horiz = gy > edge
    vert = gx > edge
    return _long_runs(horiz, min_len, 1) | _long_runs(vert, min_len, 0)


def horizontal_ink_ratio(path: str | Path, min_row_fill: float = 0.3, ink_delta: int = 30) -> float:
    """Tỉ lệ "mực" nằm trên các hàng phủ gần hết chiều ngang (dòng kẻ, dòng chấm để viết).

    ~1.0: hình chỉ gồm các đường ngang (vùng trống cho người học ghi chép);
    sơ đồ có khung/mũi tên có nhiều nét dọc nên thấp hơn rõ rệt. Hình trống trơn → 1.0.
    """
    g = _gray(load_image(path)).astype(np.int16)
    bg = int(np.bincount(g.ravel().clip(0, 255)).argmax())
    ink = np.abs(g - bg) > ink_delta
    total = int(ink.sum())
    if total == 0:
        return 1.0
    rows = ink.mean(axis=1) >= min_row_fill
    return float(ink[rows].sum()) / total


def image_features(path: str | Path) -> ImageFeatures:
    rgb = load_image(path)
    h, w = rgb.shape[:2]
    q = (rgb >> 4).astype(np.int32)
    codes = q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]
    counts = np.bincount(codes.ravel(), minlength=4096)
    n_colors = int((counts >= max(1, 0.0005 * h * w)).sum())

    g = _gray(rgb)
    gx = np.abs(np.diff(g, axis=1))[:-1, :]
    gy = np.abs(np.diff(g, axis=0))[:, :-1]
    flat_ratio = float(((gx + gy) < 4).mean()) if gx.size else 1.0

    min_len = max(15, int(min(h, w) * 0.15))
    line_density = float(_line_mask(g, min_len).mean())

    spread = rgb.astype(np.int16).max(axis=2) - rgb.astype(np.int16).min(axis=2)
    return ImageFeatures(w, h, n_colors, flat_ratio, line_density, bool((spread < 12).mean() > 0.98))


def features_look_like_photo(f: ImageFeatures, thresholds: dict | None = None) -> bool:
    t = {**PHOTO_THRESHOLDS, **(thresholds or {})}
    # Ảnh scan đen trắng: số màu thấp kể cả với ảnh chụp, nên bỏ điều kiện màu
    colors_ok = f.is_grayscale or f.n_colors >= t["min_colors"]
    if colors_ok and f.flat_ratio <= t["max_flat_ratio"] and f.line_density <= t["max_line_density"]:
        return True
    # Ảnh chụp rõ ràng (gần như không có vùng phẳng) nhưng có nhiều cạnh thẳng, ví dụ toà nhà:
    # nới ngưỡng màu và đường thẳng. Sơ đồ/bảng luôn có nhiều vùng màu phẳng nên không lọt vào đây.
    return (f.flat_ratio <= t["strong_flat_ratio"] and f.n_colors >= t["strong_min_colors"]
            and f.line_density <= t["strong_max_line_density"])


# ---------------------------------------------------------------- số chữ trong hình

_WORD = re.compile(r"[^\W\d_]{2,}|\d+(?:[.,]\d+)*", re.UNICODE)


def count_words(text: str | None) -> int | None:
    if text is None:
        return None
    return len(_WORD.findall(text))


class WordCounter:
    """Đếm số từ trong ảnh bằng OCR nhẹ trên CPU, dùng khi engine không cung cấp.

    Thử lần lượt: RapidOCR (pip install rapidocr_onnxruntime) → Tesseract (pytesseract).
    Không có backend nào thì trả None (tín hiệu "không đo được").
    """

    def __init__(self, backend: str = "auto"):
        self.backend = None
        self._impl = None
        if backend in ("auto", "rapidocr"):
            try:
                from rapidocr_onnxruntime import RapidOCR  # type: ignore
                self._impl, self.backend = RapidOCR(), "rapidocr"
            except Exception:  # noqa: BLE001
                pass
        if self._impl is None and backend in ("auto", "tesseract"):
            try:
                import pytesseract  # type: ignore
                pytesseract.get_tesseract_version()
                self._impl, self.backend = pytesseract, "tesseract"
            except Exception:  # noqa: BLE001
                pass

    def text(self, path: str | Path) -> str | None:
        if self._impl is None:
            return None
        if self.backend == "rapidocr":
            result, _ = self._impl(str(path))
            return " ".join(r[1] for r in (result or []))
        from PIL import Image
        with Image.open(path) as im:
            return self._impl.image_to_string(im)

    def __call__(self, path: str | Path) -> int | None:
        return count_words(self.text(path))
