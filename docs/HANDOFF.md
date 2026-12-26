# Bàn giao phiên làm việc: pdf2md

Cập nhật: 2026-12-26 (UTC). Commit mới nhất trên nhánh: `b42683a` (2026-12-21 12:07 UTC).

File này dành cho người (hoặc phiên Claude) tiếp quản dự án. Đọc hết mục 1–3 là đủ để bắt đầu; các mục sau là tra cứu.

---

## 1. Tóm tắt 30 giây

- **Dự án:** công cụ chuyển sách/tài liệu ACCA (PDF điện tử, PDF scan, Office) sang **một file Markdown cho Obsidian**, chạy miễn phí trên Kaggle (2× T4) bằng model mở.
- **Đã chạy thật trên sách SBR 1404 trang** (slide ACCA Strategic Business Reporting, PDF điện tử): ra được cả sách, độ phủ chữ 99,2% so với lớp chữ PDF.
- **Đã soát bằng mắt 140 trang** (10% sách): ở 112 trang của đợt 3–10, có **63 Đúng, 38 Lỗi nhỏ, 11 Sai** (5 đã sửa, 6 còn mở).
- **Đã thử PDF dạng ảnh** (bản scan sạch do người dùng tạo, 30 trang): sau khi sửa, **17 Đúng, 11 Nhỏ, 2 Sai**.
- **Engine chính hiện dùng: MinerU** (Marker bị loại cho slide). VLM: **Qwen3-VL-8B**.
- **PR chưa merge:** [trinhten1309-cyber/pdf-2-md-khoatrink#1](https://github.com/trinhten1309-cyber/pdf-2-md-khoatrink/pull/1), không xung đột, chưa có review.
- **Không có tác vụ nào đang chạy:** mọi scheduled task của pdf2md đã tắt, không có kernel Kaggle nào đang chạy theo ghi chép.

## 2. Trạng thái repo

| Mục | Giá trị |
|---|---|
| Repo | `trinhten1309-cyber/pdf-2-md-khoatrink` (riêng tư) |
| Nhánh làm việc | `claude/zen-goodall-hcu18s` (95 commit hơn `main`) |
| `main` | chỉ có commit khởi tạo `7ea4ec7` |
| PR | [#1](https://github.com/trinhten1309-cyber/pdf-2-md-khoatrink/pull/1): mở, mergeable, 0 bình luận |
| Quy tắc | Chỉ đẩy code lên nhánh PR. **Không tự merge `main`**: người dùng tự quyết |

### Sức khoẻ code (kiểm tra ngày 2026-12-26)

| Kiểm tra | Kết quả |
|---|---|
| `pytest` (có cài `pymupdf`) | **136 đạt** |
| `pytest` (không có `pymupdf`) | 120 đạt, 3 bỏ qua, **1 lỗi**: `tests/test_fractions.py::test_formula_fraction_with_an_exponent_is_rebuilt` import thẳng `pymupdf`, thiếu `pytest.importorskip` |
| `ruff check --select E,F,W,B` | 17 cảnh báo nhỏ, chủ yếu ở `pdf2md/figures/layout.py` (tên biến `l`, biến không dùng), `pdf2md/merge.py` (import giữa file), `tests/test_layout.py` (import thừa). Không cái nào là lỗi chạy |

Cài để chạy test đầy đủ:

```bash
pip install -e ".[dev,signals,layout]"
```

## 3. Việc nên làm tiếp (theo thứ tự)

1. **Người dùng quyết định về PR #1**: merge vào `main` hay chưa. Sau khi merge, 3 notebook trong `notebooks/` (đang clone nhánh `main`) mới lấy được code mới. Đường chạy chính hiện tại không phụ thuộc vào việc này: `scripts/kaggle/remote_run.py` lấy code từ dataset `khoatrink/pdf2md-code`.
2. **Dọn nhỏ trước khi merge** (khoảng 15 phút):
   - Thêm `pytest.importorskip("pymupdf")` vào test phân số nói ở mục 2.
   - Sửa 17 cảnh báo ruff.
   - `config.yaml` vẫn ghi `engine: marker` và `input_pdf` trỏ tới sách Kiểm toán, trong khi hướng đã chốt là MinerU (cấu hình MinerU hiện chỉ nằm trong `scripts/kaggle/presets.json`). Nên đổi mặc định sang `engine: mineru`, `engine_options: {formula: false}`.
3. **Sửa 6 lỗi "Sai" còn mở** trên sách SBR (mục 8.1), chạy lại riêng các trang đó trên CPU/GPU, soát lại bằng mắt.
4. **Chạy cả sách lại bằng code mới nhất** (bản đang có trên Kaggle là bản v6, chưa gồm các sửa của đợt 3–10 và đường PDF ảnh). **Phải hỏi người dùng trước**, vì tốn quota GPU.
5. **Đường PDF ảnh, cả sách:** ước tính khoảng 13 giờ GPU cho 1404 trang (Qwen chép lại ~93% trang ảnh × ~35 giây), nên cần ít nhất 2 phiên Kaggle. Chỉ làm khi người dùng có sách scan thật cần chuyển.
6. (Kế hoạch gốc, chưa làm) Chạy trên sách **Auditing and Assurance 17th** (924 trang, bản scan) mà `docs/PLAN.md` lấy làm ví dụ.

---

## 4. Lịch sử ngắn

| Ngày | Việc |
|---|---|
| 2026-11-30 | Phiên đầu: viết toàn bộ pipeline bước 0–5 theo `docs/PLAN.md`, công cụ Giai đoạn 0–2, notebook, 49 test. Mở PR #1 |
| 2026-12-19 | Sửa 6 lỗi từ rà soát PR. Thêm `scripts/kaggle/kaggle_ctl.py` (đẩy code/dữ liệu, chạy kernel, lấy kết quả). Chạy thử 30 trang mẫu SBR: Marker rồi MinerU, **chọn MinerU** |
| 2026-12-20 | Phần chữ cả sách trên kernel CPU (3,4 giờ, độ phủ 96,8%). Bước hình trên GPU (830 hình). Làm lại hình lỗi → **đạt mục tiêu: 1404 trang, độ phủ 99,2%**. Thêm bước chép lại cả slide (3f), clone bố cục SVG từ lớp vector (3f-a). Soát trực quan đợt 1–2 |
| 2026-12-20→21 | Đường PDF ảnh: định tuyến từng trang, làm sạch ảnh, vá dòng OCR, SVG bằng OpenCV, dựng bảng không khung, kiểm số với OCR phụ. Thử trên bản scan giả lập rồi bản scan thật |
| 2026-12-21 | Soát trực quan đợt 3–10, sửa lỗi lặp lại (phân số, bảng mất nhãn hàng, đoạn lặp cạnh SVG…). Tắt mọi scheduled task |

Chi tiết từng lượt chạy: `docs/AUTOTEST.md` (mục Nhật ký). Chi tiết từng trang đã soát: `docs/VISUAL_CHECK.md`.

## 5. Kiến trúc hiện tại

```
PDF / Office
  │
  ├─ 0. router.py ─ xét TỪNG trang: có lớp chữ → đường thường; chỉ có ảnh → đường OCR
  │                 (file lẫn: mỗi loại trang một batch). Office → office.py (Pandoc/MarkItDown)
  ├─ 0b. scanprep.py ─ trang ảnh: render 300 dpi, xoay thẳng, khử nhiễu, tăng tương phản → _work/scan_clean.pdf
  ├─ 1. batching.py ─ chia batch, .partial + DONE, chạy tiếp, 2 GPU, time_budget_hours
  ├─ 2. engines/ ─ MinerU (chính) | Marker | PaddleOCR-VL → batch.md + images/ + blocks.json
  │       └─ ocrfill.py ─ trang ảnh: OCR lại bằng RapidOCR (CPU), chèn dòng MinerU bỏ sót, tô ==…== chỗ kém tin cậy
  ├─ 4. merge.collect + pages.py + textfix.py + fractions.py
  │       ─ gộp batch, số trang in, bỏ header/footer và "Your Notes", tách chữ dính, dựng lại phân số
  ├─ 3. figures/
  │       ├─ classify/signals ─ 4 lớp tín hiệu; bỏ logo/biểu tượng nhỏ (DECOR); hình phủ cả trang → PAGE
  │       ├─ convert ─ Qwen3-VL chuyển hình (Mermaid/HTML/LaTeX/callout), chặn số và chữ bịa bằng OCR + lớp chữ PDF
  │       ├─ layout.py (3f-a) ─ clone sơ đồ/bảng từ lớp vector PDF thành SVG/HTML, không dùng VLM
  │       ├─ cvclone.py ─ trang ảnh: vẽ lại sơ đồ thành SVG bằng OpenCV, chữ lấy từ OCR
  │       └─ slides.py (3f) ─ Qwen chép lại CẢ slide có sơ đồ/bảng; phải giữ ≥80% chữ, không bịa số
  └─ 5. merge.render + report.py ─ <sách>.md, assets/, report.html; zip
```

Thứ tự ưu tiên khi một trang có nhiều cách hiển thị (đã chốt ở bản v3): **SVG clone trước** cho trang sơ đồ; bảng HTML chỉ khi trang chỉ có bảng; bản Qwen chép lại khi không clone được; không qua kiểm tra thì giữ chữ engine + ảnh gốc.

## 6. Bản đồ mã nguồn

| File | Vai trò |
|---|---|
| `pdf2md/__main__.py` | CLI: `run`, `ocr`, `collect`, `figures`, `render`, `route`, `zip`, `samples` |
| `pdf2md/pipeline.py` | Ghép các bước, đọc thời hạn, chạy tiếp |
| `pdf2md/config.py` | Giá trị mặc định của mọi tuỳ chọn (đầy đủ hơn `config.yaml`) |
| `pdf2md/router.py` | Phân loại từng trang (pypdfium2) |
| `pdf2md/scanprep.py` | Làm sạch ảnh trang trước OCR |
| `pdf2md/batching.py` | Chia batch, chạy song song, bỏ qua batch đã xong hoặc batch chạy thử chồng trang |
| `pdf2md/engines/mineru.py` | Adapter MinerU 2.x (`mineru[core]>=2.6,<3`); dựng Markdown từ `content_list.json`, tô dòng điểm thấp |
| `pdf2md/engines/marker.py`, `paddle.py` | Adapter Marker 1.10.2 (đã chạy thật), PaddleOCR-VL (**chưa chạy thật**) |
| `pdf2md/ocrfill.py` | Vá dòng OCR bị sót trên trang ảnh |
| `pdf2md/pages.py` | Số trang in, header/footer, tiêu đề lặp, cấp tiêu đề theo cách đánh số |
| `pdf2md/textfix.py` | Tách chữ dính liền bằng từ vựng của sách |
| `pdf2md/fractions.py` | Dựng lại phân số xếp chồng bị dàn phẳng |
| `pdf2md/merge.py` | Gộp batch (`collect`) và dựng file cuối (`render`) |
| `pdf2md/figures/*` | Xem mục 5. Prompt ở `pdf2md/figures/prompts/*.md` |
| `pdf2md/report.py` | `report.html` |
| `pdf2md/tools/fidelity.py` | **Thước đo chính**: độ phủ chữ so với lớp chữ PDF + đếm "số lạ" |
| `pdf2md/tools/compare.py`, `eval_figures.py`, `samples.py` | Công cụ Giai đoạn 0–2 |
| `scripts/kaggle/kaggle_ctl.py` | Điều khiển Kaggle qua API: `push-code`, `push-files`, `run [--cpu]`, `status`, `wait`, `output`, `fetch` |
| `scripts/kaggle/remote_run.py` | Script chạy trong kernel/notebook Kaggle: cài đặt, chạy pipeline, lưu kết quả định kỳ lên dataset, báo Telegram |
| `scripts/kaggle/presets.json` | Hai chế độ `sample` (30 trang) và `full` (cả sách, tự chạy tiếp) |
| `scripts/telegram_notify.py` | Báo Telegram từ notebook (xem `docs/TELEGRAM.md`) |
| `tests/` | 136 test, chạy trên CPU (engine giả, VLM giả) |

## 7. Hạ tầng Kaggle

Tài khoản Kaggle: `khoatrink`. **Mọi dataset và kernel đều riêng tư. Không commit nội dung PDF sách lên repo.**

| Dataset | Nội dung |
|---|---|
| `khoatrink/strategic-business-reporting-acca` | Sách SBR gốc, 1404 trang, PDF điện tử |
| `khoatrink/sbr-samples` | 30 trang mẫu (`sbr_sample.pdf`) + `sample_map.json` |
| `khoatrink/sbr-scan`, `khoatrink/sbr-scan-cut` | Bản in ảnh của SBR do người dùng tạo (cả sách / 30 trang) |
| `khoatrink/pdf2md-code` | Mã nguồn (tar.gz của HEAD, có file VERSION) |
| `khoatrink/pdf2md-out-sbr`, `khoatrink/pdf2md-out-sample` | Kết quả lưu từ phiên chạy |

Kết quả cả sách SBR tốt nhất đang có: output kernel `khoatrink/pdf2md-sbr-gpu-figures4` (md + report), assets lấy từ `khoatrink/pdf2md-sbr-gpu-figures`. Bản soát trực quan đợt 3–10 dùng bản v6 dựng lại cục bộ, không có trên Kaggle.

### Lệnh thường dùng (từ thư mục repo, trên môi trường cloud có quyền mạng tới Kaggle)

```bash
pip install -q kaggle==2.2.5
```

```bash
export KAGGLE_API_TOKEN=proxy-injected KAGGLE_USERNAME=khoatrink
```

```bash
python scripts/kaggle/kaggle_ctl.py push-code --dataset khoatrink/pdf2md-code
```

```bash
python scripts/kaggle/kaggle_ctl.py run --kernel khoatrink/pdf2md-sbr-sample --title "pdf2md sbr sample" --datasets khoatrink/pdf2md-code,khoatrink/sbr-samples --params params.json
```

```bash
python scripts/kaggle/kaggle_ctl.py status --kernel khoatrink/pdf2md-sbr-sample
```

```bash
python scripts/kaggle/kaggle_ctl.py output --kernel khoatrink/pdf2md-sbr-sample --out runs/sample
```

Chấm kết quả:

```bash
python -m pdf2md.tools.fidelity --pdf sample.pdf --md output/book.md --map sample_map.json
```

Token Kaggle được proxy tự gắn trên môi trường cloud `pdf-2-md-khoatrink` (không có trong biến môi trường). Phiên cloud khác môi trường sẽ không gọi được Kaggle.

### Quy tắc dùng Kaggle

- Quota GPU 30 giờ/tuần, làm mới 00:00 UTC thứ Bảy. **Luôn chừa ≥2 giờ** cho người dùng.
- Phần chữ chạy trên **kernel CPU** (`run --cpu`): không xếp hàng, không trừ quota GPU. Chỉ bước hình và bước chép slide cần GPU.
- Tối đa 2 phiên GPU cùng lúc. API **không huỷ được** phiên; kernel kẹt thì làm theo mục "Xử lý khi kernel kẹt" trong `docs/AUTOTEST.md`.
- Kernel phải gắn đúng phiên bản code mới: `kaggle_ctl` chờ Kaggle xử lý xong dataset code, và kernel tự dừng nếu VERSION không khớp (lỗi từng gặp ở lượt 2).
- Cách dự phòng khi hàng đợi GPU qua API kẹt lâu: người dùng tự bấm chạy notebook theo `docs/KAGGLE_INTERACTIVE.md`.

## 8. Vấn đề còn mở

### 8.1. Sách SBR (PDF điện tử), từ `docs/VISUAL_CHECK.md`

| Trang | Lỗi |
|---|---|
| p1044, p598 | Bảng mất số hoặc nhãn (p598: bảng hưu trí) |
| p1146 | Nhãn bảng dính vào một ô |
| p1049 | Bảng tổng quan: engine đã có `<table` nên bước clone sơ đồ vector bỏ qua |
| p1191 | Tài khoản chữ T bị rối |
| p1230 | MinerU bỏ sót dòng trên trang có lớp chữ |
| p1306 | Bước clone bố cục thay mất một hình đã chuyển tốt |

Lỗi nhỏ hay gặp: số thứ tự trên hình rơi lẻ hoặc mất, bảng trải phẳng thành dòng, tiêu đề lặp hoặc sai chỗ, chữ dính khi PDF thiếu dấu cách ("thefinancial", p226). Hai hình bước hình không chuyển được (p1072, p1352) đang giữ ảnh.

### 8.2. PDF ảnh (scan)

- p188: SVG OpenCV được ưu tiên hơn bản Qwen đã đạt; chữ ngoài SVG là chữ MinerU (có rác).
- p402: phân số xếp chồng trong ô bảng ảnh ("[320 + (48 x 9/12)]") bị mất.
- Dòng rác `==…==` còn lặp ở vài trang (p160, p178); dấu "=" thành "-" trong SVG p178.

### 8.3. Chưa kiểm chứng

- Adapter **PaddleOCR-VL** chưa chạy thật lần nào.
- Thước đo độ phủ dựa trên lớp chữ PDF nên **không đo được** trang ảnh/scan; ở đó chỉ có soát bằng mắt.
- Ngưỡng 4 lớp tín hiệu phân loại ảnh chụp chưa được dò bằng `eval_figures --tune` (chưa có file nhãn `samples/figure_labels.yaml`). Trên SBR, ảnh chụp chỉ có ở bìa chương nên chưa thành vấn đề.
- Tốc độ: Qwen3-VL-8B chia trên 2× T4 chậm (~33–35 giây mỗi hình/trang). Chưa thử phương án 4B, mỗi GPU một bản.

## 9. Quyết định đã chốt (đừng làm lại)

| Quyết định | Lý do / nguồn |
|---|---|
| **MinerU** thay Marker cho slide | Marker dồn cả trang thành 1 đoạn, tách bảng từng chữ bằng `<br/>`, trộn bảng với chữ bên cạnh (`docs/AUTOTEST.md`) |
| MinerU giới hạn `>=2.6,<3` | Bản 3.x/4.x đổi CLI, không khớp adapter |
| `transformers>=4.57,<5` | Qwen3-VL cần ≥4.57; bản 5 chưa kiểm |
| `engine_options.formula: false` với SBR | Slide hầu như không có công thức thật; bật thì MinerU sinh công thức rác |
| **Clone SVG từ lớp vector** cho sơ đồ, không để VLM viết Mermaid | Người dùng chọn sau lượt góp ý v3; Mermaid bịa/rối. SVG inline hiển thị tốt trong Obsidian |
| Ảnh gốc đối chiếu đặt trong **callout gập `> [!quote]-`** thay cho `<details><img>` | Obsidian không hiện ảnh đường dẫn tương đối trong thẻ HTML |
| Chép lại cả slide (3f) thay vì chuyển từng mảnh hình | MinerU cắt slide thành mảnh, VLM nhìn mảnh rời nên vẽ sơ đồ vô nghĩa |
| Mọi bản VLM phải qua kiểm tra: giữ ≥80% chữ, không số/chữ bịa | Tài liệu ôn thi: thà giữ ảnh còn hơn sai số |
| Không chạy lại cả sách trên GPU khi chưa hỏi người dùng | Quy tắc người dùng đặt |

## 10. Người dùng và cách làm việc

- Người dùng đang bận học SBR. Chỉ báo khi có kết quả đáng kể hoặc cần quyết định. Viết **tiếng Việt, ngắn, dễ đọc trên điện thoại**.
- Không chi tiền Claude API. Dataset/kernel luôn riêng tư. Không merge `main`.
- Các scheduled task cũ (đều **đã tắt**): "tiếp tục vòng lặp test Kaggle", "tự soát xuyên đêm (PDF ảnh)", "soát trực quan SBR các lô 3–10". Muốn chạy lại vòng tự động thì tạo task mới; đừng bật lại task cũ, vì prompt của chúng gắn với mốc thời gian đã qua.
- Báo Telegram: `remote_run.py` tự báo khi xong hoặc lỗi nếu notebook Kaggle có secret `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (xem `docs/TELEGRAM.md`).

## 11. Bắt đầu phiên mới

```bash
cd /home/user/pdf-2-md-khoatrink
```

```bash
git fetch origin claude/zen-goodall-hcu18s && git checkout claude/zen-goodall-hcu18s && git merge --ff-only FETCH_HEAD
```

```bash
pip install -e ".[dev,signals,layout]"
```

```bash
pytest -q
```

Sau đó đọc theo thứ tự: file này → `docs/AUTOTEST.md` (Trạng thái) → `docs/VISUAL_CHECK.md` (Tổng kết đợt 3–10, Thử PDF ảnh thật) → `README.md` (đường PDF ảnh) → `docs/PLAN.md` (kế hoạch gốc).

## 12. Tài liệu liên quan

| File | Nội dung |
|---|---|
| `docs/PLAN.md` | Kế hoạch gốc: mục tiêu, kiến trúc, lộ trình 6 giai đoạn, rủi ro; mục 9 là tiến độ của phiên đầu |
| `docs/AUTOTEST.md` | Sổ tay vòng lặp tự test trên Kaggle: thiết lập, dữ liệu, quy tắc, xử lý kernel kẹt, nhật ký từng lượt |
| `docs/VISUAL_CHECK.md` | Kết quả soát trực quan 140 trang SBR và hai lần thử PDF ảnh |
| `docs/KAGGLE_INTERACTIVE.md` | Chạy bằng phiên notebook tương tác khi hàng đợi API kẹt |
| `docs/TELEGRAM.md` | Tạo bot Telegram để nhận báo |
| `README.md` | Cách dùng, bảng các bước của đường PDF ảnh |
| `samples/README.md`, `samples/checklist.yaml` | Bộ trang mẫu, chưa điền cho SBR (danh sách 30 trang mẫu SBR nằm trong `docs/AUTOTEST.md`) |
