# Session handoff — thử PDF ảnh thật + thử train Qwen 4B (2026-12-26)

Tài liệu bàn giao để một session mới (hoặc chính bạn) làm tiếp, không cần đọc lại cuộc trò chuyện cũ.
Viết bằng tiếng Việt, ngắn, đọc được trên điện thoại.

---

## 1. Quy tắc bắt buộc (người dùng đặt, giữ nguyên)

- Chỉ làm và push trên nhánh **`claude/zen-goodall-hcu18s`** (PR #1). **Không bao giờ merge vào `main`.**
- Mọi lệnh Kaggle chạy với `KAGGLE_API_TOKEN=proxy-injected KAGGLE_USERNAME=khoatrink`. Token thật nằm
  trong *network secret* của môi trường cloud; **không bao giờ hỏi hay dán token**.
- **Không commit** PDF, ảnh trang hay nội dung sách (có bản quyền). Không đưa bản scan giả lập hay script tạo
  nó vào repo. **Không tự tạo bản scan giả lập.**
- Dataset và kernel Kaggle **luôn để riêng tư**.
- GPU Kaggle: luôn chừa ≥ 2 giờ/tuần, dừng nếu còn < 4 giờ. **Không chạy cả sách khi chưa hỏi.**
- Không chi tiền Claude API. Không ghi tên model trong commit.
- Không đụng tới lịch soát lô SBR đang chạy ở session khác.
- Trả lời người dùng bằng tiếng Việt, ngắn gọn; chỉ nhắn khi có kết quả đáng kể.

## 2. Repo làm gì (tóm tắt 1 phút)

`pdf2md` chuyển sách PDF (SAPP ACCA SBR, 1404 trang) sang Markdown cho Obsidian. Các bước:
route → ocr (MinerU; trang scan dùng `-m ocr`, chữ tin cậy thấp đánh `==…==`) → collect (RapidOCR đọc lần
2, sửa từ, soát số) → figures (Qwen3-VL-8B) → layout (dựng SVG; trang scan dùng OpenCV `cvclone`) →
slides (Qwen chép lại cả trang, kiểm bằng `slide_problem`) → render. Sơ đồ dễ hiểu:
artifact "flowchart repo" (https://claude.ai/artifact/E2UrimfMiJd7FtSf5oXuRH).

## 3. Việc đã xong

### 3.1 Thử PDF ảnh thật (`ocr: auto`) — XONG, đã ghi vào `docs/VISUAL_CHECK.md`
- File: `SAPP_ACCA_SBR_Slide_Present_2425ver3.pdf` bản scan (dataset riêng tư `khoatrink/sbr-scan`),
  1404 trang, 0 trang có chữ. Bản PDF chữ cùng sách: `khoatrink/strategic-business-reporting-acca` (làm đáp án).
- 30 trang thử (số trang gốc): 107, 141, 160, 178, 188, 239, 285, 303, 311, 327, 345, 381, 385, 387, 402,
  437, 445, 545, 548, 560, 571, 584, 634, 869, 983, 1039, 1058, 1206, 1306, 1384
  → dataset `khoatrink/sbr-scan-cut` (`sbr_scan_cut30.pdf` + map; v2 thêm bản 5 trang).
- Kết quả cuối: **17 Đúng / 11 Nhỏ / 2 Sai** (lần đầu 9/13/8; bản giả lập cũ 7/16/1). Sai còn lại: p188
  (SVG được ưu tiên hơn bản Qwen đạt), p402 (phân số trong ô bảng).
- Commit cuối của phần này: `cabcc4a` (đã push; code dataset `khoatrink/pdf2md-code` cũng ở `cabcc4a`).
  Session khác đã push thêm `b42683a` (render giữ ảnh khi hình chuyển không có chữ).
- Ước tính cả sách bản scan: ≈ 13 giờ GPU, cần ≥ 2 phiên Kaggle — **chưa chạy, phải hỏi trước**.

### 3.2 Thử train (fine-tune LoRA) Qwen3-VL-4B — ĐANG DỞ
Mục tiêu: so "viết prompt chi tiết" với "train AI" cho bước Qwen chép trang scan.

- Dữ liệu: ảnh trang scan → Markdown của chính trang đó từ bản PDF chữ (kết quả CPU cả sách, dataset
  `khoatrink/pdf2md-out-sbr`, file `pdf2md-output.tar.gz`). Chỉ trang chữ/bảng (bỏ trang có ảnh/SVG/Mermaid),
  bỏ 30 trang test và trang kề ±1. 460 trang train, 20 val, 30 test (danh sách nằm trong script).
- Kernel riêng tư **`khoatrink/sbr-qwen4b-lora-trial`** tự tạo dữ liệu từ 2 dataset `khoatrink/sbr-scan` và
  `khoatrink/pdf2md-out-sbr` (không phải upload dữ liệu → tránh lỗi 429 khi tạo dataset).
- Script (đã lưu vào repo, không chứa nội dung sách):
  - `scripts/ft/train_qwen_lora.py` — kernel Kaggle (LoRA r=16, lr 1e-4, accum 8, fp16, 1 epoch, prompt ngắn
    "Transcribe this study-book page into clean Obsidian Markdown."). GPU1 chạy Qwen 4B gốc + prompt chi
    tiết của pipeline; GPU0 train rồi chép 30 trang test. Lượt 2 đã tắt phần 4B gốc (đã có kết quả).
  - `scripts/ft/kernel-metadata.json` — metadata kernel (riêng tư, T4, internet bật).
  - `scripts/ft/prep_pages.py` — bản chọn trang + tạo ảnh chạy cục bộ (để tham khảo).
  - `scripts/ft/score.py` — chấm tự động: phủ chữ, số mất, số lạ, `slide_problem` so với lớp chữ PDF thật.

**Lượt 1 (version 1, chạy xong ~12:24 UTC, ≈ 17 phút GPU):**
- fp16 chạy được trên T4 (không tràn số). Train ~24 s/bước (8 mẫu).
- val loss trước train 0,389; train loss giảm 0,3 → 0,05–0,1 tới bước 30/58 thì **tiến trình train chết**
  (exit 1, không có lý do trong `train.log`; nghi thiếu bộ nhớ GPU ở trang dài).
- Qwen 4B gốc (prompt chi tiết) chép đủ 30 trang, 21 s/trang:

| Bản | Trang | Phủ chữ TB | Số mất | Số lạ | Đạt kiểm tra |
|---|---|---|---|---|---|
| 8B gốc (pipeline hiện tại) | 25 | 0,966 | 1 | 8 | 24 |
| 4B gốc, prompt chi tiết | 30 | 0,964 | 3 | 9 | 29 |
| 4B train, prompt ngắn | — | chờ lượt 2 | | | |

**Lượt 2 (version 2, đẩy 14:15 UTC, lúc bàn giao 14:17 UTC đang `queued`):**
- Sửa: bỏ mẫu > 2600 token (`MAX_TOK`), bắt lỗi từng mẫu và ghi vào log, lưu adapter (`lora/`) trước khi
  chấm, ghi stderr vào `train_stderr.log`.
- Kernel chạy trên Kaggle tự nó (không phụ thuộc session này). Dự kiến ≈ 40 phút GPU sau khi hết xếp hàng.
- Output cần lấy: `train.log`, `train_stderr.log`, `eval_lora4b.json` (+ `lora/` nếu muốn dùng tiếp).

## 4. Việc tiếp theo (theo thứ tự)

1. Kiểm tra kernel: `python3 scripts/kaggle/kaggle_ctl.py status --kernel khoatrink/sbr-qwen4b-lora-trial`.
2. Khi `complete`: tải output (xem mục 6 nếu bị 429):
   ```bash
   python3 scripts/kaggle/kaggle_ctl.py output --kernel khoatrink/sbr-qwen4b-lora-trial --out /tmp/ftwork/res --pattern '^(train.*\.log|eval_.*\.json)$'
   ```
   Nếu `error`: đọc `train_stderr.log`, sửa `scripts/ft/train_qwen_lora.py`, chép sang thư mục kernel cùng
   `kernel-metadata.json` rồi đẩy lại (mục 5.4).
3. Chấm: chuẩn bị thư mục `FT_WORK` (mục 5.3) rồi `FT_WORK=/tmp/ftwork python3 scripts/ft/score.py`.
4. Soát mắt vài trang khác biệt (ảnh trang scan cạnh Markdown) và chấm Đúng/Nhỏ/Sai như `docs/VISUAL_CHECK.md`.
5. Báo người dùng bảng 3 bản (8B gốc / 4B gốc / 4B train) + kết luận: train có đáng không, có nên thay 8B
   bằng 4B (nhanh hơn ~40%) không. Ghi kết quả vào `docs/VISUAL_CHECK.md` hoặc `docs/AUTOTEST.md`.
6. Lưu ý: tập train **chỉ có trang chữ/bảng**, không có trang sơ đồ → nếu train có ích, bước sau là tạo đáp án
   cho trang sơ đồ (Qwen 8B chép bản PDF chữ, đã kiểm bằng lớp chữ) rồi train lại.

### Các câu hỏi còn chờ người dùng trả lời (đừng tự làm)
- Trang scan: ưu tiên bản Qwen đạt kiểm tra hơn SVG OpenCV? (gây Sai ở p188)
- Sơ đồ trang scan không thành SVG: (1) hiện ảnh gốc không gập dưới danh sách; (2) mở rộng OpenCV cho
  flowchart/timeline/vòng tròn số (p445, p545, p311, p327); (3) Qwen vẽ SVG (không khuyên). Đã đề xuất 1 rồi 2.
- Chạy cả sách bản scan (≈ 13 giờ GPU).

## 5. Cài đặt môi trường để kết nối Kaggle lại

### 5.1 Môi trường cloud (đã có sẵn, chỉ cần chọn đúng)
- Khi mở session Claude Code mới cho repo này, chọn môi trường **`pdf-2-md-khoatrink`** (không phải
  `Default`). Môi trường này đã có:
  - Mạng: `api.kaggle.com`, `www.kaggle.com`, `storage.googleapis.com`, `www.kaggleusercontent.com`
    (+ registry gói Python/npm).
  - Network secret **"Kaggle API token"** cho host `api.kaggle.com`, header `Authorization` (proxy tự gắn
    token, vì vậy lệnh dùng giá trị giả `KAGGLE_API_TOKEN=proxy-injected`).
- Nếu lỡ mở trên `Default`: Kaggle trả 401/403. Bảo Claude chuyển session sang môi trường
  `pdf-2-md-khoatrink` (Claude có công cụ chuyển; bạn chỉ cần bấm đồng ý), hoặc mở session mới chọn đúng
  môi trường từ menu môi trường ở thanh tiêu đề.

### 5.2 Nếu token hết hạn / bị thu hồi (Kaggle trả 401)
1. Trên kaggle.com: ảnh đại diện → **Settings** → mục **API** → **Create New Token** (tạo token mới).
2. Trong app Claude: menu môi trường cloud ở thanh tiêu đề session → môi trường `pdf-2-md-khoatrink` →
   **Edit** → **Network secrets** → sửa "Kaggle API token": host `api.kaggle.com`, header `Authorization`,
   giá trị `Bearer <token mới>`. **Tự nhập ở đó, không dán vào chat.**
3. Lưu xong ~1 phút là session dùng được; báo Claude thử lại.

### 5.3 Dữ liệu cục bộ để chấm (`FT_WORK`)
Thư mục tạm của session cũ sẽ mất. File dự phòng `ft_backup.zip` (đã gửi trong chat) chứa:
`final/_work/slides/*.json` (bản chép 8B của 30 trang), `cut/*.json` (map trang), `res/eval_base4b.json`,
`res/train.log`, `scores.json`. Không nằm trong repo vì có nội dung sách.
- Giải nén vào `/tmp/ftwork`, rồi thêm bản PDF chữ làm đáp án:
  ```bash
  mkdir -p /tmp/ftwork/ref && kaggle datasets download khoatrink/strategic-business-reporting-acca -p /tmp/ftwork/ref --unzip
  ```
  (chạy kèm `KAGGLE_API_TOKEN=proxy-injected KAGGLE_USERNAME=khoatrink`). `score.py` cần
  `/tmp/ftwork/ref/SAPP_ACCA_SBR_Slide_Present_2425ver3.pdf`.
- Nếu không có `ft_backup.zip`: map trang ở dataset `khoatrink/sbr-scan-cut`; bản chép 8B của lượt 30 trang
  đã bị lượt 5 trang (cùng kernel `khoatrink/pdf2md-scan-test`) ghi đè, nên phải chạy lại 30 trang
  (≈ 28 phút GPU) hoặc chỉ so 4B gốc với 4B train.

### 5.4 Đẩy lại kernel train (khi cần)
```bash
mkdir -p /tmp/ftk && cp scripts/ft/train_qwen_lora.py scripts/ft/kernel-metadata.json /tmp/ftk/ && cd /tmp/ftk && KAGGLE_API_TOKEN=proxy-injected KAGGLE_USERNAME=khoatrink kaggle kernels push -p .
```

## 6. Bẫy đã gặp (đọc trước khi chạy)

- **Kaggle 429 (Too Many Requests)** kéo dài nhiều giờ ngày 2026-12-26 ở các API liệt kê/tải
  (`ListKernelSessionOutput`, `ListDatasets`, `CreateDataset`, `ListKernels`, quota). `kernels status` và
  `kernels push` vẫn được. Có thể session soát lô SBR khác dùng chung tài khoản. Cách xử lý:
  - Đừng gọi lặp liên tục; mỗi lần thử cách nhau ≥ 30 phút.
  - Cách nhanh nhất: **người dùng tải trên web** — mở https://www.kaggle.com/code/khoatrink/sbr-qwen4b-lora-trial
    → tab **Output** → tải các file cần → gửi vào chat (lượt 1 đã làm vậy).
  - Tránh tạo dataset mới: để kernel tự tạo dữ liệu từ dataset có sẵn.
- **Xếp hàng GPU lâu**: lượt 1 `queued` ≈ 2,5 giờ. Quy trình xử lý kẹt: `docs/AUTOTEST.md` mục
  "Xử lý khi kernel kẹt". Đẩy lại khi đang `queued` sẽ tạo phiên thứ 2 (tối đa 2 phiên GPU).
- `kaggle_ctl.py output` treo lâu khi output có rất nhiều file: luôn dùng `--pattern`.
- Playwright: chỉ có bản Node (`NODE_PATH=$(npm root -g)`), không có Python Playwright.
- Git push: nếu push bị từ chối vì session khác push trước → `git fetch origin claude/zen-goodall-hcu18s && git merge --no-edit FETCH_HEAD` rồi push lại.

## 7. Tiêu thụ GPU tuần này (từ 2026-12-26)
- Lượt train 1: ≈ 17 phút (2× T4). Lượt 2: dự kiến ≈ 40 phút. Kiểm tra quota trên kaggle.com
  (Settings → Quotas) trước khi chạy thêm; nhớ quy tắc chừa ≥ 2 giờ, dừng nếu còn < 4 giờ.
