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
| 1 | photo-described | Đúng | Mô tả ảnh bìa hợp lý |
| 3 | photo-described | Đúng | |
| 5 | ngẫu nhiên | Sai (cấu trúc) | Đủ chữ; VLM nối mũi tên thành vòng A→…→G→A, hình gốc: A → cột giữa, cột giữa ↓, ↔ F |
| 16 | diagram | Nhỏ | Đủ chữ; tiêu đề 3 / 3.2 / 3.2.2 bị đảo, quan hệ sơ đồ trái mất (MinerU) |
| 23 | diagram | Nhỏ | Đúng cấu trúc; tên nhóm "Influences on ethics/Outcomes" tự đặt |
| 28 | diagram | **Sai** | Sơ đồ bịa cả quy trình "Audit planning… Identify… Recommendation" không có trong hình; "Exam focus" lặp |
| 33 | số lạ | Đúng | Ghi chú bên lề thành đoạn riêng, đủ chữ |
| 34 | số lạ | Nhỏ | Đủ chữ; ô chú thích xuống dòng vụn |
| 43 | ngẫu nhiên | Nhỏ | Mất "The pr" đầu câu ("oposed decrease…") |
| 44 | sơ đồ | Sai (cấu trúc) | Bảng tóm tắt chương bị dàn phẳng: tiêu đề cột tách khỏi danh sách (MinerU) |
| 53 | diagram | Nhỏ | Đủ 5 yếu tố; mũi tên vòng + subgraph thừa tự đặt |
| 56 | diagram | Đúng | |
| 76 | ngẫu nhiên | Nhỏ | Ô IFRS 3 tách nhiều dòng bảng; 2 gạch đầu dòng dồn 1 dòng |
| 82 | diagram | **Sai** | Sơ đồ bịa "Indicator 1/2/3", "Market indicators" (chữ trang vẫn đủ) |

**Đợt 1 (bản 898d6d3):** 4 Đúng · 6 Nhỏ · 4 Sai. Sửa ngay: kiểm tra chữ bịa (47766da) — trên 173 hình đã chuyển
bắt 33 hình (gồm p161, p1105: VLM thêm nội dung IAS 16/IFRS 12 từ kiến thức, không có trên trang; 7 sơ đồ
mô tả biểu tượng; 4 câu trả lời chèn ảnh base64) → làm lại bằng `pdf2md-sbr-gpu-figures5` (15:29 UTC).
Chưa sửa (bước chữ MinerU): thứ tự tiêu đề, bảng tóm tắt dàn phẳng, mất vài ký tự đầu câu, mũi tên sai cấu trúc.
Các đợt sau soát trên bản mới (sau figures5).

## Trang người dùng báo lỗi (kiểm lại sau khi chép lại cả slide)

| Trang PDF | Lỗi | Quy tắc prompt liên quan |
|---|---|---|
| 5, 11, 21, 26, 28, 31, 35, 43, 53, 161–163 | Mermaid bịa/rối, mất mạch | Chép lại cả slide, bỏ Mermaid |
| 57 | Ảnh cắt thiếu, ô rỗng | Chép cả trang |
| 76 | Đạt (mẫu giữ nguyên) | — |
| 87 | 3 điều kiện bị nối thành luồng | Cột mục có chấm ≠ luồng |
| 91 | Màu Mermaid làm chữ không đọc được | Bỏ màu; lưới ô → bảng |
| 92 | Đạt (mũi tên đúng) | Chỉ "→" khi có mũi tên thật |
| 96 | Mermaid quá nhỏ | Danh sách chữ thường |
| 102 | Ảnh cắt lẹm, giải thích tách khỏi ô của nó | Giải thích nằm dưới tiêu đề của nó |
| 129 | Mất 2 tiêu đề in đậm "Costs to obtain/fulfill a contract" | Tiêu đề trên băng/mũi tên → heading |
| 160 | Bảng ô gộp bị lệch, ô trống thừa | Bảng ô gộp → HTML trơn có rowspan/colspan |
| 161 | Ảnh cắt thiếu, bịa "Components"/"Includes" | Chép cả trang, không thêm nhãn |
| 162 | Công thức thành "= = =" | 1 thanh xám = "−", 2 thanh = "=" |
| 163 | "Requirement of revaluation" chỉ còn số 1, 2, 3 | Số đi kèm chữ của nó |
| 165 | Bút toán Dr/Cr bị căn giữa trong ô Mermaid | Mỗi dòng Dr/Cr một dòng, căn trái, dưới tiêu đề ô |
| 173 | Tiêu đề ô "Gain/Loss from disposal" bị tách khỏi bút toán của nó thành 2 nhánh | Tiêu đề + thân ô là một ô |
| 178 | Công thức Cost model thành chuỗi Mermaid dọc, mất dấu = và − | Công thức một dòng; thanh xám = dấu |
| 196 | Luồng 4 hàng (nhãn + giải thích) + dòng thời gian bị tóm thành bảng 3 dòng bịa "Category/Value", mất gần hết nội dung | Luồng hàng "**Nhãn** — giải thích" + ↓; dòng thời gian một dòng; độ phủ ≥ 80% |
| 212 | 2 trường hợp (Finite/Infinite useful life) bị nối thành 1 chuỗi, nhãn nằm sai ô | Mũi tên có nhãn = trường hợp riêng: "**nhãn** → ô" |

