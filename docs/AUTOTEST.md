# Vòng lặp tự test trên Kaggle (agent)

Agent (session Claude Code trên cloud) tự chạy pipeline trên Kaggle, chấm kết quả, sửa code và chạy lại.
File này là "sổ tay" để agent nối tiếp công việc qua các lần thức dậy (scheduled task) hoặc khi máy cloud
được tạo lại. Cập nhật mục **Trạng thái** và **Nhật ký** sau mỗi lượt.

## Thiết lập

- Môi trường cloud `pdf-2-md-khoatrink`: mạng tới api.kaggle.com, www.kaggle.com, storage.googleapis.com;
  Kaggle API token lưu ở network secret (proxy tự gắn). Không có biến môi trường chứa token.
- Lệnh (từ thư mục repo):

  ```bash
  pip install -q kaggle==2.2.5
  export KAGGLE_API_TOKEN=proxy-injected KAGGLE_USERNAME=khoatrink
  python scripts/kaggle/kaggle_ctl.py push-code --dataset khoatrink/pdf2md-code
  python scripts/kaggle/kaggle_ctl.py run --kernel khoatrink/pdf2md-sbr-sample --title "pdf2md sbr sample" \
      --datasets khoatrink/pdf2md-code,khoatrink/sbr-samples --params <params.json>
  python scripts/kaggle/kaggle_ctl.py status --kernel khoatrink/pdf2md-sbr-sample
  python scripts/kaggle/kaggle_ctl.py output --kernel khoatrink/pdf2md-sbr-sample --out <thư mục>
  ```

- params lượt mẫu: `{"input_name": "sbr_sample.pdf", "map_name": "sample_map.json", "config": {"time_budget_hours": 3}}`

## Dữ liệu (đều RIÊNG TƯ trên Kaggle, không commit lên repo)

| Dataset | Nội dung |
|---|---|
| `khoatrink/strategic-business-reporting-acca` | `SAPP_ACCA_SBR_Slide_Present_2425ver3.pdf`, 1404 trang, PDF điện tử (có lớp chữ) |
| `khoatrink/sbr-samples` | `sbr_sample.pdf` (30 trang mẫu) + `sample_map.json` |
| `khoatrink/pdf2md-code` | mã nguồn (tar.gz của HEAD, có file VERSION) |

Trang mẫu (PDF gốc, từ 1): 1, 5, 6, 51, 59, 130, 210, 242, 276, 310, 311, 312, 340, 409, 469, 546, 701, 748,
799, 881, 921, 968, 1015, 1082, 1101, 1155, 1210, 1245, 1335, 1401 — bìa chương (ảnh nền), sơ đồ, bảng số,
bút toán, ví dụ/lời giải, câu hỏi có dòng chấm, 3 slide liên tiếp (310–312). Bố cục slide: nửa trái nội
dung, nửa phải khung "Your Notes" có dòng kẻ; mỗi trang có dòng "Your Notes<số trang>".

## Quy tắc

- Dataset/kernel luôn riêng tư. Code chỉ đẩy lên nhánh PR (`claude/zen-goodall-hcu18s`), không tự merge `main`.
- Quota GPU Kaggle: 30 giờ/tuần, làm mới 00:00 UTC thứ Bảy. Giữ lại ≥ 2 giờ cho người dùng.
  Hết quota thì chờ lần làm mới rồi chạy tiếp.
- Mục tiêu: 30 trang mẫu đạt chất lượng (chữ đủ, tiêu đề đúng cấp, bảng HTML đúng số, sơ đồ chuyển được,
  không xoá nhầm nội dung, ảnh chụp chỉ ở bìa chương) → chạy cả 1404 trang (nhiều phiên nếu cần) →
  báo người dùng bản tóm tắt.
- Người dùng bận học SBR: chỉ báo khi có kết quả đáng kể hoặc cần quyết định; tóm tắt ngắn, tiếng Việt.

## Xử lý khi kernel kẹt (queued/running quá lâu)

