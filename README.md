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
pip install -e ".[mineru,vlm,signals,layout]"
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

## PDF dạng ảnh (scan)

Router xét **từng trang**: trang có lớp chữ đi đường thường, trang chỉ có ảnh đi đường OCR (file lẫn cả hai vẫn được,
mỗi loại một batch). Với trang ảnh, pipeline làm thêm:

| Bước | Việc | Tuỳ chọn |
|---|---|---|
| Làm sạch | Render 300 dpi, xoay thẳng (±5°), khử nhiễu, tăng tương phản → `_work/scan_clean.pdf` | `scan_prep` |
| OCR | MinerU `-m ocr` (bố cục + toạ độ, bảng HTML); dòng điểm tin cậy thấp được tô `==…==` để soát | `engine_options.low_confidence` |
| Vá dòng | OCR lại cả trang trên CPU (RapidOCR), chèn dòng MinerU bỏ sót (thường là dòng đầu khung màu), tách số huy hiệu dính chữ, tách chữ dính khi cặp từ có ở chỗ khác trong sách, trả số cho tiêu đề băng màu, tách lại gạch đầu dòng bị gộp (dò chấm "•" cạnh dòng), xoá header chạy ("Your Notes") và chữ rác `==…==` không dòng OCR nào xác nhận; dòng sát mép dưới chỉ coi là footer khi lặp giữa các trang → `_work/ocr_filled.tsv` | `ocr_fill` |
| Sơ đồ | Dò trang có ≥3 ô màu chứa chữ, vẽ lại thành SVG (OpenCV: khung, mũi tên, ngoặc, màu; chữ OCR đặt đúng chỗ, thay bằng chữ MinerU khi giống); tiêu đề trang vẫn ở Markdown | `layout.scan`, `layout.scan_min_boxes` |
| Bảng | Bảng số liệu MinerU trải thành dòng chữ được dựng lại theo hàng/cột của dòng OCR | (cùng bước sơ đồ) |
| Chép lại | Trang ảnh có bảng, có bảng số dựng được từ dòng OCR, hoặc có chỗ `==…==` được Qwen chép lại cả trang (bảng không khung MinerU hay lệch hàng) | `slides.scan_trouble` |
| Kiểm tra | Bản VLM chép lại trang ảnh phải giữ ≥80% chữ OCR, không thêm chữ/số, **không thiếu số nào** có trong ảnh (bỏ qua "$000", huy hiệu "01", số OCR đọc thiếu một chữ số; chữ có trong bản MinerU không tính là bịa); không đạt thì giữ chữ OCR + ảnh gốc. Bản bị loại được lưu (`rejected`) và tự kiểm lại bằng CPU ở lần chạy sau | `slides.min_coverage` |

Chữ trong SVG chỉ lấy từ OCR nên không có chữ bịa. `slides.compare_scan: true` cho Qwen chép lại cả trang sơ đồ ảnh
đã clone, để so hai cách (đầu ra vẫn dùng bản OpenCV).

## Test

```bash
pip install -e ".[dev,signals]"
```

```bash
pytest
```

## Lưu ý

**Không commit file PDF sách** vào repo, vì sách có bản quyền. PDF đặt trong Kaggle Dataset riêng tư.