## Quyết định sau lượt góp ý sơ đồ (v3)

- Người dùng chọn **clone SVG từ lớp vector PDF** (miễn phí, CPU) thay cho VLM viết lại và thay cho bảng lưới
  (p16 dạng bảng bị chê). Bước `layout`: SVG trước cho trang sơ đồ; bảng HTML trước chỉ khi trang chỉ có bảng.
- Đã xác nhận: SVG inline hiển thị tốt trong Obsidian.
- Kết quả cả sách: 207 trang SVG + 1 trang bảng / 217 trang có sơ đồ; 9 trang chưa clone (5 ít nét vẽ,
  4 chữ nằm trong ảnh) giữ bản VLM cũ.
- Đã kiểm bằng mắt: p4, p16, p57, p92, p102, p129, p160 (bảng), p178, p196, p212, p226, p737 (chữ xoay).
- Còn biết: chữ dính khi PDF thiếu dấu cách ("thefinancial", p226).

## Đợt 2 (bản v4, 2026-12-20) — soát kỹ phần trình bày, lỗi lặp

Quét tự động cả sách trước khi soát:
- **Chữ sơ đồ hiện hai lần**: 157 trang SVG vẫn giữ chữ MinerU trải phẳng của chính sơ đồ (556 đoạn) →
  `merge.strip_cloned_text` bỏ dòng đã có trong bản clone (≥80% cặp từ liền nhau khớp). Còn 0.
- **Tiêu đề slide in lại mỗi trang**: 1105 tiêu đề trùng mục đang mở → `pages.dedupe_headings` (bỏ trùng theo
  chữ, sửa "3.2 3.2.2.", mượn số mục bị rơi từ tiêu đề cùng tên ±400 dòng, nhãn không số không được cao cấp hơn
  mục có số đang mở). 4794 → 2502 tiêu đề.
- **Mất chữ trong SVG** (dòng căn đều bị tách mảnh p705, khung sơ đồ cao bị coi là thanh tiêu đề p225, chữ cạnh
  sơ đồ p163, chữ trắng ẩn "Title" p163, chữ tràn/cắt do font) → sửa trong `layout.svg_clone_page`;
  kiểm chéo từ ≥5 chữ của PDF trên mọi trang SVG: không còn thiếu.

| Trang | Loại mẫu | Đánh giá | Ghi chú |
|---|---|---|---|
| 90 | photo-described | Đúng | Bìa chương |
| 92 | ngẫu nhiên | Đúng | SVG |
| 96 | diagram | Đúng | SVG (trước: Mermaid quá nhỏ) |
| 103 | chart | Đúng (sau sửa) | SVG từng vẽ lại tên chương/mục đầu trang; "Treatment:" thành tiêu đề cấp 3 làm đứt mục lục |
| 104 | ngẫu nhiên | Đúng | |
| 141 | số lạ | **Sai (cấu trúc)** | Sơ đồ Yes/No không được nhận là hình → không clone; mất "No"/"Yes" |
| 149 | ngẫu nhiên | **Sai (cấu trúc)** | Cặp điều kiện → kết quả bị trải phẳng; "A Contract asset" thành tiêu đề |
| 160 | table | Đúng | Bảng HTML rowspan; bỏ "Note:" thừa |
| 163 | diagram | Nhỏ | Đủ 3 yêu cầu trong SVG; số 1–3 là ảnh nên không hiện |
| 165 | độ phủ thấp | Đúng (sau sửa) | SVG từng vẽ lại tên mục đầu trang |
| 169 | độ phủ thấp | Đúng | Bảng MinerU |
| 173 | ngẫu nhiên | Đúng | SVG |
| 174 | ngẫu nhiên | Đúng | |
| 177 | diagram | Đúng | SVG |

Còn mở: sơ đồ mà bước hình không nhận ra (p141, p149, p44, p297…). Quét vector: 266 trang có ≥3 khung chữ mà
chưa clone và MinerU không ra bảng; 123 trang trong đó có mũi tên/đường nối. Chưa clone vì lẫn trang chỉ là
hộp chú thích (p77, p415) — cần chọn tiêu chí.

