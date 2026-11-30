# pdf2md

Công cụ chuyển sách và tài liệu (PDF scan hoặc điện tử, DOCX, PPTX, XLSX, EPUB) sang **một file Markdown duy nhất**, tối ưu cho Obsidian:

- **Bảng** thành `<table>` HTML.
- **Công thức** thành LaTeX.
- **Sơ đồ** thành Mermaid.
- **Khung ghi chú** thành callout.
- **Ảnh chụp** thành mô tả bằng chữ, ảnh gốc giữ lại để đối chiếu.
- Có **đánh số trang** theo sách in.

Chạy miễn phí bằng model mở trên **Kaggle (2× T4)**.

> Trạng thái: **đã có code cho toàn bộ pipeline** (bước 0–5) cùng công cụ cho Giai đoạn 0–2.
> Phần cần GPU (engine OCR, Qwen3-VL) **chưa được chạy thật**, việc này làm ở Giai đoạn 1–2 trên Kaggle.
> Xem [docs/PLAN.md](docs/PLAN.md), mục 9.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `docs/PLAN.md` | Kế hoạch đầy đủ: kiến trúc, quyết định, lộ trình, rủi ro, tiến độ |
| `pdf2md/` | Package chính (router, batch, engine, xử lý hình, gộp, báo cáo) |
| `pdf2md/tools/` | Công cụ Giai đoạn 0–2: gợi ý/trích trang mẫu, so sánh engine, đánh giá bộ phân loại |
| `notebooks/` | Notebook Kaggle (Giai đoạn 1, Giai đoạn 2, chạy chính) và Colab |
| `tests/` | Test chạy trên CPU (engine giả, VLM giả) |
| `legacy/` | Notebook Colab cùng 2 script gộp batch và tách ảnh cũ, đã chạy thử |
| `samples/` | Danh sách trang mẫu, checklist, nhãn hình |
| `config.yaml` | Mọi tuỳ chọn ở một chỗ |
| `overrides.yaml` | Sửa tay loại hình khi bộ phân loại nhầm |

## Dùng nhanh

```bash
pip install -e ".[marker,vlm,signals]"
```

```bash
python -m pdf2md run -c config.yaml -i "sach.pdf" -o output
```

Kết quả nằm trong `output/`: `<tên sách>.md`, `assets/` (ảnh gốc để đối chiếu) và `report.html`.

| Lệnh | Việc |
|---|---|
| `python -m pdf2md run` | Chạy trọn bước 0–5 (chạy lại thì bỏ qua batch và hình đã xong) |
| `python -m pdf2md ocr --pages 1-60` | Chỉ OCR (bước 0–2), có thể giới hạn số trang |
| `python -m pdf2md figures` | Chỉ chạy lại bước 3, dùng sau khi sửa `overrides.yaml` |
| `python -m pdf2md render` | Dựng lại `.md` và `report.html` (ví dụ sau khi đổi `photos` hay `pages.marker`) |
| `python -m pdf2md samples suggest` / `extract` | Giai đoạn 0: gợi ý và trích trang mẫu |
| `python -m pdf2md.tools.compare` | Giai đoạn 1: so sánh engine |
| `python -m pdf2md.tools.eval_figures --tune` | Giai đoạn 2: đánh giá bộ phân loại hình, dò ngưỡng |

Trên Kaggle: dùng `notebooks/kaggle_run.ipynb` (Save & Run All). Hướng dẫn nằm ngay trong notebook.

## Test

```bash
pip install -e ".[dev,signals]"
```

```bash
pytest
```

## Lưu ý

**Không commit file PDF sách** vào repo, vì sách có bản quyền. PDF đặt trong Kaggle Dataset riêng tư.
