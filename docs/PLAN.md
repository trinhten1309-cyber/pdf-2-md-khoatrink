# Kế hoạch: Công cụ chuyển PDF sang Markdown (pdf2md)

## 1. Mục tiêu

Một công cụ chạy **miễn phí, bằng model mở, trên GPU miễn phí** (Kaggle hoặc Colab). Đầu vào là sách hoặc tài liệu (PDF scan, PDF điện tử, DOCX, PPTX, XLSX, EPUB, HTML). Đầu ra là **một file `.md` duy nhất, đọc tốt trong Obsidian**, trong đó:

| Thành phần trong sách | Đầu ra mong muốn |
|---|---|
| Văn bản, tiêu đề, danh sách | Markdown chuẩn, đúng cấp tiêu đề, đúng thứ tự đọc |
| Bảng (kể cả bảng dạng ảnh) | `<table>` HTML |
| Công thức | LaTeX `$...$` / `$$...$$` |
| Khung ghi chú, "Key term", ví dụ | Callout của Obsidian `> [!note]`, hoặc `<div>` |
| Sơ đồ, flowchart | Khối code ` ```mermaid ` (Obsidian tự vẽ), hoặc HTML/CSS |
| Biểu đồ cột, đường | Bảng số liệu HTML (kèm một câu tóm tắt xu hướng) |
| Ảnh chụp, ảnh trang trí (bông hoa…) | **Mô tả bằng chữ** (callout `> [!info]`), ảnh gốc giữ trong callout gập `> [!quote]-` để đối chiếu. Chỉ áp dụng khi chắc chắn là ảnh chụp (xem mục 3a) |

Nội dung kiến thức nằm hết trong file `.md`. Thư mục `assets/` chỉ còn chứa **ảnh gốc để đối chiếu** (quyết định 3). Khi đã tin kết quả, tắt `keep_original_in_details` là xoá được thư mục này.

## 2. Quyết định đã chốt

| # | Câu hỏi | Quyết định |
|---|---|---|
| 1 | Nền tảng chính | **Kaggle** (2× T4, chạy ngầm bằng Save & Run All). Colab chỉ là phương án phụ |
| 2 | Ảnh chụp | **Mô tả bằng chữ**, kèm cơ chế chống nhầm sơ đồ hoặc bảng thành ảnh chụp (mục 3a) |
| 3 | Giữ ảnh gốc để đối chiếu | **Có**, đặt trong callout gập `> [!quote]-` dưới mỗi hình đã chuyển |
| 4 | Đánh số trang | **Có** (xem bước 4) |
| 5 | Repo GitHub | **Có** (xem mục 4) |

## 3. Ràng buộc đã biết

- **Sách mẫu là bản scan**: `AUDITING AND ASSURANCE 17th` nặng 567 MB cho 924 trang, nên bắt buộc phải OCR.
- **GPU T4 (đời Turing)**: chỉ chạy tốt ở fp16, không có bf16 thật. Tài liệu của PaddleOCR-VL khuyên **không dùng vLLM** trên GPU đời 7.x.
- **Không có Docker** trên Colab và Kaggle, nên **không chạy được Marker 2.0** trên GPU (bản này cần Docker cùng NVIDIA Container Toolkit).
- **Giới hạn của các nền tảng miễn phí**: Kaggle cho khoảng 30 giờ GPU mỗi tuần, tối đa khoảng 12 giờ mỗi phiên, có 2× T4. Colab không công bố giới hạn, có 1× T4 và gắn Google Drive được.
- **Giấy phép**: chỉ dùng cá nhân để học, nên Marker, MinerU, PaddleOCR-VL và Qwen3-VL đều dùng hợp lệ.
- **Môi trường đã chạy được**: Colab với `marker-pdf==1.10.2`, torch 2.14.1+cu130, CUDA hoạt động. Không dùng `--force-reinstall`.

## 4. Kiến trúc tổng thể

```
                ┌─────────────────────────────────────────────┐
  File vào ───► │ 0. ROUTER: nhận dạng định dạng              │
                │    DOCX/PPTX/XLSX/EPUB/HTML ─► MarkItDown /  │──► (bỏ qua bước 1–3)
                │                                Pandoc        │
                │    PDF ─► có lớp chữ? (điện tử / scan)       │
                └──────────────────┬──────────────────────────┘
                                   ▼
                ┌─────────────────────────────────────────────┐
                │ 1. CHIA BATCH + CHẠY TIẾP KHI BỊ NGẮT        │
                │    50 trang/batch, bỏ qua batch đã xong,     │
                │    log mỗi batch, 2 GPU chạy song song       │
                └──────────────────┬──────────────────────────┘
                                   ▼
                ┌─────────────────────────────────────────────┐
                │ 2. ENGINE LAYOUT + OCR (thay được)           │
                │    Marker 1.10.2 | MinerU | PaddleOCR-VL     │
                │    → .md + ảnh cắt + metadata từng khối      │
                │      (loại khối, trang, toạ độ)              │
                └──────────────────┬──────────────────────────┘
                                   ▼
                ┌─────────────────────────────────────────────┐
                │ 3. XỬ LÝ HÌNH (VLM local: Qwen3-VL)          │
                │    3a. Phân loại: bảng/công thức/sơ đồ/      │
                │        biểu đồ/khung chữ/ảnh chụp            │
                │    3b. Chuyển đổi theo loại (prompt riêng)   │
                │    3c. Kiểm tra: HTML hợp lệ? Mermaid đúng   │
                │        cú pháp? LaTeX hợp lệ?                │
                │    3d. Lỗi → thử lại 1 lần → vẫn lỗi thì     │
                │        GIỮ ẢNH                                │
                │    3e. Ảnh chụp → xử lý theo cấu hình        │
                └──────────────────┬──────────────────────────┘
                                   ▼
                ┌─────────────────────────────────────────────┐
                │ 4. GỘP + HẬU XỬ LÝ                           │
                │    gộp batch, đánh dấu số trang, bỏ          │
                │    header/footer lặp, nối từ bị gạch nối,    │
                │    chuẩn hoá cấp tiêu đề                     │
                └──────────────────┬──────────────────────────┘
                                   ▼
                ┌─────────────────────────────────────────────┐
                │ 5. XUẤT + BÁO CÁO KIỂM TRA                   │
                │    book.md (+ assets nếu có), report.html    │
                │    liệt kê hình đã chuyển/giữ/lỗi            │
                │    → Google Drive (Colab) hoặc zip (Kaggle)  │
                └─────────────────────────────────────────────┘