## Sơ đồ vector bước hình bỏ sót (bản v5)

MinerU chỉ cắt thành hình những sơ đồ có ảnh; sơ đồ vẽ toàn bằng nét vector thì bị trải thành đoạn văn nên
không qua bước phân loại/clone. Người dùng xem 5 trang mẫu (p141, p181, p869 vỡ; p258, p77 chỉ là khung chữ)
và chọn clone SVG.

- **Tiêu chí** (`layout.side_by_side_rows`): ≥2 hàng có khối chữ đặt cạnh nhau (chồng ≥50% chiều cao, cách
  >8pt) + ≥3 nét vẽ, trang chưa là ứng viên và MinerU không ra bảng. Danh sách ô số xếp dọc (p258) và một hàng
  biểu tượng (p77) không tính. Tiêu chí cũ "mũi tên/đường nối" (123 trang) lẫn nhiều trang chỉ là khung.
  Kết quả: 101 trang; soát ảnh thu nhỏ cả 101 trang: đều là bố cục nhiều cột/sơ đồ thật. Nhận 99 (p876,
  p1326 chữ nằm trong ảnh). Kết quả dò lưu ở `_work/layout/vector_pages.txt`.
- **Chèn vào trang**: trang không có dấu hình → SVG đặt vào chỗ dòng đầu tiên bị bỏ vì trùng chữ sơ đồ.
- **Lỗi cũ lộ ra khi soát** — bỏ khối chữ trùng *đuôi* một tiêu đề làm mất nhãn ô trên 16 trang đã clone
  (p181 "Investment property" trùng đuôi "2. IAS 40 – Investment property"; p869 "Operating"; p211, p491,
  p500, p617, p856…). Nay: so nguyên văn; dạng bỏ số mục chỉ tính khi bên trái cùng hàng có ô ghi đúng số đó
  ("1.2 ▸ Scope"), ô số xếp thành cột là danh sách chứ không phải số mục (p869).
- **Tiêu đề ô không số** ("What are the requirements of IAS 28?", "KEY POINT", "Accounting treatment") giữ
  trong SVG, bỏ bản Markdown — trước đó tiêu đề đứng sau sơ đồ, tách khỏi nội dung ô (p1058). "Example …"
  vẫn là tiêu đề Markdown (mục lục Obsidian). Tiêu đề có số/dài chỉ bỏ khi trùng nguyên một ô
  (p872 "3 Financing category" không bị bỏ vì câu "…or financing category").
- **Thứ tự đọc trong SVG** theo hàng thị giác (`_reading_order`): lời giải thích 2 dòng không còn đứng trước
  nhãn của nó (p869).

Kiểm chéo bản v5: 311 SVG + 1 bảng; 0 trang SVG còn chữ MinerU trùng; mọi từ ≥5 chữ cái của PDF trên trang SVG
đều có trong Markdown; tiêu đề có số chỉ mất bản lặp đầu trang (p467, p706, p872) hoặc tiêu đề rác
("1 7 Operating"). Chưa bắt: p44 (1 hàng cạnh nhau), 69 trang MinerU ra bảng (giữ bảng Markdown).

## Đợt 3 (bản v5 → v6, 2026-12-21)

Cách soát: ảnh đôi (trang PDF | Markdown đã hiển thị), Claude xem từng ảnh. 9 Đúng, 5 Nhỏ, 0 Sai sau sửa.

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p178 | Sai → Đúng | Mất 2 gạch đầu dòng "Cost model / Fair value model" phía trên sơ đồ: bước bỏ chữ trùng SVG xoá cả chữ nằm ngoài sơ đồ. Sửa: layout ghi `outside` (dòng PDF không đưa vào SVG), render giữ dòng trùng chúng. |
| p188 | Nhỏ → Đúng | Chữ dính trong SVG ("shouldbereclassified", "revaluationreservewithinequity"): pdfplumber nối từ ở dòng căn đều. Sửa 5928646 (17 dòng cả sách). |
| p195, p196, p211, p228, p256, p275, p287 | Đúng | |
| p224 | Nhỏ | Hình mũi tên nối khác bản gốc, nội dung đủ. |
| p238 | Đúng | Tiêu đề lặp "Example 8 (Answer)", "5.3.1" bị gộp (chủ ý). |
| p239 | Nhỏ | Tiêu đề bảng MinerU lệch cột ("Carrying amount Impairment loss($m)"); số liệu đúng. |
| p243 | Nhỏ | "❖ Fair value method" lần đầu là chữ thường, lần sau là tiêu đề đậm. |
| p285 | Nhỏ | Trang bìa chương thành khung `[!note]` thay vì tiêu đề. |

