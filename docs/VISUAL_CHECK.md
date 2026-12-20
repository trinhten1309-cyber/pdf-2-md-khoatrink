# Soát trực quan 140 trang (10% sách SBR)

Agent so ảnh từng trang PDF (đã cắt bỏ cột Your Notes) với Markdown của trang đó, trên bản cuối
(kernel `khoatrink/pdf2md-sbr-gpu-figures4`, code 898d6d3). Mẫu chọn cố định (seed 20261220): toàn bộ
bảng/biểu đồ/callout/ảnh chụp/hình failed, 40 sơ đồ, 15 trang có số lạ, 10 trang độ phủ thấp, còn lại ngẫu nhiên.
Chia 10 đợt × 14 trang để không dùng hết hạn mức Claude của người dùng trong một lần.

Thang điểm: **Đúng** (đủ chữ, đúng thứ tự, bảng/sơ đồ đúng) · **Nhỏ** (lỗi không đổi nghĩa) · **Sai** (mất/sai nội dung).

Công cụ: `vc.py export <trang,...>` (scratchpad) → `pages/p<N>.png` + `p<N>.md`.

## Các đợt

- Đợt 1: 1 (photo-described), 3 (photo-described), 5 (ngau-nhien), 16 (diagram-converted), 23 (diagram-converted), 28 (diagram-converted), 33 (so-la), 34 (so-la), 43 (diagram-converted), 44 (ngau-nhien), 53 (diagram-converted), 56 (diagram-converted), 76 (ngau-nhien), 82 (diagram-converted)
- Đợt 2: 90 (photo-described), 92 (ngau-nhien), 96 (diagram-converted), 103 (chart-converted), 104 (ngau-nhien), 141 (so-la), 149 (ngau-nhien), 160 (table-converted), 163 (diagram-converted), 165 (do-phu-thap), 169 (do-phu-thap), 173 (ngau-nhien), 174 (ngau-nhien), 177 (diagram-converted)
- Đợt 3: 178 (diagram-converted), 188 (diagram-converted), 195 (ngau-nhien), 196 (chart-converted), 211 (diagram-converted), 224 (diagram-converted), 228 (so-la), 238 (diagram-converted), 239 (so-la), 243 (diagram-converted), 256 (ngau-nhien), 275 (ngau-nhien), 285 (callout-converted), 287 (diagram-converted)
- Đợt 4: 303 (so-la), 311 (diagram-converted), 315 (ngau-nhien), 327 (diagram-converted), 338 (diagram-converted), 345 (do-phu-thap), 378 (ngau-nhien), 379 (photo-described), 381 (diagram-converted), 385 (so-la), 387 (do-phu-thap), 389 (do-phu-thap), 402 (diagram-converted), 437 (ngau-nhien)
- Đợt 5: 445 (diagram-converted), 482 (diagram-converted), 485 (ngau-nhien), 499 (ngau-nhien), 500 (chart-converted), 536 (ngau-nhien), 545 (chart-converted), 548 (ngau-nhien), 560 (ngau-nhien), 571 (do-phu-thap), 584 (table-converted), 591 (do-phu-thap), 603 (photo-described), 634 (ngau-nhien)
- Đợt 6: 655 (ngau-nhien), 657 (diagram-converted), 682 (so-la), 685 (ngau-nhien), 690 (ngau-nhien), 697 (so-la), 732 (chart-converted), 745 (ngau-nhien), 773 (diagram-converted), 784 (ngau-nhien), 810 (photo-described), 819 (diagram-converted), 825 (ngau-nhien), 826 (ngau-nhien)
- Đợt 7: 835 (diagram-converted), 862 (photo-described), 889 (so-la), 927 (ngau-nhien), 944 (ngau-nhien), 954 (ngau-nhien), 955 (ngau-nhien), 958 (so-la), 961 (diagram-converted), 966 (ngau-nhien), 967 (ngau-nhien), 984 (ngau-nhien), 1002 (do-phu-thap), 1011 (ngau-nhien)
- Đợt 8: 1024 (ngau-nhien), 1028 (chart-converted), 1039 (ngau-nhien), 1044 (ngau-nhien), 1049 (ngau-nhien), 1072 (chart-failed), 1074 (diagram-converted), 1097 (diagram-converted), 1105 (diagram-converted), 1114 (chart-converted), 1117 (diagram-converted), 1138 (diagram-converted), 1139 (table-converted), 1146 (so-la)
- Đợt 9: 1180 (so-la), 1187 (callout-converted), 1191 (ngau-nhien), 1195 (ngau-nhien), 1206 (do-phu-thap), 1215 (diagram-converted), 1217 (diagram-converted), 1230 (do-phu-thap), 1231 (ngau-nhien), 1235 (so-la), 1245 (ngau-nhien), 1254 (diagram-converted), 1266 (diagram-converted), 1271 (ngau-nhien)
- Đợt 10: 1277 (so-la), 1279 (callout-converted), 1299 (ngau-nhien), 1306 (chart-converted), 1309 (photo-described), 1315 (ngau-nhien), 1334 (callout-converted), 1348 (ngau-nhien), 1352 (diagram-failed), 1364 (table-converted), 1374 (callout-converted), 1380 (diagram-converted), 1381 (chart-converted), 1382 (diagram-converted)

## Kết quả

| Trang | Loại mẫu | Đánh giá | Ghi chú |
|---|---|---|---|
