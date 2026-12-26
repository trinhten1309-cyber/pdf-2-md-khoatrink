"""Giao diện chung cho mọi engine layout + OCR (bước 2).

Mọi engine phải ghi ra thư mục batch theo cùng một định dạng:

    <batch_dir>/
        batch.md       Markdown của batch. Đầu mỗi trang có dòng
                       `<!-- pdf2md:page N -->` (N = chỉ số trang PDF, tính từ 0).
                       Hình được tham chiếu bằng `![](images/<tên ảnh>)`.
        images/        Ảnh cắt.
        blocks.json    Danh sách khối hình: {id, page, type, bbox, image_path, words, text}
                       (page tính từ 0; bbox, words, text có thể là null).

Nhờ vậy các bước 3–5 không cần biết engine nào đã chạy.
"""
from __future__ import annotations

import json
import os
import subprocess
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

PAGE_MARK = "<!-- pdf2md:page {} -->"
PAGE_MARK_RE = r"<!-- pdf2md:page (\d+) -->"

# Nhãn khối "có cấu trúc": không bao giờ là ảnh chụp (PLAN 3a, tín hiệu 1)
STRUCTURED_TYPES = {"table", "equation", "form", "formula", "chart", "tablegroup", "chartgroup"}


@dataclass
class Block:
    id: str                    # đặt tạm theo engine; collect sẽ đặt lại thành fig_pNNN_KK
    page: int                  # chỉ số trang PDF, từ 0
    type: str                  # nhãn gốc của engine (Figure, Picture, Table, ...)
    image_path: str            # đường dẫn tương đối trong thư mục batch
    bbox: list[float] | None = None
    words: int | None = None   # số từ OCR trong vùng hình (nếu engine cung cấp)
    text: str | None = None    # chữ OCR trong vùng hình (nếu có)
    extra: dict = field(default_factory=dict)


def write_blocks(batch_dir: Path, blocks: list[Block]) -> None:
    data = [asdict(b) for b in blocks]
    (batch_dir / "blocks.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def read_blocks(batch_dir: Path) -> list[Block]:
    path = batch_dir / "blocks.json"
    if not path.exists():
        return []
    return [Block(**d) for d in json.loads(path.read_text(encoding="utf-8"))]


def run_logged(cmd: list[str], log_file: Path, env: dict | None = None, echo: bool = True) -> int:
    """Chạy lệnh, vừa in ra màn hình vừa ghi log (giống Cell 5 của notebook cũ)."""
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as log:
        log.write("$ " + " ".join(map(str, cmd)) + "\n")
        log.flush()
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              bufsize=1, env=full_env) as proc:
            assert proc.stdout is not None
            for line in proc.stdout:
                if echo:
                    print(line, end="", flush=True)
                log.write(line)
    return proc.returncode


class EngineError(RuntimeError):
    pass


class Engine(ABC):
    name: str = "base"

    def __init__(self, **options):
        self.options = options

    @abstractmethod
    def run(self, pdf: Path, first: int, last: int, out_dir: Path, *, force_ocr: bool,
            env: dict | None, log_file: Path) -> None:
        """Chuyển trang [first, last] (từ 0, tính cả 2 đầu) của `pdf`, ghi vào `out_dir`.

        `out_dir` đã được tạo sẵn và rỗng. Lỗi thì raise EngineError.
        """


_REGISTRY: dict[str, Callable[..., Engine]] = {}


def register(name: str):
    def deco(cls):
        _REGISTRY[name] = cls
        cls.name = name
        return cls
    return deco


def get_engine(name: str, **options) -> Engine:
    # import để các engine tự đăng ký
    from . import marker, mineru, paddle  # noqa: F401
    if name not in _REGISTRY:
        raise ValueError(f"Engine không tồn tại: {name}. Có: {sorted(_REGISTRY)}")
    return _REGISTRY[name](**options)


def available_engines() -> list[str]:
    from . import marker, mineru, paddle  # noqa: F401
    return sorted(_REGISTRY)
