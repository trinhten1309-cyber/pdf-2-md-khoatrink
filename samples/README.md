# Bộ trang mẫu (Giai đoạn 0)

Chọn khoảng 30 trang PDF có đủ các loại nội dung. Chỉ ghi **số trang** ở đây, **không** lưu PDF
lên repo (sách có bản quyền, `.gitignore` đã chặn `*.pdf`).

## Quy trình

1. **Gợi ý trang** (chạy local hoặc trên Kaggle, chỉ cần CPU):

   ```bash
   pip install pypdfium2 opencv-python-headless
   python -m pdf2md samples suggest --pdf "sach.pdf" --out samples_suggest
   ```

   Mở `samples_suggest/index.html`: lưới ảnh nhỏ các trang có khả năng là bảng, ảnh chụp,
   chữ dày, sơ đồ, cùng một nhóm trang ngẫu nhiên. Chọn khoảng 30 trang bằng mắt.

2. **Ghi lại** các trang đã chọn vào bảng dưới và vào `checklist.yaml` (điều phải đúng ở từng trang).

3. **Trích PDF mẫu** rồi tải lên Kaggle Dataset riêng tư (ví dụ `acca-samples`):

   ```bash
   python -m pdf2md samples extract --pdf "sach.pdf" --pages "12,57,63-64,..." --out samples_out/sample.pdf
   ```

   Lệnh tạo `sample.pdf` và `sample_map.json` (trang trong PDF mẫu → trang gốc). Commit
   `sample_map.json` vào `samples/` (file này không chứa nội dung sách).

4. (Tuỳ chọn) Gõ tay văn bản chuẩn của vài trang chữ dày vào `reference/p0057.md` (số trang PDF gốc, 4 chữ số)
   để Giai đoạn 1 tính độ giống chữ.

5. Giai đoạn 2: sau khi chạy phân loại hình, tạo `figure_labels.yaml` (gán nhãn tay từng hình) bằng
   `python -m pdf2md.tools.eval_figures --work <output>/_work --template samples/figure_labels.yaml`.

## Danh sách trang

| Trang PDF | Loại nội dung | Điều phải đúng |
|---|---|---|
| | bảng | |
| | sơ đồ / flowchart | |
| | công thức | |
| | khung Key term / ví dụ | |
| | ảnh chụp | |
| | trang chữ dày | |