Ghi giờ đẩy kernel vào mục Trạng thái. Nếu kernel `queued` ≥ 3 giờ, hoặc `running` lâu hơn
`time_budget_hours` + 1 giờ, thì tìm nguyên nhân ngay, không chờ thêm:

1. `kaggle_ctl.py status` + `KaggleApi.kernels_status` (xem `failureMessage`), `quota_view` (còn quota?
   `timeReserved`?), `kernels_list(mine=True)` + status từng kernel (kernel khác đang chiếm GPU?).
2. Thử đẩy một kernel CPU nhỏ (riêng tư, `enable_gpu: false`): chạy ngay → tài khoản bình thường, kẹt ở GPU.
3. Thử đẩy một kernel GPU nhỏ: lỗi `Maximum batch GPU session count of 2 reached` → đang có 2 phiên GPU
   (vd lượt cũ + lượt đẩy lại). API **không huỷ được** phiên; chỉ người dùng huỷ trên web.
4. Xử lý: tự làm được thì làm (đẩy lại 1 lần, đổi máy GPU, giảm việc). Cần người dùng (huỷ phiên, xác minh
   tài khoản, cấp quyền) thì nhắn ngay bằng tiếng Việt: nguyên nhân, đúng thao tác cần làm (link kernel,
   bản nào cần huỷ). Đẩy lại kernel đang queued sẽ tạo phiên thứ hai — chỉ làm khi chắc còn chỗ, nếu không
   bảo người dùng huỷ bản cũ trước.
5. Ghi nguyên nhân và cách xử lý vào Nhật ký.

## Trạng thái

- **Tách CPU/GPU (2026-12-20)**: phần chữ (MinerU, `figures.enabled: false`) chạy kernel batch **CPU**
  (`kaggle_ctl.py run --cpu`, không xếp hàng, không trừ quota GPU): 30 trang mẫu 326 s (10,9 s/trang),
  độ phủ 97,3% / 2 số lạ (trang thấp là sơ đồ có chữ trong hình — chờ bước hình). **Cả sách phần chữ
  XONG** (kernel `khoatrink/pdf2md-sbr-cpu-full`, 88fc251): 29/29 batch, 3,4 giờ, độ phủ 96,8% / 1404 trang,
  830 hình chờ xử lý. Đã đưa lên dataset riêng tư `khoatrink/pdf2md-out-sbr` (10:15 UTC) → bước tiếp theo:
  người dùng chạy phiên GPU `RUN = "full"` (resume bỏ qua OCR, chỉ làm hình + dựng lại sách).
- **ĐẠT MỤC TIÊU (2026-12-20 14:35 UTC)**: cả 1404 trang, có bước hình. Chuỗi kernel: `pdf2md-sbr-cpu-full`
  (chữ, CPU) → `pdf2md-sbr-gpu-figures` (830 hình) → `figures3` (làm lại hình bịa số) → `figures4` (898d6d3,
  làm lại sơ đồ failed). Kết quả cuối: output kernel `khoatrink/pdf2md-sbr-gpu-figures4` (md + report; assets
  lấy từ `pdf2md-sbr-gpu-figures`). Độ phủ 99,2%, 138 số lạ / 88 trang cần soát (phần lớn số trong bảng/ảnh raster
  không có ở lớp chữ PDF; lỗi thật còn biết: bảng OCR của MinerU p752 dồn phân số). Hình: 154 sơ đồ + 9 biểu đồ +
  5 callout + 4 bảng chuyển, 9 ảnh mô tả, 589 trang trí bỏ, 2 failed (p1072, p1352) giữ ảnh. Scheduled task đã tắt.
  Kernel batch qua API dùng tốt (hàng đợi lúc này < 1 giờ); GPU đã dùng tuần này ≈ 2,8 + ~2 giờ.