```

### Chi tiết từng bước

**Bước 0 – Router**
- Kiểm tra lớp chữ: đọc ngẫu nhiên khoảng 10 trang bằng `pypdf`. Có chữ đọc được thì là PDF điện tử: **tắt `--force_ocr`**, vừa nhanh hơn vừa chính xác hơn. Không có chữ hoặc chữ rác thì là bản scan: bật OCR.
- Office, EPUB, HTML không cần GPU: dùng MarkItDown (docx, pptx, xlsx) hoặc Pandoc (docx, epub). Ảnh nhúng trong các file này cũng đi qua bước 3.

**Bước 1 – Chia batch** (dựa trên Cell 4–5 đã sửa)
- Giữ cơ chế bỏ qua batch đã xong, dọn thư mục dở dang, lưu log từng batch vào `_logs/`.
- Trên Kaggle: GPU 0 chạy các batch lẻ, GPU 1 chạy các batch chẵn (`CUDA_VISIBLE_DEVICES`).

**Bước 2 – Engine OCR**
- Viết dạng "plugin" để thay engine mà không phải sửa các bước khác.
- Đầu ra bắt buộc chung cho mọi engine:
  - file `.md`
  - các ảnh cắt
  - file `blocks.json`, mỗi khối gồm `{id, page, type, bbox, image_path}`
- Engine nào được dùng chính sẽ chọn sau vòng so sánh ở Giai đoạn 1.

**Bước 3a – Phân loại hình: chống nhầm sơ đồ hoặc bảng thành ảnh chụp**

*Nguyên tắc: hai loại nhầm có hậu quả không ngang nhau.*

| Nhầm | Hậu quả |
|---|---|
| Ảnh chụp bị coi là sơ đồ | Chỉ tốn thêm thời gian. Chuyển đổi thất bại thì **giữ ảnh**, không mất gì |
| **Sơ đồ hoặc bảng bị coi là ảnh chụp** | **Mất kiến thức**: nội dung bị thay bằng một câu mô tả |

Vì vậy một hình **chỉ được gán "ảnh chụp" khi mọi tín hiệu đều đồng ý**. Chỉ cần một tín hiệu nghi ngờ là hình đi theo nhánh chuyển đổi.

Có 4 lớp tín hiệu:

1. **Loại khối do engine OCR gán.** `Table`, `Equation`, `Form` thì **không bao giờ** là ảnh chụp. Nhãn `Figure` hay `Picture` chỉ dùng làm gợi ý.
2. **Số chữ nằm trong vùng hình**, lấy từ kết quả OCR của engine: có từ khoảng 5 từ trở lên thì không phải ảnh chụp, vì sơ đồ, bảng và biểu đồ đều có chữ.
3. **Đặc trưng ảnh**, tính bằng OpenCV trên CPU, rất nhanh:
   - số lượng màu và tỉ lệ vùng màu phẳng (sơ đồ ít màu, nhiều mảng phẳng; ảnh chụp nhiều màu, chuyển màu mượt);
   - mật độ đường thẳng ngang và dọc (khung, lưới bảng, trục biểu đồ).
4. **Danh sách câu hỏi có/không cho Qwen3-VL**, thay vì hỏi thẳng "đây là loại gì". Model trả JSON:
   - Có chữ đọc được không?
   - Có ô hoặc lưới bảng không?
   - Có hộp và mũi tên nối nhau không?
   - Có trục toạ độ hoặc cột số liệu không?
   - Có phải ảnh chụp thực tế (người, vật, cây, phong cảnh) không?

   Model trả lời từng câu dễ chính xác hơn tự gán nhãn.

**Quy tắc quyết định:** gán "ảnh chụp" khi và chỉ khi:
- engine không gắn nhãn Table, Equation hay Form, **và**
- có ít hơn 5 từ trong vùng hình, **và**
- đặc trưng ảnh giống ảnh chụp, **và**
- Qwen3-VL trả lời "không" cho mọi câu về chữ, bảng, mũi tên, trục **và** "có" cho câu ảnh chụp thực tế.

Thiếu bất kỳ điều kiện nào thì hình đi theo nhánh chuyển đổi (bước 3b).

**Lưới an toàn nếu vẫn nhầm:**
- Ảnh gốc luôn nằm trong callout gập ngay tại chỗ (quyết định 3), nên không mất thông tin.
- `report.html` có mục riêng **"Ảnh đã mô tả bằng chữ"** dạng lưới ảnh nhỏ. Lướt khoảng 1 phút là phát hiện được hình bị nhầm.
- File `overrides.yaml` cho phép sửa tay (ví dụ `fig_p057_03: diagram`) rồi **chỉ chạy lại bước 3** cho những hình đó, không phải OCR lại.

**Đo ở Giai đoạn 2:** gán nhãn tay cho bộ hình mẫu. Chỉ tiêu bắt buộc: **không có sơ đồ hay bảng nào bị gán nhầm thành ảnh chụp** (bắt đúng 100% nhóm có cấu trúc). Chấp nhận một số ảnh chụp bị gán thành sơ đồ, vì hậu quả chỉ là giữ ảnh. Ngưỡng ở tín hiệu 2 và 3 được chỉnh trên bộ mẫu này.

**Bước 3b–3e – Chuyển đổi hình**
- Model: **Qwen3-VL-8B** (Apache 2.0) trên Kaggle 2× T4, hoặc **Qwen3-VL-4B** trên Colab 1× T4.
- Đầu vào cho mỗi hình: ảnh cắt, khoảng 500 ký tự văn bản trước và sau hình (để hiểu ngữ cảnh), và loại khối do engine gợi ý.
- Quy tắc bắt buộc trong prompt:
  - HTML **không có dòng trống**, chỉ dùng style inline, không dùng `<script>`.
  - Flowchart thì ưu tiên Mermaid.
  - **Không bịa số**: chỗ nào không đọc rõ thì ghi `[?]`.
- Kiểm tra tự động:
  - HTML: phân tích bằng `lxml`.
  - Mermaid: kiểm tra cú pháp bằng `@mermaid-js/mermaid-cli`.
  - LaTeX: kiểm tra bằng KaTeX.
- Tuỳ chọn khi muốn chất lượng cao: dựng HTML thành ảnh bằng Playwright, rồi cho model so với ảnh gốc và chấm điểm.
- Ảnh gốc để đối chiếu: callout gập `> [!quote]- Ảnh gốc` + `> ![Ảnh gốc](assets/…)` (Obsidian không hiện `<img src>` tương đối trong `<details>`). Có thể tắt sau khi đã tin kết quả.
- Định dạng cho ảnh chụp:
  ```
  > [!info] Ảnh minh hoạ (trang 57)
  > Ảnh chụp một nhóm kiểm toán viên đang họp…
  ```
  Ngay dưới là callout gập chứa ảnh gốc.

**Bước 4 – Gộp**
- Dùng lại logic của `merge_marker_batches.py` (đã chạy thử, hoạt động đúng).
- **Đánh số trang (quyết định 4):** chèn dấu trang **hiện được** trong Obsidian nhưng không làm rối mục lục:
  ```
  <div align="right"><sub>— Trang 57 (PDF p.63) —</sub></div>
  ```
  - *Số trang in trên sách* (57) thường khác *số trang PDF* (63) vì có phần bìa và mục lục đánh số La Mã.
  - Công cụ đọc số trang in từ header hoặc footer **trước khi xoá chúng**, nên hiển thị được cả hai số.
  - Trang không đọc được số in thì chỉ ghi số trang PDF.
  - Marker hỗ trợ tách trang qua `--paginate_output`.
- Sau khi đã lấy số trang, bỏ header và footer lặp lại (tên chương, số trang ở đầu và chân mỗi trang).

**Bước 5 – Xuất và báo cáo**
- Báo cáo kiểm tra liệt kê từng hình kèm loại, kết quả (đã chuyển / giữ ảnh / lỗi) và số trang, để soát lại thủ công những chỗ đáng ngờ.
- Báo cáo có mục riêng dạng lưới ảnh nhỏ cho các hình đã **mô tả bằng chữ** (xem 3a).
- **Trên Kaggle:**
  - PDF được tải lên dưới dạng **Kaggle Dataset riêng tư**.
  - Kết quả nằm trong `/kaggle/working/`, cuối notebook nén thành zip để tải về rồi chép lên Drive.
  - (Làm sau, tuỳ chọn) tự đẩy lên Drive bằng `rclone`, với khoá lưu trong Kaggle Secrets.

## 5. Cấu trúc mã nguồn (repo GitHub)

```
pdf2md/
├── config.yaml              # mọi tuỳ chọn ở một chỗ
├── pdf2md/
│   ├── router.py            # nhận dạng định dạng, scan hay điện tử
│   ├── batching.py          # chia batch, chạy tiếp khi bị ngắt, log, đa GPU
│   ├── engines/
│   │   ├── base.py          # giao diện chung: run(pdf, pages) -> md + blocks.json
│   │   ├── marker.py
│   │   ├── mineru.py
│   │   └── paddle.py
│   ├── figures/
│   │   ├── signals.py       # đếm chữ trong vùng hình, đặc trưng OpenCV
│   │   ├── classify.py      # gộp 4 lớp tín hiệu + quy tắc quyết định
│   │   ├── convert.py
│   │   ├── validate.py
│   │   └── prompts/         # prompt riêng cho từng loại hình
│   ├── photos.py            # describe | drop | base64 | keep
│   ├── office.py            # MarkItDown / Pandoc
│   ├── pages.py             # đọc số trang in, chèn dấu trang, bỏ header/footer
│   ├── merge.py
│   └── report.py
├── notebooks/
│   ├── kaggle_run.ipynb     # chạy chính, Save & Run All
│   └── colab_run.ipynb      # sách nhỏ, cần gắn Drive
├── overrides.yaml           # sửa tay loại hình, chạy lại riêng bước 3
├── legacy/                  # notebook Colab và 2 script cũ (đã chạy thử)
└── samples/                 # danh sách trang mẫu (không đưa PDF có bản quyền lên repo)
```

Code đặt trên **GitHub** (repo **riêng tư**). Notebook Kaggle chỉ cần `git clone` rồi chạy, nên sửa code một chỗ là cả Kaggle và Colab đều được cập nhật.
- **Không đưa file PDF sách lên repo** vì sách có bản quyền. PDF nằm trong Kaggle Dataset riêng tư.
- Repo riêng tư thì Kaggle cần một GitHub token, lưu trong **Kaggle Secrets**, để clone.

Ví dụ `config.yaml`:

```yaml
engine: marker            # marker | mineru | paddle (chọn sau Giai đoạn 1)
pages_per_batch: 50
ocr: auto                 # auto | force | off
figures:
  enabled: true
  photo_min_words: 5        # >= 5 từ trong vùng hình thì không phải ảnh chụp
  vlm: Qwen/Qwen3-VL-8B-Instruct
  keep_original_in_details: true
  max_retries: 1
