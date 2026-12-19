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

## Trạng thái

- Scheduled task `trig_01K8DX8YFZBY1bEL7EPbSunK` thức dậy mỗi 3 giờ (phút 52) để nối tiếp; tắt khi đạt mục tiêu.

- Hướng hiện tại: dùng MinerU cho slide SBR (cấu trúc tốt hơn); Marker chỉ chạy lại nếu MinerU không đạt.
- So sánh engine (MinerU 1, tắt bước hình, 147 s/30 trang): cấu trúc tốt hơn Marker (không dồn trang, bảng
  sạch, đúng thứ tự đọc); độ phủ chữ so với lớp chữ PDF: Marker 94,6%, MinerU 92,2%. Lỗi riêng của MinerU:
  khung "Your Notes" thành bảng rỗng, dòng chấm thành công thức rác, số trong công thức/bảng OCR sai,
  mọi tiêu đề cùng cấp "#". Đã sửa (ca0c2a0): bỏ lưới rỗng, `engine_options: {formula: false}`,
  xếp cấp tiêu đề theo số. MinerU 2 (có bước hình) đang chạy ở kernel `khoatrink/pdf2md-sbr-mineru`.
- Cách chấm nhanh: so từng trang với lớp chữ PDF mẫu (độ phủ chữ, số không có trong PDF) — xem đoạn
  script trong lịch sử; nên đưa thành công cụ `pdf2md/tools/fidelity.py`.
  Lý do: Marker trên slide dồn cả trang thành 1 đoạn (mẫu p7, p12, một phần p16, p20), bảng tách từng chữ
  bằng <br/> (p18, p22), trộn bảng với chữ bên cạnh (p18). Params: `{"pip": ["mineru[core]>=2.6,<3"],
  "config": {"engine": "mineru", "figures": {"enabled": false}}}`.

## Nhật ký

| Lượt | Ngày | Code | Kết quả | Việc đã sửa |
|---|---|---|---|---|
| 1 | 2026-12-19 | 2683f83 | 58 phút (Marker 110 s; 41 hình × ~80 s). 3/30 trang bị Marker nhận cả slide thành 1 hình (mất chữ); 30/41 hình là logo/biểu tượng nhỏ, VLM bịa nội dung từ văn bản xung quanh; mmdc không mở được Chrome nên 13 sơ đồ bị loại oan; 2 hình hết bộ nhớ GPU; tiêu đề "## 130 Your Notes" không bị lọc | → lượt 2 |
| 2 | 2026-12-19 | db46d89 (NHẦM: bản cũ) | 58 phút; kernel gắn bản code cũ vì chạy trước khi Kaggle xử lý xong phiên bản mới → như lượt 1, riêng mmdc đã chạy (14 sơ đồ chuyển được). Đã sửa kaggle_ctl: chờ phiên bản mới + kernel tự dừng nếu sai VERSION | Bỏ hình nhỏ (logo, biểu tượng: cạnh < 160 px hoặc < 20 000 px²); trang bị nhận cả thành hình → VLM chép lại trang có đối chiếu lớp chữ PDF (đủ ≥85% chữ, không có số lạ), không đạt thì dùng nguyên lớp chữ; chặn câu trả lời dài cho hình không có chữ; mmdc lỗi môi trường → kiểm tra cơ bản + cài thư viện Chrome; thu nhỏ ảnh theo max_pixels; lọc tiêu đề bắt đầu bằng số trang |