- (Cách cũ, tạm không dùng) **Phiên tương tác** (hàng đợi GPU của kernel batch qua API kẹt > 9 giờ).
  Người dùng bấm chạy notebook theo `docs/KAGGLE_INTERACTIVE.md` (`RUN = "sample"` / `"full"`); kết quả tự lưu
  lên dataset riêng tư `khoatrink/pdf2md-out-sample` / `khoatrink/pdf2md-out-sbr`. Mỗi lần thức dậy: xem
  dataset có phiên bản mới chưa chấm (`kaggle_ctl.py fetch ...`, so `run_info.json`/thời gian với lần chấm
  trước ghi ở Nhật ký) → chấm, sửa, `push-code`; cần chạy lượt mới thì nhắn người dùng ngắn gọn: chạy
  notebook với RUN = gì. Không đẩy kernel batch trừ khi người dùng bảo quay lại cách cũ.

- Scheduled task `trig_01K8DX8YFZBY1bEL7EPbSunK` thức dậy mỗi 3 giờ (phút 52) để nối tiếp; tắt khi đạt mục tiêu.

- Hướng hiện tại: dùng MinerU cho slide SBR (cấu trúc tốt hơn); Marker chỉ chạy lại nếu MinerU không đạt.
- So sánh engine (MinerU 1, tắt bước hình, 147 s/30 trang): cấu trúc tốt hơn Marker (không dồn trang, bảng
  sạch, đúng thứ tự đọc). Lý do bỏ Marker cho slide: dồn cả trang thành 1 đoạn, bảng tách từng chữ bằng
  <br/>, trộn bảng với chữ bên cạnh.
- Chấm điểm: `python -m pdf2md.tools.fidelity --pdf <mẫu.pdf> --md <output.md> --map <sample_map.json>`
  (độ phủ chữ so với lớp chữ PDF, bỏ qua tên chương ở góc trang; số có trong Markdown mà PDF không có).
  Chấm lại theo thước đo hiện tại: Marker lượt 1 96,7% / 41 số lạ; MinerU 1 94,6% / 2; MinerU 2 98,5% / 3.
- Params MinerU: `{"input_name": "sbr_sample.pdf", "map_name": "sample_map.json", "pip": ["mineru[core]>=2.6,<3"],
  "config": {"engine": "mineru", "engine_options": {"formula": false}, "time_budget_hours": 3}}`.
- Còn lại cần xem: tốc độ VLM (Qwen3-VL-8B chia 2×T4 rất chậm; nếu vẫn chậm thử 4B mỗi GPU một bản),
  số OCR sai trong một số bảng của MinerU (p748 "1.0× Year"), phân số trong dòng chữ bị dồn ("787,800 900,000").

## Nhật ký