photos: describe          # quyết định 2
pages:
  marker: visible         # visible | comment | off
  show_printed_number: true
input_pdf: /kaggle/input/acca-auditing/AUDITING AND ASSURANCE 17th (sach cho Kiem toan).pdf
output_dir: /kaggle/working/output
```

## 6. Lộ trình theo giai đoạn

| # | Giai đoạn | Việc chính | Kết quả / tiêu chí đạt |
|---|---|---|---|
| 0 | **Bộ mẫu** | Chọn khoảng 30 trang mẫu từ sách Kiểm toán, có đủ: bảng, sơ đồ, công thức, khung "Key term", ảnh chụp, trang chữ dày | Thư mục `samples/` và checklist những gì phải đúng ở mỗi trang |
| 1 | **So sánh engine** | Chạy Marker 1.10.2, MinerU (backend pipeline) và PaddleOCR-VL-1.6 (engine Paddle) trên bộ mẫu, trên Kaggle | Bảng so sánh: số giây mỗi trang, độ đúng của chữ, bảng và cấp tiêu đề. **Chọn engine chính** |
| 2 | **Xử lý hình (MVP)** | Gán nhãn tay 30–50 hình mẫu. Thử bộ phân loại 3a. Qwen3-VL chuyển đổi, xuất file đặt kết quả cạnh ảnh gốc | **Không có sơ đồ hay bảng nào bị nhầm thành ảnh chụp.** Tỉ lệ chuyển đạt theo từng loại. Chọn 8B hay 4B |
| 3 | **Kiểm tra và dự phòng** | Kiểm tra HTML, Mermaid và LaTeX, thử lại khi lỗi, giữ ảnh khi thất bại, xử lý ảnh chụp theo cấu hình | Không còn hình nào hiển thị lỗi trong Obsidian |
| 4 | **Ghép pipeline** | Gom tất cả vào package và `kaggle_run.ipynb`: 2 GPU, chạy tiếp khi bị ngắt, log, báo cáo | Một lần Save & Run All ra `book.md` và `report.html` |
| 5 | **Định dạng khác** | Router cho DOCX, PPTX, XLSX, EPUB, HTML | Chuyển được một file mẫu của mỗi định dạng |
| 6 | **Chạy thật và tinh chỉnh** | Chạy trọn 924 trang, soát báo cáo, sửa prompt và hậu xử lý | Sách hoàn chỉnh dùng được để ôn thi |

Thứ tự này cố ý **đo trước, xây sau**. Giai đoạn 1 và 2 trả lời hai câu hỏi lớn nhất: engine nào tốt nhất cho sách scan, và model local có đủ giỏi với sơ đồ không. Có câu trả lời rồi mới đầu tư viết pipeline đầy đủ.

## 7. Rủi ro và cách giảm

| Rủi ro | Mức độ | Cách giảm |
|---|---|---|
| Sơ đồ hoặc bảng bị nhầm thành ảnh chụp, nên chỉ còn câu mô tả | **Cao** | 4 lớp tín hiệu, chỉ gán ảnh chụp khi mọi tín hiệu đồng ý (3a). Ảnh gốc giữ trong callout gập. Lưới ảnh nhỏ trong báo cáo. Sửa tay bằng `overrides.yaml` |
| Model nhỏ bịa số hoặc nối sai sơ đồ | **Cao** (tài liệu ôn thi) | Prompt cấm đoán và dùng `[?]` khi không rõ. Giữ ảnh gốc trong callout gập. Tuỳ chọn chấm điểm bằng cách dựng lại hình rồi so sánh. Hình khó thì giữ ảnh |
| Qwen3-VL ở fp16 bị lỗi tràn số trên T4 | Trung bình | Kiểm tra ngay ở Giai đoạn 2. Dự phòng: bản nén 4-bit (GGUF hoặc AWQ), hoặc InternVL3.5-8B |
| Chưa có benchmark nào đo việc chuyển sơ đồ sang Mermaid | Trung bình | Tự đo trên bộ mẫu ở Giai đoạn 2 |
| Kaggle hoặc Colab ngắt phiên giữa chừng | Trung bình | Chạy tiếp theo batch (đã có), lưu kết quả xử lý hình theo từng hình |
| HTML làm hỏng hiển thị Markdown trong Obsidian | Thấp | Không để dòng trống trong khối HTML. Ưu tiên Mermaid và callout có sẵn của Obsidian |
| File `.md` quá nặng nếu nhúng base64 | Thấp | Mặc định `photos: describe`. Chỉ dùng base64 cho số ít ảnh |
| Engine cắt sai hình trên trang scan | Trung bình | So sánh ở Giai đoạn 1. Báo cáo ghi lại các hình đáng ngờ |

## 8. Việc làm ngay

1. **Tạo repo GitHub riêng tư** và đẩy khung dự án lên (đã dựng sẵn).
2. **Tải PDF lên Kaggle** dưới dạng Dataset riêng tư.
3. Chạy xong Marker 1.10.2 cho sách Kiểm toán. Đây là đường cơ sở để so sánh.
4. Chọn 30 trang mẫu (Giai đoạn 0).
5. Viết notebook Kaggle cho Giai đoạn 1 (so sánh engine) và Giai đoạn 2 (phân loại và chuyển đổi hình).

## 9. Tiến độ triển khai

### Đã xong (code + test trên CPU)

| Bước / giai đoạn | Mã nguồn | Ghi chú |
|---|---|---|
| 0. Router | `pdf2md/router.py`, `pdf2md/office.py` | Kiểm tra lớp chữ bằng `pypdf` trên 10 trang ngẫu nhiên, có chấm "chữ rác". Office/EPUB qua Pandoc hoặc MarkItDown, ảnh nhúng cũng đi qua bước 3 |
| 1. Chia batch | `pdf2md/batching.py` | Thư mục `.partial` + file `DONE` (không nhận nhầm batch dở dang), log `_logs/`, N GPU chạy xen kẽ, `time_budget_hours` để kịp lưu trước khi Kaggle ngắt phiên |
| 2. Engine | `pdf2md/engines/` | Marker 1.10.2, MinerU (pipeline), PaddleOCR-VL. Mọi engine ra cùng định dạng: `batch.md` (dấu trang chung) + `images/` + `blocks.json` |
| 3a. Phân loại hình | `pdf2md/figures/signals.py`, `classify.py` | Đủ 4 lớp tín hiệu. Tín hiệu không đo được mặc định tính là **phản đối** gán ảnh chụp (`missing_signal: disagree`) |
| 3b–3e. Chuyển hình | `pdf2md/figures/convert.py`, `prompts/`, `vlm.py`, `validate.py` | Prompt riêng cho từng loại. Kiểm tra bằng lxml, mermaid-cli, KaTeX (hoặc bản cơ bản nếu thiếu). Thử lại 1 lần, vẫn lỗi thì giữ ảnh. Lưu kết quả từng hình để chạy tiếp; `overrides.yaml` chỉ xử lý lại hình bị sửa |
| 4. Gộp + trang | `pdf2md/merge.py`, `pdf2md/pages.py` | Đọc số trang in từ header/footer (lọc theo độ lệch phổ biến nhất, hỗ trợ số La Mã) **trước khi** xoá header/footer lặp. Nối từ bị gạch nối, chuẩn hoá cấp tiêu đề, dấu trang `visible/comment/off` |
| 5. Báo cáo | `pdf2md/report.py`, `pipeline.make_zip` | `report.html` có lưới "Ảnh đã mô tả bằng chữ", danh sách hình lỗi, bảng mọi hình kèm tín hiệu |
| Giai đoạn 0 | `pdf2md/tools/samples.py`, `samples/` | `suggest` gợi ý trang theo đặc trưng ảnh (lưới ảnh nhỏ), `extract` trích PDF mẫu + `sample_map.json` |
| Giai đoạn 1 | `pdf2md/tools/compare.py`, `notebooks/kaggle_phase1_engines.ipynb` | Giây/trang, tiêu đề theo cấp, bảng, công thức, hình, chấm theo `samples/checklist.yaml`, độ giống chữ với `samples/reference/` |
| Giai đoạn 2 | `pdf2md/tools/eval_figures.py`, `notebooks/kaggle_phase2_figures.ipynb` | Kiểm tra fp16 trên T4, tạo file nhãn mẫu, đếm nhầm nguy hiểm (phải bằng 0), dò lại ngưỡng từ tín hiệu đã lưu, không cần chạy lại VLM |
| Giai đoạn 4 | `pdf2md/pipeline.py`, `notebooks/kaggle_run.ipynb`, `colab_run.ipynb` | Save & Run All. Chạy tiếp từ output của version trước (`RESUME_FROM`) |

### Thay đổi so với bản kế hoạch ban đầu

- **Marker giữ lại header/footer** (`keep_pageheader_in_output`, `keep_pagefooter_in_output`) để `pages.py` đọc được số trang in, sau đó tự xoá. Nếu engine vẫn bỏ mất số trang: đặt `pages.printed_offset` và `pages.body_start` trong `config.yaml`.
- **Đếm chữ trong hình (tín hiệu 2):** Marker không trả chữ nằm trong vùng hình, nên dùng RapidOCR (CPU) hoặc Tesseract để đếm. Không có công cụ nào thì tín hiệu này "không đo được", và hình **không** bị gán ảnh chụp.
- **Đường kẻ (tín hiệu 3)** đo trên biên ảnh thay vì vùng mực, để mảng tối lớn trong ảnh chụp không bị tính là đường kẻ.
- Dòng tiêu đề Markdown không bao giờ bị coi là header lặp (tránh xoá nhầm kiểu "Activity 3.1", "Activity 3.2").

### Việc còn lại (cần GPU hoặc PDF thật, làm trên Kaggle)

1. Giai đoạn 0: chạy `samples suggest` trên sách, chọn khoảng 30 trang, điền `samples/README.md` và `samples/checklist.yaml`.
2. Giai đoạn 1: chạy `kaggle_phase1_engines.ipynb` với 3 engine. **Kiểm chứng adapter MinerU và PaddleOCR-VL**, vì API hai engine này đổi nhanh và adapter được viết theo tài liệu, chưa chạy thật. Chọn engine chính.
3. Giai đoạn 2: chạy `kaggle_phase2_figures.ipynb`, gán nhãn `samples/figure_labels.yaml`, dò ngưỡng, chọn 8B hay 4B. Sửa prompt trong `pdf2md/figures/prompts/` nếu chất lượng chưa đạt.
4. Giai đoạn 3 và 6: soát `report.html` trên sách thật rồi tinh chỉnh.