Thêm: dòng "• A • B" (engine nối nhiều gạch đầu dòng) tách thành danh sách Markdown `- A` / `- B`
(`textfix.bullet_lists`; 25 dòng nối, ~230 dòng "•" cả sách). Từ đợt 4 soát trên bản v6.

## Đợt 4 (bản v6, 2026-12-21)

8 Đúng, 5 Nhỏ, 1 Sai → đã sửa.

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p303, p327, p338, p378, p379, p437 | Đúng | |
| p311 | Đúng/Nhỏ | Nhãn ô 01 "The initial amount of the liability recognised" nằm ngoài SVG (dòng chữ trên hình); đủ chữ. |
| p315 | Nhỏ | Các dòng kẻ để điền đáp án (Fill in the blanks) không có; "Required:" mất in đậm. |
| p345 | Nhỏ → Đúng | Ô bảng MinerU dính chữ "thatdoesNOTtransfersubstantially", "oftheunderlying": code tách từ mới (c3069e8…5928646) chưa chạy lại collect trên v6. Áp lại cả sách: 11 dòng sửa (p79 "alisted", p133, p201, p410, p740, p1294…). |
| p381 | Nhỏ | Tiêu đề "1.2 Scope" đứng trước SVG chứa cả sơ đồ 1.1 và thanh "1.2" — thứ tự mục lệch. |
| p385 | Sai → Đúng | Phân số xếp chồng 6/12 thành "612" (đọc sai số). Sửa: `pdf2md/fractions.py` — tử/mẫu cỡ nhỏ cùng tâm, có vạch ngang giữa → "6/12". Cả sách sửa 10 chỗ trong chữ thường (p109, p316, p321, p337, p385, p994, p1006, p1007); phân số trong SVG vẫn xếp chồng như gốc. |
| p387, p389 | Nhỏ | MinerU mất dòng "STATEMENT OF FINANCIAL POSITION AS AT 31 DECEMBER 20X3"; p387 tiêu đề cột hỏng "20X2 (0)", "20X1 ($$0)". |
| p402 | Nhỏ | Tiêu đề "2. Impairment losses (Rhea)" lặp lại sau SVG (đã có trong SVG). |

Kiểm chéo cả sách (`vc/missing.py`, dòng PDF ≥4 từ không có trong Markdown cuối của trang): 93 dòng / 74 trang,
phần lớn là phân số trong SVG (chữ tách dòng), tiêu đề "Example … (Answer)" lặp bị gộp (chủ ý).

## Đợt 5 (bản v6, 2026-12-21)

8 Đúng, 4 Nhỏ, 2 Sai → đã sửa.

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p445, p485, p500, p536, p545, p560, p584, p603 | Đúng | |
| p482 | Sai → Đúng | Mất tiêu đề "Initial measurement": nhãn ngắn bị coi là chữ sơ đồ vì lọt trong câu "Treatments of initial measurement". Sửa: nhãn ngắn phải trùng nguyên một dòng/ô của SVG hoặc là đầu một ô. Cả sách giữ lại thêm 3 tiêu đề (p107 "Note:", p1306 "Philips"). |
| p571 | Sai → Đúng | MinerU bỏ cả bảng không kẻ khung (13,950 / (15,100)…). Sửa: `layout.lost_number_rects` — trang mà engine sót ≥4 số (≥30% số của trang) được dựng SVG từ vị trí chữ PDF dù không có nét vẽ. Cả sách 4 trang: p571, p983, p1039, p1206 — đều đủ số liệu. |
| p499 | Nhỏ | Hai gạch đầu dòng gộp thành một. |
| p548 | Nhỏ | 4 gạch đầu dòng (IFRS 5…, IAS 19…) trải thành một đoạn. |
| p591 | Nhỏ | Bảng pro-forma trải thành dòng (đủ số); mất hộp chú thích "Referring for each components to present in Step 2". |
| p634 | Nhỏ | Ô "–" của hàng Tax base để trống. |

## Đợt 6 (bản v6, 2026-12-21)

7 Đúng, 6 Nhỏ, 1 Sai → đã sửa.

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p682, p685, p690, p745, p810, p819, p826 | Đúng | |
| p697 | Sai → Đúng | Công thức chiết khấu "$10m × 1/(1+0.08)¹⁰" bị trải thành "1(1+0.08)10". Sửa: `fractions._formula_fractions` — tử/mẫu lấy theo vạch phân số, mẩu nằm cao hơn mẫu là số mũ → "1/(1+0.08)^10". Cả sách chỉ trang này có dạng đó. |
| p655 | Nhỏ | Hai gạch đầu dòng cuối dính một dòng; mất huy hiệu "02". |
| p657 | Nhỏ | "3. Steps" đứng trước "SUMMARY"; mất dấu "=", "×" trong chuỗi công thức. |
| p732 | Nhỏ | Tiêu đề "2.1 Definition" thành "1. Definition". |
| p773 | Nhỏ | SVG thiếu dải tiêu đề "IAS 8 BASIS OF PREPARATION…". |
| p784 | Nhỏ | Hai gạch đầu dòng IAS 2 / IAS 8 dính một dòng; bước 3 đứng trước bước 2. |
| p825 | Nhỏ | Tiêu đề "3.1 Power" thành "3.1 .1 > Power". |