| Lượt | Ngày | Code | Kết quả | Việc đã sửa |
|---|---|---|---|---|
| 1 | 2026-12-19 | 2683f83 | 58 phút (Marker 110 s; 41 hình × ~80 s). 3/30 trang bị Marker nhận cả slide thành 1 hình (mất chữ); 30/41 hình là logo/biểu tượng nhỏ, VLM bịa nội dung từ văn bản xung quanh; mmdc không mở được Chrome nên 13 sơ đồ bị loại oan; 2 hình hết bộ nhớ GPU; tiêu đề "## 130 Your Notes" không bị lọc | → lượt 2 |
| 2 | 2026-12-19 | db46d89 (NHẦM: bản cũ) | 58 phút; kernel gắn bản code cũ vì chạy trước khi Kaggle xử lý xong phiên bản mới → như lượt 1, riêng mmdc đã chạy (14 sơ đồ chuyển được). Đã sửa kaggle_ctl: chờ phiên bản mới + kernel tự dừng nếu sai VERSION | Bỏ hình nhỏ (logo, biểu tượng: cạnh < 160 px hoặc < 20 000 px²); trang bị nhận cả thành hình → VLM chép lại trang có đối chiếu lớp chữ PDF (đủ ≥85% chữ, không có số lạ), không đạt thì dùng nguyên lớp chữ; chặn câu trả lời dài cho hình không có chữ; mmdc lỗi môi trường → kiểm tra cơ bản + cài thư viện Chrome; thu nhỏ ảnh theo max_pixels; lọc tiêu đề bắt đầu bằng số trang |
| MinerU 2 | 2026-12-19 | ca0c2a0 | 46 phút (MinerU 109 s; 17 hình, ~350 s mỗi hình cần VLM). Độ phủ 98,5%, 3 số lạ. Hình: 10 logo bỏ đúng; 4 "hình" là dòng kẻ/dòng chấm để viết và cả khung "Your Notes" → VLM sinh hàng nghìn thẻ <div> rỗng (nguyên nhân chậm); ảnh bìa thành phố bị coi là sơ đồ → "Not a diagram"; sơ đồ không chữ p312 thử 2 lần rồi giữ ảnh. Chữ: ô bảng dính liền ("fullfair", "S'sshares"), "&#x27;" thành số "27"; tiêu đề chỉ có số ("5.3") tách khỏi phần chữ | Bỏ vùng dòng kẻ trống (xám, ≤8 màu, ≥93% nét là đường ngang, ≤2 chữ) và dải mỏng (< 40 px) không gọi VLM; ảnh chụp "rõ ràng" (ít vùng phẳng) được nới ngưỡng màu/đường thẳng; hình không có chữ nào → giữ ảnh, không gọi VLM; giới hạn token theo số chữ trong hình (384 + 24/chữ); câu trả lời "Not a diagram"/rỗng → lỗi; tách chữ dính liền bằng lớp chữ PDF; làm sạch HTML bảng MinerU; gộp tiêu đề chỉ có số với dòng sau; ghi thời gian từng hình |
| MinerU 3 | 2026-12-19→20 | c15b135 | Kẹt `queued` > 9 giờ. Nguyên nhân: lượt gốc (19:21 UTC) và lượt đẩy lại (01:00 UTC) đều chờ GPU, đủ 2 phiên GPU tối đa; API không huỷ được. Người dùng đã huỷ Version 4 trên web (03:5x UTC); bản 5 vẫn chờ | Thêm mục "Xử lý khi kernel kẹt" (≥ 3 giờ → tìm nguyên nhân, báo người dùng nếu cần) |
| CPU 1 | 2026-12-20 | 20b6c45 | Mẫu, chỉ phần chữ, máy CPU: 476 s (cài 135 s, MinerU 326 s). Độ phủ 97,3%, 2 số lạ (p748 "1.0", p311 "37" như trước); p5 46% vì chữ nằm trong sơ đồ (bước hình tắt) | Thêm `run --cpu`; chạy cả sách phần chữ trên CPU |
| CPU cả sách | 2026-12-20 | 88fc251 | 1404 trang, 29/29 batch, 12 138 s (MinerU ~8,6 s/trang). Độ phủ 96,8%, 115 số lạ / 173 trang cần soát; trang thấp nhất (p380 0%, p1343 8%…) là sơ đồ/hình có chữ (bước hình tắt); p850 "số lạ" là số trong bảng mà lớp chữ PDF không có (OCR đọc đúng) | Đưa output lên `khoatrink/pdf2md-out-sbr`; chờ phiên GPU chạy bước hình |
| GPU hình cả sách | 2026-12-20 | 88fc251 | 63 phút, 830 hình: 589 trang trí giữ ảnh, 163 chuyển (144 sơ đồ, 10 biểu đồ, 5 callout, 4 bảng), 9 ảnh mô tả, 69 giữ ảnh/lỗi. Độ phủ 96,8% → 99,0%. Lỗi: p1028, p1072 VLM chép mẫu 'One-sentence summary' + bảng số bịa (hình quạt 01/02/03); 'số lạ' của fidelity phần lớn là mã màu Mermaid (#333, #00796b) | Kiểm tra số theo OCR hình + lớp chữ trang, kiểm tra lại kết quả đã lưu, bỏ mẫu trong prompt chart, fidelity bỏ style; `output` chịu 429 |
| GPU figures3/4 | 2026-12-20 | b145a82, 898d6d3 | figures3: p1028, p1072 làm lại → giữ ảnh (6 phút). figures4: 13 hình failed làm lại → 11 chuyển được (p802 11% → đủ chữ), độ phủ 99,2% (16,5 phút) | Sửa " lồng trong nhãn Mermaid; sơ đồ hỏng → chép chữ thành callout; `figures.retry_failed` |
