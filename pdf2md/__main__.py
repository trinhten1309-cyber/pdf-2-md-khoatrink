"""Dòng lệnh: `python -m pdf2md <lệnh> [tuỳ chọn]`.

  run       chạy trọn bước 0–5
  ocr       chỉ bước 0–2 (router, batch, engine)
  collect   bước 4: gộp batch, tách hình
  figures   bước 3: phân loại + chuyển hình (dùng sau khi sửa overrides.yaml)
  layout    bước 3f-a: clone bố cục sơ đồ/bảng thành bảng HTML (CPU, từ lớp vector PDF)
  slides    bước 3f: chép lại cả slide cho trang có sơ đồ/bảng/biểu đồ
  render    dựng lại book.md + report.html từ kết quả đã có
  route     in quyết định của router cho một file
  zip       nén thư mục kết quả
  samples   Giai đoạn 0: gợi ý / trích trang mẫu
"""
from __future__ import annotations

import argparse
import sys

from .config import load_config


def parse_pages(spec: str | None) -> list[int] | None:
    """'1-5,10,20-22' (trang PDF từ 1) → [0..4, 9, 19..21]."""
    if not spec:
        return None
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a) - 1, int(b)))
        else:
            out.append(int(part) - 1)
    return sorted(set(out))


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["samples"]:  # lệnh con có tham số riêng (vd --pages của extract)
        from .tools.samples import main as samples_main
        samples_main(argv[1:])
        return
    ap = argparse.ArgumentParser(prog="pdf2md", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "ocr", "collect", "figures", "layout", "slides", "render", "route", "zip", "samples"])
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("-i", "--input", help="đè input_pdf trong config")
    ap.add_argument("-o", "--output", help="đè output_dir trong config")
    ap.add_argument("--engine", help="đè engine trong config")
    ap.add_argument("--pages", help="chỉ xử lý các trang PDF này, vd '1-5,57,112-115'")
    ap.add_argument("--only", help="figures: chỉ xử lý các ID này, cách nhau dấu phẩy")
    ap.add_argument("--force", action="store_true", help="figures: xử lý lại cả hình đã có kết quả")
    ap.add_argument("--include-work", action="store_true", help="zip: kèm thư mục _work")
    args = ap.parse_args(argv)

    cfg = load_config(args.config, input_pdf=args.input, output_dir=args.output, engine=args.engine)
    from . import pipeline

    if args.command == "route":
        from .router import route
        print(route(cfg["input_pdf"], cfg["ocr"]))
    elif args.command == "run":
        pipeline.run_all(cfg, pages=parse_pages(args.pages))
    elif args.command == "ocr":
        pipeline.step_ocr(cfg, parse_pages(args.pages))
    elif args.command == "collect":
        pipeline.step_collect(cfg)
    elif args.command == "layout":
        pipeline.step_layout(cfg)
    elif args.command == "slides":
        pipeline.step_slides(cfg)
        pipeline.step_render(cfg)
    elif args.command == "figures":
        only = set(args.only.split(",")) if args.only else None
        pipeline.step_figures(cfg, only=only, force=args.force)
        pipeline.step_render(cfg)
    elif args.command == "render":
        pipeline.step_render(cfg)
    elif args.command == "zip":
        print(pipeline.make_zip(cfg, args.include_work))


if __name__ == "__main__":
    main(sys.argv[1:])
