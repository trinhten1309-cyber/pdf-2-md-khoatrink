"""Prompt cho từng loại hình. Biến dạng {{tên}} được thay bằng render()."""
from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).parent


def load(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values: object) -> str:
    text = load(name)
    if "{{common_rules}}" in text:
        text = text.replace("{{common_rules}}", load("common_rules"))
    for key, val in values.items():
        text = text.replace("{{" + key + "}}", "" if val is None else str(val))
    return text
