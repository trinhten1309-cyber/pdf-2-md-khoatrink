#!/usr/bin/env python3
"""
merge_marker_batches.py

Gop nhieu thu muc output cua Marker (moi thu muc = 1 batch / 1 PAGE_RANGE)
thanh 1 bo .md + anh duy nhat, khong bi trung ten anh giua cac batch.

Cach dung (chay tren Colab hoac may local, khong can cai them gi):

    python merge_marker_batches.py \
        --batches /path/batch1/ten-sach /path/batch2/ten-sach /path/batch3/ten-sach \
        --output /path/merged \
        --name ten-sach

Luu y:
- Thu tu trong --batches PHAI dung thu tu trang (batch1 la cac trang dau,
  batch2 la cac trang tiep theo, ...).
- Script tu do file .md o 2 kieu thu muc: .md nam truc tiep trong thu muc
  batch, hoac nam trong 1 subfolder con (kieu marker mac dinh hay tao).
"""

import argparse
import re
import shutil
from pathlib import Path


IMAGE_EXTENSIONS = {".jpeg", ".jpg", ".png", ".gif", ".webp"}


def find_md_and_folder(batch_path: Path):
    """Tim file .md trong 1 thu muc batch (truc tiep hoac trong subfolder con)."""
    md_candidates = list(batch_path.glob("*.md"))
    if md_candidates:
        return md_candidates[0], batch_path

    subfolders = [p for p in batch_path.iterdir() if p.is_dir()]
    for sub in subfolders:
        md_candidates = list(sub.glob("*.md"))
        if md_candidates:
            return md_candidates[0], sub

    raise FileNotFoundError(f"Khong tim thay file .md nao trong {batch_path}")


def merge_batches(batch_dirs, output_dir: Path, book_name: str):
    output_dir.mkdir(parents=True, exist_ok=True)
    merged_md_parts = []

    for i, batch_dir in enumerate(batch_dirs, start=1):
        prefix = f"batch{i}__"
        md_path, content_folder = find_md_and_folder(batch_dir)
        md_text = md_path.read_text(encoding="utf-8")

        image_files = [
            p for p in content_folder.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        ]

        for img_path in image_files:
            old_name = img_path.name
            new_name = prefix + old_name
            shutil.copy2(img_path, output_dir / new_name)
            md_text = re.sub(re.escape(old_name), new_name, md_text)

        merged_md_parts.append(md_text.strip())
        print(f"  Batch {i}: {md_path} ({len(image_files)} anh) -> OK")

    merged_md = "\n\n".join(merged_md_parts) + "\n"
    final_md_path = output_dir / f"{book_name}.md"
    final_md_path.write_text(merged_md, encoding="utf-8")

    print(f"\nHoan tat. File gop: {final_md_path}")
    print(f"Toan bo anh nam cung thu muc: {output_dir}")


def main():
    parser = argparse.ArgumentParser(
        description="Gop nhieu batch output cua Marker thanh 1 file .md + anh duy nhat."
    )
    parser.add_argument(
        "--batches", nargs="+", required=True,
        help="Danh sach thu muc batch, DUNG THU TU trang (batch1 truoc, batch2 sau...)"
    )
    parser.add_argument("--output", required=True, help="Thu muc ket qua sau khi gop")
    parser.add_argument("--name", required=True, help="Ten file .md cuoi cung (khong can duoi .md)")
    args = parser.parse_args()

    batch_dirs = [Path(b) for b in args.batches]
    for b in batch_dirs:
        if not b.exists():
            raise SystemExit(f"Loi: khong tim thay thu muc batch: {b}")

    merge_batches(batch_dirs, Path(args.output), args.name)


if __name__ == "__main__":
    main()