## Đợt 7 (bản v6, 2026-12-21)

8 Đúng, 5 Nhỏ, 1 Sai → đã sửa.

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p862, p927, p944, p954, p958, p966, p967, p984 | Đúng | |
| p1002 | Sai → Đúng | Bảng (a)/(b)/(c) còn đủ số nhưng mất cột nhãn hàng ("Other net assets", "Share capital"…): số không còn nghĩa. Sửa: `layout._lost_label_rect` — hàng PDF có nhãn ngắn cách xa ≥2 số mà nhãn không có trong chữ engine (≥2 hàng, ≥30%) → dựng lại vùng bảng bằng SVG; bảng engine trùng hết chữ/số với SVG thì bỏ. Cả sách chỉ trang này (số bảng 326 → 325). |
| p835 | Nhỏ | Mất số 1–4 trên vòng; ô chữ dưới trái đè lên vòng tròn. |
| p889 | Nhỏ | Mất bong bóng "$23,000 - $20,000". |
| p955 | Nhỏ | 4 bút toán Dr/Cr dính một dòng. |
| p961 | Nhỏ | "full disposal…" nằm ngoài SVG, mất khung. |
| p1011 | Nhỏ | Mất số 1–3; dòng "Consolidated statement of financial position:" lặp dưới SVG. |

## Đợt 8 (bản v6, 2026-12-21)

6 Đúng, 5 Nhỏ, 3 Sai (chưa sửa).

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p1039, p1072, p1074, p1097, p1114, p1117 | Đúng | p1039 là SVG dựng lại. |
| p1024 | Nhỏ | Bảng bị dàn thành một đoạn văn, số còn đủ. |
| p1028 | Nhỏ | Đoạn văn lặp dưới SVG; mất số 01–04. |
| p1105 | Nhỏ | Tiêu đề "4. Current Developments" nằm sau SVG; một ô trống. |
| p1138 | Nhỏ | Một ô trống. |
| p1139 | Nhỏ | Mất gạch chân và căn cột. |
| p1044 | Sai | Bảng hưu trí mất các số (10), 7, (3). |
| p1049 | Sai | Bảng tổng quan rối, mất các mục cột I/II. Engine có `<table` nên bước sơ đồ vector bỏ qua trang này. |
| p1146 | Sai | Ba nhãn dính vào một ô, không rõ nhãn nào đi với số nào; tiêu đề 4.3 đứng trước 4.2. |

Đã thử mở rộng `_lost_label_rect` xét từng hàng (nhãn + số đầu tiên) để bắt p1044: cả sách bị đánh dấu 45 trang, đa số là bút toán Dr/Cr hay bảng mà MinerU chỉ viết khác khoảng trắng. Quá nhiều báo nhầm nên đã bỏ, giữ bản cũ (chỉ p1002). Cùng bảng hưu trí ở p598 cũng mất số như p1044 — cần cách khác: so số của hàng có nhãn với chữ engine thay vì so cả nhãn.

## Đợt 9 (bản v6, 2026-12-21)

7 Đúng, 5 Nhỏ, 2 Sai. Đã sửa lỗi đoạn văn lặp (2 trang trong lô này, thêm p1028 ở đợt 8).

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p1180, p1206, p1215, p1217, p1235, p1254, p1266 | Đúng | |
| p1187 | Nhỏ → đã sửa | Đoạn "cash flows from investments…" lặp trên SVG; mất tiêu đề "4. Proposed Changes to IAS 7". |
| p1245 | Nhỏ → đã sửa | Đoạn "Choice of accounting policies…" lặp trên SVG. |
| p1195 | Nhỏ | Bảng Dividends lệch hàng tiêu đề $'000; mất số (2), (3). |
| p1231 | Nhỏ | Bảng trải phẳng thành dòng; dòng lạc "Your Notes"; mất chữ "Less". |
| p1271 | Nhỏ | Tiêu đề thừa "4.5 4. Disclosure". |
| p1191 | Sai | Tài khoản chữ T rối: tiêu đề OCR sai ("iivestient inf Assuclate/Jv"), "C/f – Investment" dính vào hàng Dividends received. |
| p1230 | Sai | Mất hai dòng (i) và (ii) "Calculate the…"; 5 gạch đầu dòng dính một dòng. Trang có lớp chữ, MinerU bỏ sót. |

