# pdf2md

Công cụ chuyển sách và tài liệu (PDF scan hoặc điện tử, DOCX, PPTX, XLSX, EPUB) sang **một file Markdown duy nhất**, tối ưu cho Obsidian:

- **Bảng** thành `<table>` HTML.
- **Công thức** thành LaTeX.
- **Sơ đồ** thành Mermaid.
- **Khung ghi chú** thành callout.
- **Ảnh chụp** thành mô tả bằng chữ, ảnh gốc giữ lại để đối chiếu.
- Có **đánh số trang** theo sách in.

Chạy miễn phí bằng model mở trên **Kaggle (2× T4)**.

> Trạng thái: **đang lên kế hoạch**, đang ở Giai đoạn 0–1. Xem [docs/PLAN.md](docs/PLAN.md).

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `docs/PLAN.md` | Kế hoạch đầy đủ: kiến trúc, quyết định, lộ trình, rủi ro |
| `pdf2md/` | Package chính, sẽ viết dần theo từng giai đoạn |
| `notebooks/` | Notebook chạy trên Kaggle (sắp có) |
| `legacy/` | Notebook Colab cùng 2 script gộp batch và tách ảnh đang dùng, đã chạy thử |
| `samples/` | Danh sách trang mẫu dùng để đánh giá |
| `config.yaml` | Mọi tuỳ chọn ở một chỗ |
| `overrides.yaml` | Sửa tay loại hình khi bộ phân loại nhầm |

## Lưu ý

**Không commit file PDF sách** vào repo, vì sách có bản quyền. PDF đặt trong Kaggle Dataset riêng tư.
