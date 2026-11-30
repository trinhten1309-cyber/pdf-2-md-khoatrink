#!/usr/bin/env python3
"""
organize_images.py

Tach rieng anh ra 1 thu muc con "images/" ben trong thu muc merged,
de thu muc chinh chi con lai file .md (de tim, de mo trong Obsidian
hoac trong Google Drive/File Explorer), va tu dong sua lai duong dan
anh trong file .md cho khop voi vi tri moi.

Cach dung (chay tren Colab hoac may local, khong can cai them gi):

    python organize_images.py --folder "/duong/dan/toi/thu-muc/merged"

Sau khi chay xong, thu muc merged se co dang:
    merged/
        f5-bpp-workbook-2026-grey.md   <- chi con 1 file nay o ngoai
        images/
            batch1__page_0_Figure_0.jpeg
            batch1__page_1_Picture_5.jpeg
            ...
"""

import argparse
import re
from pathlib import Path


IMAGE_EXTENSIONS = {".jpeg", ".jpg", ".png", ".gif", ".webp"}


def organize(folder: Path):
    if not folder.exists():
        raise SystemExit(f"Khong tim thay thu muc: {folder}")

    md_files = list(folder.glob("*.md"))
    if not md_files:
        raise SystemExit(f"Khong tim thay file .md nao truc tiep trong {folder}")

    image_files = [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]

    if not image_files:
        print("Khong co anh nao can chuyen, chi sua duong dan (neu co) va thoat.")
        return

    images_dir = folder / "images"
    images_dir.mkdir(exist_ok=True)

    for img in image_files:
        img.rename(images_dir / img.name)

    for md_path in md_files:
        text = md_path.read_text(encoding="utf-8")
        for img in image_files:
            text = re.sub(re.escape(img.name), f"images/{img.name}", text)
        md_path.write_text(text, encoding="utf-8")
        print(f"Da cap nhat link anh trong: {md_path.name}")

    print(f"\nDa chuyen {len(image_files)} anh vao: {images_dir}")
    print(f"Thu muc {folder} gio chi con file .md o ngoai, de tim, de mo.")


def main():
    parser = argparse.ArgumentParser(
        description="Tach anh ra thu muc con 'images/' va sua lai link trong file .md."
    )
    parser.add_argument("--folder", required=True, help="Thu muc chua file .md + anh (thu muc merged)")
    args = parser.parse_args()

    organize(Path(args.folder))


if __name__ == "__main__":
    main()