Sửa đoạn văn lặp: chữ căn đều trong SVG bị tách thành từng từ/cụm theo thứ tự lẫn, nên phép so cặp từ liền
nhau (≥80%) trượt. `merge.strip_cloned_text` thêm: dòng ≥8 từ, ≥50% cặp từ khớp và ≥95% từ có trong chữ SVG → bỏ.
Cả sách bỏ thêm 36 đoạn lặp; soát ảnh 8 trang (p157, p185, p677, p698, p914, p928, p1186, p1333) đều bỏ đúng.

## Đợt 10 (bản v6, 2026-12-21)

10 Đúng, 3 Nhỏ, 1 Sai (chưa sửa).

| Trang | Đánh giá | Ghi chú |
|---|---|---|
| p1277, p1279, p1299, p1309, p1334, p1348, p1364, p1380, p1381, p1382 | Đúng | |
| p1374 | Nhỏ → đã sửa | Bìa chương: VLM trả về "```markdown" + ~200 dòng "> " rỗng. `merge.render_figure`: bản chuyển không có chữ nào thì giữ ảnh. Cả sách chỉ trang này. |
| p1315 | Nhỏ | Số 1–7 trên hình lục giác rơi thành dòng lẻ, lệch khỏi mục. |
| p1352 | Nhỏ | Tiêu đề 4.2.1 lặp (một lần tiêu đề, một lần trong SVG). |
| p1306 | Sai | Mất biểu đồ Philips (EUR 289 M, 1.74 B…): VLM đã chuyển đúng thành bảng nhưng bản clone bố cục (chỉ có khung tiêu đề Exhibit 7) thay chỗ hình. Thử điều kiện "clone thiếu số của hình" trên cả sách: nhiều trang sơ đồ tốt bị bắt nhầm (số rác trong đầu ra VLM) nên chưa sửa. |

## Tổng kết đợt 3–10 (112 trang, bản v6)

| | Đúng | Nhỏ | Sai |
|---|---|---|---|
| Số trang | 63 | 38 | 11 (5 đã sửa, 6 còn mở) |

Đã sửa trong code (có test): phân số chồng có số mũ (p697), bảng engine mất nhãn hàng dựng lại bằng SVG (p1002),
đoạn văn lặp cạnh SVG khi chữ căn đều (36 đoạn cả sách), đầu ra VLM rỗng (p1374), cùng các lỗi ở đợt 4–5.

Còn mở lúc đó (đã sửa 2026-12-26, xem mục dưới):
- Bảng mất số hoặc nhãn: p1044, p598 (bảng hưu trí), p1146 (nhãn dính một ô), p1049 (bảng tổng quan, engine có `<table` nên bỏ qua bước sơ đồ vector).
- Tài khoản chữ T rối (p1191); MinerU bỏ sót dòng trên trang có lớp chữ (p1230).
- Clone bố cục thay mất hình đã chuyển tốt (p1306).
- Lỗi Nhỏ hay gặp: số thứ tự trên hình rơi lẻ hay mất, bảng trải phẳng thành dòng, tiêu đề lặp hoặc sai chỗ.

## Sửa các trang Sai còn mở (2026-12-26)

Dựng lại cả sách trên CPU (collect + layout + render) từ output `pdf2md-out-sbr` và `pdf2md-sbr-gpu-figures4`, so bản
trước với bản sau. Đã xem ảnh mọi trang bị quy tắc bảng tác động.

| Trang | Kết quả | Cách sửa |
|---|---|---|
| p1306 | Sai → Đúng | `raster_data_figure`: biểu đồ/bảng có ≥3 số không có ở lớp chữ PDF là ảnh → giữ bản chuyển, không cho bản clone thay. Cả sách chỉ có trang này. |
| p1044, p598 | Sai → Đúng | `_broken_table_rect`: so số của hàng có nhãn với chữ engine. |
| p1146 | Sai → Đúng | Một ô bảng chứa nhãn của ≥2 hàng → dựng lại. |
| p1049 | Sai → Đúng | Trang có bảng mà mất ≥6% từ → dựng lại. "I. Introduction" nằm trên sơ đồ, ô của nó để trống (Nhỏ). |
| p1191 | Sai → Đúng | Bảng có từ không có trong PDF → dựng lại, đủ kẻ chữ T. |
| p1230 | Sai → Nhỏ | `textgaps.py` chèn lại (i), (ii). Năm gạch đầu dòng vẫn dính một dòng. |

- Quy tắc bảng dựng lại 37 trang (trước đây 5), không trang nào bị bắt nhầm bảng đang đúng về số; p877 chỉ sai vài ký
  tự. Nhiều trang chưa từng soát bị lệch số thật: p880, p882, p949, p1155 (số sang hàng khác), p1040, p1232 (mất số).
