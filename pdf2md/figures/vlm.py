"""Bọc model thị giác–ngôn ngữ (VLM) chạy local: Qwen3-VL qua transformers.

Giao diện tối giản `ask(image_path, prompt) -> str` để dễ thay model khác
(InternVL3.5, bản nén 4-bit…) hoặc dùng model giả khi test.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol


class VLM(Protocol):
    def ask(self, image: str | Path, prompt: str, max_new_tokens: int = 2048) -> str: ...


class QwenVL:
    """Qwen3-VL-8B-Instruct (Kaggle 2× T4) hoặc Qwen3-VL-4B-Instruct (Colab 1× T4).

    T4 không có bf16 thật nên mặc định fp16. Nếu gặp lỗi tràn số (ra NaN, chữ rác)
    thì thử `dtype="float32"` cho model 4B, hoặc bản nén 4-bit (PLAN mục 7).
    """

    def __init__(self, model_id: str = "Qwen/Qwen3-VL-8B-Instruct", dtype: str = "float16",
                 device_map: str = "auto", max_pixels: int | None = 1280 * 28 * 28,
                 attn_implementation: str = "sdpa"):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self.model_id = model_id
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_id, dtype=getattr(torch, dtype), device_map=device_map,
            attn_implementation=attn_implementation,
        ).eval()
        self.max_pixels = max_pixels
        kwargs = {"max_pixels": max_pixels} if max_pixels else {}
        self.processor = AutoProcessor.from_pretrained(model_id, **kwargs)

    def _image(self, image):
        """Ảnh đã thu nhỏ để tổng số điểm ảnh <= max_pixels (processor có thể bỏ qua tham số này)."""
        from PIL import Image

        im = Image.open(image).convert("RGB")
        if self.max_pixels and im.width * im.height > self.max_pixels:
            k = (self.max_pixels / (im.width * im.height)) ** 0.5
            im = im.resize((max(28, int(im.width * k)), max(28, int(im.height * k))), Image.LANCZOS)
        return im

    def ask(self, image, prompt, max_new_tokens=2048):
        import torch

        messages = [{"role": "user", "content": [
            {"type": "image", "image": self._image(image)},
            {"type": "text", "text": prompt},
        ]}]
        inputs = self.processor.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True,
            return_dict=True, return_tensors="pt",
        ).to(self.model.device)
        with torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        trimmed = out[:, inputs["input_ids"].shape[1]:]
        return self.processor.batch_decode(trimmed, skip_special_tokens=True)[0].strip()


class ScriptedVLM:
    """VLM giả cho test: trả lời theo hàm `fn(image, prompt) -> str`."""

    def __init__(self, fn):
        self.fn = fn
        self.calls: list[tuple[str, str]] = []

    def ask(self, image, prompt, max_new_tokens=2048):
        self.calls.append((str(image), prompt))
        return self.fn(str(image), prompt)


# ------------------------------------------------------------------ đọc câu trả lời

_FENCE_RE = re.compile(r"```([A-Za-z0-9_-]*)[^\n]*\n(.*?)```", re.S)


def extract_code(answer: str) -> tuple[str, str]:
    """Lấy khối code đầu tiên. Trả (ngôn ngữ, nội dung). Không có khối code thì
    trả ("", toàn bộ câu trả lời)."""
    m = _FENCE_RE.search(answer)
    if not m:
        return "", answer.strip()
    return m.group(1).lower(), m.group(2).strip()


CHECKLIST_KEYS = ("has_text", "has_grid", "has_boxes_arrows", "has_axes", "is_real_photo")


def parse_checklist(answer: str) -> dict[str, bool] | None:
    """Đọc JSON trả lời danh sách câu hỏi có/không. Sai định dạng thì trả None."""
    m = re.search(r"\{.*?\}", answer, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        try:
            data = json.loads(m.group(0).replace("True", "true").replace("False", "false").replace("'", '"'))
        except json.JSONDecodeError:
            return None
    out = {}
    for key in CHECKLIST_KEYS:
        val = data.get(key)
        if isinstance(val, str):
            val = val.strip().lower() in ("true", "yes", "có", "1")
        if not isinstance(val, bool):
            return None
        out[key] = val
    return out
