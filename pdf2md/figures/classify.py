"""Bước 3a – Phân loại hình, chống nhầm sơ đồ/bảng thành ảnh chụp.

Nguyên tắc (PLAN 3a): một hình CHỈ được gán "ảnh chụp" khi MỌI tín hiệu đồng ý.
Chỉ cần một tín hiệu nghi ngờ là hình đi theo nhánh chuyển đổi.

Tín hiệu:
  1. engine_type  – nhãn engine (Table/Equation/Form… không bao giờ là ảnh chụp)
  2. words        – số chữ OCR trong vùng hình (< photo_min_words mới giống ảnh chụp)
  3. features     – đặc trưng ảnh OpenCV (nhiều màu, ít mảng phẳng, ít đường thẳng)
  4. vlm          – danh sách câu hỏi có/không cho VLM

Mỗi tín hiệu cho một phiếu: "photo" (giống ảnh chụp), "structured" (có cấu trúc) hoặc
"missing" (không đo được). Phiếu "missing" được tính theo cấu hình `missing_signal`:
  - disagree (mặc định, an toàn): coi như phản đối → không gán ảnh chụp
  - abstain: bỏ qua tín hiệu đó, nhưng vẫn cần ít nhất 2 tín hiệu đồng ý
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..engines.base import STRUCTURED_TYPES
from . import prompts
from .signals import ImageFeatures, features_look_like_photo
from .types import CALLOUT, CHART, DIAGRAM, FORMULA, PHOTO, TABLE
from .vlm import parse_checklist

PHOTO_VOTE, STRUCT_VOTE, MISSING = "photo", "structured", "missing"


@dataclass
class Classification:
    kind: str
    votes: dict[str, str]
    checklist: dict | None = None
    features: dict | None = None
    words: int | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "votes": self.votes, "checklist": self.checklist,
                "features": self.features, "words": self.words, "notes": self.notes}


def vote_engine(engine_type: str) -> str:
    t = (engine_type or "").lower()
    if t in STRUCTURED_TYPES:
        return STRUCT_VOTE
    # Figure / Picture chỉ là gợi ý: chưa đủ để nói là ảnh chụp, nhưng không phản đối
    return PHOTO_VOTE


def vote_words(words: int | None, min_words: int) -> str:
    if words is None:
        return MISSING
    return PHOTO_VOTE if words < min_words else STRUCT_VOTE


def vote_features(f: ImageFeatures | None, thresholds: dict | None = None) -> str:
    if f is None:
        return MISSING
    return PHOTO_VOTE if features_look_like_photo(f, thresholds) else STRUCT_VOTE


def vote_checklist(c: dict | None) -> str:
    if c is None:
        return MISSING
    structured = c["has_text"] or c["has_grid"] or c["has_boxes_arrows"] or c["has_axes"]
    return PHOTO_VOTE if (not structured and c["is_real_photo"]) else STRUCT_VOTE


def decide_photo(votes: dict[str, str], missing_signal: str = "disagree") -> bool:
    """Quy tắc quyết định: True khi và chỉ khi mọi tín hiệu đồng ý là ảnh chụp."""
    if any(v == STRUCT_VOTE for v in votes.values()):
        return False
    if missing_signal == "disagree" and any(v == MISSING for v in votes.values()):
        return False
    return sum(v == PHOTO_VOTE for v in votes.values()) >= 2


def structured_kind(engine_type: str, checklist: dict | None, words: int | None) -> str:
    """Chọn nhánh chuyển đổi cho hình không phải ảnh chụp."""
    t = (engine_type or "").lower()
    if t in ("equation", "formula"):
        return FORMULA
    if t in ("table", "tablegroup", "form"):
        return TABLE
    if t in ("chart", "chartgroup"):
        return CHART
    if checklist:
        if checklist["has_axes"]:
            return CHART
        if checklist["has_grid"] and not checklist["has_boxes_arrows"]:
            return TABLE
        if checklist["has_boxes_arrows"]:
            return DIAGRAM
        if checklist["has_text"]:
            return CALLOUT
    # Không đủ thông tin: sơ đồ là nhánh tổng quát nhất (Mermaid hoặc HTML)
    return DIAGRAM


def ask_checklist(vlm, image: str) -> tuple[dict | None, str]:
    """Hỏi VLM danh sách câu hỏi có/không; sai định dạng thì hỏi lại 1 lần."""
    prompt = prompts.render("checklist")
    answer = vlm.ask(image, prompt, max_new_tokens=128)
    parsed = parse_checklist(answer)
    if parsed is None:
        answer = vlm.ask(image, prompt + "\n\nReturn valid JSON only.", max_new_tokens=128)
        parsed = parse_checklist(answer)
    return parsed, answer


def classify(engine_type: str, words: int | None, features: ImageFeatures | None,
             checklist: dict | None, *, min_words: int = 5, missing_signal: str = "disagree",
             thresholds: dict | None = None) -> Classification:
    votes = {
        "engine": vote_engine(engine_type),
        "words": vote_words(words, min_words),
        "features": vote_features(features, thresholds),
        "vlm": vote_checklist(checklist),
    }
    is_photo = decide_photo(votes, missing_signal)
    kind = PHOTO if is_photo else structured_kind(engine_type, checklist, words)
    notes = [f"{k}: không đo được" for k, v in votes.items() if v == MISSING]
    return Classification(kind, votes, checklist, features.to_dict() if features else None, words, notes)