- `textgaps.py` chèn 5 dòng trên 4 trang (p658, p1206, p1230, p1232).
- SVG trước đây bỏ mọi đường kẻ ngang/dọc (rect bề dày 0): 74 trang có lại đường kẻ bảng, gạch chân, đường nối.
- Còn mở: p658 vẫn mất 10, (12), 87 và 300 của bảng thuế (số trùng với số trong đoạn văn nên không đủ ngưỡng).

## Thử PDF ảnh giả lập (2026-12-21, code 350ed74, Kaggle T4, `ocr: auto`)

File thử (không commit): 30 trang SBR — 28 trang thành ảnh xám 200 dpi, nghiêng ±1.5°, mực nhạt, nền ngả, mờ,
nhiễu, chấm bụi, JPEG 55, không lớp chữ; 2 trang giữ chữ (p437, p545). Bản giả lập khá nặng (mờ hơn 8 trang thử
trước).

- **Định tuyến**: đúng 28/30 trang ảnh, 2 trang chữ đi đường thường. Xoay thẳng đo được góc từng trang.
- **Thời gian**: tổng 1352 s (cài 109 s, pipeline 1209 s: làm sạch 87 s, MinerU ~2 phút, Qwen hình 12 × 33 s,
  Qwen chép trang 15 × 31 s). ≈ 45 s/trang khi bật Qwen cho cả hình lẫn trang.
- **Chất lượng (xem 24 trang)**: 6 Đúng, 9 Nhỏ, 9 Sai.
  - Tốt: đoạn văn dài (p385, p1058), bảng có khung (p387, p584, p634, p239), trang chữ.
  - Sai 1 — SVG OpenCV vẽ cả nhiễu nền thành mảng xám (p141, p160, p178, p445, p869).
  - Sai 2 — mất hàng bảng không khung (p1039 mất Goodwill/Intangible/388; p1206 mất 4 hàng cuối).
  - Sai 3 — số sai mà không bị đánh dấu: p385 "$77 million" → "$7 million", mất "x 6/12"; p983 "$143,0000";
    p402 ô bảng "Carying aounsets 20".
  - Chữ OCR kém được đánh dấu `==…==` đúng quy định (p107, p188, p1384), nhưng p188/p1384 nhiều đoạn rác.
- **Lỗi hạ tầng**: Kaggle không cài pymupdf/pdfplumber nên bước clone bố cục trang chữ bị bỏ qua —
  sửa `remote_run.py` cài `pdf2md[layout]`.

### Lần 2 (code 3aaeaec, cùng file, cùng cấu hình)

Sửa 3 lỗi chính rồi chạy lại: tổng 1352 s (cài 118 s, pipeline 1197 s) — không chậm hơn.

- **SVG OpenCV**: xoá chữ bằng màu viền quanh khung (bỏ inpaint), lọc nhiễu, nét viền mờ chỉ nhận khi là đoạn
  thẳng dài, bỏ mảng loang nhạt; vùng sơ đồ không còn lan sang cột "Your Notes". Clone 10/21 trang ảnh (lần 1: 7).
  p141, p160, p178, p869 sạch hơn nhiều, còn vài mảng nêm nhỏ.
- **Bảng không khung**: dựng lại cả hàng nhãn đứng riêng, dòng cộng, và ô số sát mép dưới. p1039 đủ 7 hàng,
  p1206 đủ 9 hàng (chỉ thiếu "(X)", "X" do OCR phụ không đọc ra).
- **Soát số với OCR phụ**: 4 số được sửa đúng (p385 "$7 million" → "$77 million", p983 "$143,0000" → "$143,000",
  p188 "600,00" → "600,000", p571 "217,00" → "217,000"), 1 số được tô để soát (p402). Không có lần sửa sai nào.
- **Chất lượng (24 trang)**: 7 Đúng, 16 Nhỏ, 1 Sai (lần 1: 6 / 9 / 9). Còn Sai: p402 — ô bảng có phân số
  "Carrying amount of net assets [320 + (48 x 9/12)]" vẫn thành "Carying aounsets 20".
- Còn Nhỏ: p385 mất "x 6/12" (phân số xếp chồng trên ảnh), dòng chữ lặp ngay trên SVG (p141, p178), chữ rác
  `==…==` (p160).

## Thử PDF ảnh thật (2026-12-21, `ocr: auto`, Kaggle 2× T4)

File: bản in ảnh do người dùng tạo (`khoatrink/sbr-scan`, không commit): 1404 trang, mỗi trang ghép từ 10–12 dải
ảnh ~200 dpi, không lớp chữ, ảnh sạch (không nghiêng/nhiễu). Cắt 30 trang (`khoatrink/sbr-scan-cut`): đúng 30
trang của lần giả lập để so trực tiếp, đổi p482 lấy p285 (trang bìa chương). Chấm bằng ảnh trang PDF đặt cạnh
Markdown đã render (Playwright), số liệu đối chiếu thêm với PDF chữ gốc.

- **Lần 1** (code a8ec1e9): 1205 s (cài 131 s, pipeline 1059 s), Qwen chép 15 trang (đạt 11).
  **9 Đúng, 13 Nhỏ, 8 Sai** — kém hơn bản giả lập dù ảnh sạch hơn. Lỗi lặp lại:
  - Bảng không khung MinerU lệch hàng/cột (p571 "(465) 370" chung ô, p584 số trải thành một dòng, p1039 "388"
    gán cho "Current assets").
  - Bước sửa từ thay từ ĐÚNG bằng từ của dòng OCR khác, không đánh dấu: p385 "remeasured" → "depreciated",
    p327 "Recalculate" → "Make a corresponding Step3 Remeasure" (trong 30 trang mẫu các từ này chỉ gặp một lần nên
    bị coi là chữ lạ).
  - `\==$6,000==`: dấu tô đặt sau dấu thoát `\$` nên Obsidian hiện nguyên dấu bằng (p239, p634).
  - Bản Qwen tốt bị loại oan: "000" trong "$'000", huy hiệu "01 02 03", OCR đọc "$100,00" (p188, p303, p327, p1206).
  - Chữ nhỏ dòng sát nhau MinerU đọc thành rác `==…==` (p188, p385, p560), OCR phụ đọc đúng nhưng chỉ chèn thêm.
- **Sửa** (b328986, e2923f9 và commit sau): giới hạn bước sửa từ (độ giống ≥0.6; đúng 0.83–0.95, sai 0.19–0.48);
  dấu tô bọc cả dấu thoát; soát số bỏ qua số 0 đầu, số OCR thiếu một chữ số, "$000", "IAS/AS 16", phân số "/12";
  chữ có trong bản MinerU không tính là bịa; trang ảnh có bảng hoặc có `==…==` được Qwen chép lại cả trang;
  bảng Markdown của Qwen có hàng tiêu đề ít ô hơn được bù ô (p571: Obsidian bỏ cả cột "(15,100)…");
  bản bị loại lưu lại để kiểm lại bằng CPU.
- **Lần 2** (b328986): 1691 s (cài 108 s, pipeline 1556 s; Qwen chép 28 trang × 35 s, đạt 23).
  **16 Đúng, 10 Nhỏ, 4 Sai.** p327, p381, p584, p634, p1039, p560 thành Đúng.
- **Lần 3** (e2923f9, 5 trang còn lỗi, 743 s): 3/4 lần loại là đúng (Qwen bỏ cột p239, bỏ dòng 403.5 p402, gộp
  bảng p983). Kiểm lại bằng CPU với 2 sửa cuối: p385 đạt (chỉ còn "AS 16" thiếu chữ I mờ), p571 đủ 2 cột.
- **Kết quả sau sửa: 17 Đúng, 11 Nhỏ, 2 Sai** (giả lập lần 2: 7 / 16 / 1 trên 24 trang).

| Trang | Kết quả | Ghi chú |
|---|---|---|
| p141, p285, p311, p327, p345, p381, p387, p437, p445, p548, p560, p571, p584, p634, p1039, p1306, p1384 | Đúng | |
| p107 | Nhỏ | mất "(a)", "(b)" và vài chữ ("if", "of") |
| p160, p178 | Nhỏ | SVG tốt; dòng rác `==…==` lặp, dấu "=" thành "-" trong SVG p178 |
| p239 | Nhỏ | bảng tiêu đề lệch cột; câu "$0.1 million … to PPE" thành rác (có tô) |
| p303 | Nhỏ | "BPractical" dính chữ |
| p385 | Nhỏ | "IAS 16" → "AS 16" |
| p545, p869, p1058, p1206, p983 | Nhỏ | thứ tự đoạn/ô lệch nhẹ, số đúng |
| p188 | Sai | SVG OpenCV được ưu tiên hơn bản Qwen đạt; chữ ngoài SVG rác, "$100,00" không tô |
| p402 | Sai | ô "Carrying amount of net assets [320 + (48 x 9/12)]" mất phân số, rời khỏi bảng |

- **Còn lại**: trang có SVG OpenCV vẫn ưu tiên SVG (theo quyết định v3), nên chữ ngoài sơ đồ vẫn là chữ MinerU
  (p188); phân số xếp chồng trong ô bảng ảnh (p402). Cả sách: ~93% trang ảnh sẽ qua Qwen (≈35 s/trang) →
  ~13 giờ GPU cho 1404 trang, phải chia ≥2 phiên Kaggle.
