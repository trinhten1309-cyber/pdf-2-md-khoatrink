"""Bước 3f-a – "Clone bố cục": dựng bảng HTML trơn từ lớp vector của PDF, KHÔNG dùng VLM.

Slide học (SBR) vẽ sơ đồ bằng khung chữ nhật có chữ thật bên trong. Code đọc thẳng vị trí khung,
chữ (kèm in đậm), mũi tên nhỏ và dấu "=" / "−" vẽ bằng thanh xám, rồi xếp chúng vào một lưới:
mỗi khung là một ô, khung trải nhiều hàng/cột thành rowspan/colspan. Không có chữ nào do model đoán
nên không thể bịa; bố cục giống slide (bỏ màu).

Chỉ nhận trang có dạng lưới rõ ràng (bảng, khung xếp hàng/cột, công thức khung). Sơ đồ tự do (vòng
tròn, mũi tên cong, nhãn rải rác) bị từ chối để bước chép lại bằng VLM (slides.py) xử lý.

Cần `pymupdf` (khung, chữ xoay) và `pdfplumber` (tách từ theo khoảng cách ký tự).
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from ..textfix import split_joined_words, vocabulary

NOTES_X = 272          # slide có cột "Your Notes" bên phải từ x≈274 pt
HEADER_Y = 30          # dòng đầu trang (tên chương + số trang)
TITLE_Y = 64           # tên chương và tên mục lớn của slide nằm trên mức này
MIN_FILL = 0.45        # tỉ lệ ô có nội dung tối thiểu của lưới
MAX_FREE_IN_REGION = 1  # khối chữ nằm ngoài khung nhưng trong vùng sơ đồ: nhiều hơn → sơ đồ tự do


def _rect(x0, y0, x1, y1):
    import pymupdf as fitz
    return fitz.Rect(x0, y0, x1, y1)


def _shapes(pg, x_max: float):
    import pymupdf as fitz
    boxes, bars, arrows, eqs = [], [], [], []
    for d in pg.get_drawings():
        r = d["rect"]
        if r.width > 0.9 * pg.rect.width and r.height > 0.9 * pg.rect.height:
            continue
        if r.x0 >= x_max - 1 or r.y1 < HEADER_Y:
            continue
        kinds = {it[0] for it in d["items"]}
        fill = d.get("fill")
        if fill and kinds <= {"re"} and r.height < 8 and 5 < r.width < 22:
            (eqs if len({round(it[1].y0) for it in d["items"]}) >= 2 else bars).append(fitz.Rect(r))
            continue
        if (fill and kinds == {"l"} and len(d["items"]) >= 5 and min(r.width, r.height) < 12
                and max(r.width, r.height) < 40):
            arrows.append((fitz.Rect(r), "↓" if r.height >= r.width else "→"))
            continue
        if r.width < 15 or r.height < 8 or not (fill or d.get("color")):
            continue
        if r.y0 < 90 and r.height < 20 and r.width > 150:  # thanh tiêu đề mục (đã có trong chữ của trang)
            continue
        # khung chữ nhật, hoặc chữ nhật bo góc (đoạn thẳng + cung). Đa giác toàn đoạn thẳng (mũi tên to,
        # chevron, SBR p212) không phải khung.
        n_c = sum(1 for it in d["items"] if it[0] == "c")
        n_l = sum(1 for it in d["items"] if it[0] == "l")
        if kinds <= {"re", "qu"} or (kinds == {"l", "c"} and n_c == 4 and n_l <= 4 and r.width > 30 and r.height > 10):
            boxes.append(fitz.Rect(r))
    uniq = []
    for r in sorted(boxes, key=lambda r: r.get_area()):
        if not any(max(abs(r.x0 - u.x0), abs(r.y0 - u.y0), abs(r.x1 - u.x1), abs(r.y1 - u.y1)) < 3 for u in uniq):
            uniq.append(r)
    boxes = [b for b in uniq if not any(o != b and b.contains(o) for o in uniq)]  # bỏ khung nền
    ops = [(e, "=") for e in eqs]
    seen = []
    for b in bars:
        if not any(abs(b.x0 - s.x0) < 2 and abs(b.y0 - s.y0) < 1 for s in seen):
            seen.append(b)
    for b in seen:
        below = [o for o in seen if o is not b and abs(o.x0 - b.x0) < 2 and 0 < o.y0 - b.y0 < 7]
        above = [o for o in seen if o is not b and abs(o.x0 - b.x0) < 2 and 0 < b.y0 - o.y0 < 7]
        if below:
            ops.append((b | below[0], "="))
        elif not above:
            ops.append((b, "−"))
    return boxes, ops, arrows


def _is_white(color) -> bool:
    """Chữ màu trắng (vd. chữ mẫu "Title" ẩn trong khung tròn của template, p163) — không phải nội dung."""
    if not color or not isinstance(color, (tuple, list)):
        return False
    c = [float(x) for x in color if isinstance(x, (int, float))]
    if len(c) == 4:
        return all(x < 0.03 for x in c)
    return bool(c) and all(x > 0.97 for x in c)


def _words(pg, ppg, x_max: float):
    """(rect, chữ, đậm, cỡ) của từng từ. Chữ in dọc lấy cả dòng từ PyMuPDF (đọc đúng chiều); chữ ngang
    tách từ bằng pdfplumber (PDF này không có ký tự cách: PyMuPDF dính chữ 'Thegainorloss')."""
    import pymupdf as fitz
    out = []
    for b in pg.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            if abs(ln["dir"][0]) > 0.5:
                continue
            r = fitz.Rect(ln["bbox"])
            text = "".join(sp["text"] for sp in ln["spans"]).strip()
            if text and r.x0 < x_max and r.y1 >= HEADER_Y:
                bold = any(sp["flags"] & 16 or "bold" in sp["font"].lower() for sp in ln["spans"])
                out.append((r, text, bold, ln["spans"][0]["size"]))
    rot = [w[0] for w in out]
    upright = ppg.filter(lambda o: o.get("object_type") != "char" or not _is_white(o.get("non_stroking_color")) and not any(
        r.contains(fitz.Point((o["x0"] + o["x1"]) / 2, (o["top"] + o["bottom"]) / 2)) for r in rot))
    for w in upright.extract_words(x_tolerance=1.5, extra_attrs=["fontname", "size"]):
        r = _rect(w["x0"], w["top"], w["x1"], w["bottom"])
        if r.x0 < x_max and r.y1 >= HEADER_Y:
            out.append((r, w["text"], "bold" in w["fontname"].lower(), w["size"]))
    return out


def cell_text(words) -> str:
    """Chữ của một ô: giữ in đậm (<b>), xuống dòng (<br>) trước gạch đầu dòng và trước dòng mới viết
    hoa trong khối căn trái (bút toán Dr/Cr, danh sách); dòng ngắt do tràn khung thì nối bằng dấu cách."""
    lines: list[list] = []
    for w in sorted(words, key=lambda w: (w[0].y0, w[0].x0)):
        if lines and abs(lines[-1][0] - w[0].y0) < 3:
            lines[-1][1].append(w)
        else:
            lines.append([w[0].y0, [w]])
    rendered = []
    for _, ws in lines:
        ws.sort(key=lambda w: w[0].x0)
        parts, bold = [], False
        for w in ws:
            t = html.escape(w[1])
            if w[2] and not bold:
                t = "<b>" + t
            if not w[2] and bold:
                parts[-1] += "</b>"
            bold = w[2]
            parts.append(t)
        if bold:
            parts[-1] += "</b>"
        rendered.append((ws[0][0].x0, " ".join(parts).replace("</b> <b>", " ")))
    left = len(rendered) > 1 and max(r[0] for r in rendered) - min(r[0] for r in rendered) < 3
    out = ""
    for i, (_x0, t) in enumerate(rendered):
        plain = re.sub(r"^(?:<b>|\()+", "", t)
        if i == 0:
            out = t
        elif plain.startswith(("•", "–", "-")) or (left and plain[:1].isupper()):
            out += "<br>" + t
        else:
            out += " " + t
    return out


def _move_badges(cells: list[dict]) -> None:
    """Số thứ tự trong hình tròn ("02") nằm ở mép dưới khung trên được gán nhầm vào khung trên
    (SBR p21: "01 What is the real issue? 02"). Số đứng cuối khung → chuyển sang đầu khung ngay dưới."""
    for c in cells:
        ws = sorted(c["words"], key=lambda w: (w[0].y0, w[0].x0))
        if len(ws) < 2 or not re.fullmatch(r"0?\d{1,2}", ws[-1][1]) or ws[-1][0].y0 < ws[-2][0].y1 - 1:
            continue
        badge = ws[-1]
        below = [o for o in cells if o is not c and o["rect"].y0 >= c["rect"].y1 - 15
                 and o["rect"].x0 < c["rect"].x1 and o["rect"].x1 > c["rect"].x0]
        if below:
            c["words"].remove(badge)
            min(below, key=lambda o: o["rect"].y0)["words"].append(
                (badge[0].__class__(badge[0].x0, -1e6, badge[0].x1, -1e6 + 1), badge[1], badge[2], badge[3]))


def _cluster(vals: list[float], tol: float) -> list[float]:
    vals = sorted(vals)
    groups = [[vals[0]]]
    for v in vals[1:]:
        if v - groups[-1][0] <= tol:  # so với mép đầu nhóm: không nối chuỗi 80→85→90→95 thành một mép
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def _nearest(edges: list[float], v: float) -> int:
    return min(range(len(edges)), key=lambda i: abs(edges[i] - v))


def _known(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _grid(cells: list[dict], tol_y: float, tol_x: float = 7) -> tuple[str | None, str, float]:
    xs = _cluster([v for c in cells for v in (c["rect"].x0, c["rect"].x1)], tol_x)
    ys = _cluster([v for c in cells for v in (c["rect"].y0, c["rect"].y1)], tol_y)
    grid: dict[tuple[int, int], dict] = {}
    for c in sorted(cells, key=lambda c: (c["rect"].y0, c["rect"].x0)):
        r = c["rect"]
        r0, r1, c0, c1 = _nearest(ys, r.y0), _nearest(ys, r.y1), _nearest(xs, r.x0), _nearest(xs, r.x1)
        nr, nc = len(ys) - 1, len(xs) - 1
        r0, c0 = min(r0, nr - 1), min(c0, nc - 1)
        r1, c1 = min(max(r1, r0 + 1), nr), min(max(c1, c0 + 1), nc)
        slots = [(i, j) for i in range(r0, r1) for j in range(c0, c1)]
        if any(s in grid for s in slots):
            if c.get("sym"):
                continue  # mũi tên/dấu đè lên ô: bỏ ký hiệu, giữ ô
            other = grid[next(s for s in slots if s in grid)]
            return None, f"hai ô chồng nhau: {c.get('text', '')[:30]!r} / {other.get('text', other.get('sym'))[:30]!r}", 0
        for s in slots:
            grid[s] = c
        c["span"] = (r0, r1, c0, c1)
    cells = [c for c in cells if "span" in c]
    nrows, ncols = len(ys) - 1, len(xs) - 1
    # cột/hàng "mỏng" không ô nào bắt đầu ở đó (mép khung lệch nhau vài pt): gộp vào cột/hàng trước
    keep_c = [j for j in range(ncols) if j == 0 or any(c["span"][2] == j for c in cells)]
    keep_r = [i for i in range(nrows) if i == 0 or any(c["span"][0] == i for c in cells)]
    cmap = {j: max(k for k, kj in enumerate(keep_c) if kj <= j) for j in range(ncols)}
    rmap = {i: max(k for k, ki in enumerate(keep_r) if ki <= i) for i in range(nrows)}
    grid = {}
    for c in cells:
        r0, r1, c0, c1 = c["span"]
        c["span"] = (rmap[r0], rmap[r1 - 1] + 1, cmap[c0], cmap[c1 - 1] + 1)
        for i in range(c["span"][0], c["span"][1]):
            for j in range(c["span"][2], c["span"][3]):
                grid[(i, j)] = c
    nrows, ncols = len(keep_r), len(keep_c)
    rows = []
    for i in range(nrows):
        tds = []
        for j in range(ncols):
            c = grid.get((i, j))
            if c is None:
                tds.append("<td></td>")
                continue
            r0, r1, c0, c1 = c["span"]
            if (i, j) != (r0, c0):
                continue
            attrs = (f' rowspan="{r1 - r0}"' if r1 - r0 > 1 else "") + (f' colspan="{c1 - c0}"' if c1 - c0 > 1 else "")
            tds.append(f"<td{attrs}>{c.get('sym') or c['text']}</td>")
        if any(td != "<td></td>" for td in tds):
            rows.append("<tr>" + "".join(tds) + "</tr>")
    covered = sum(1 for i in range(nrows) for j in range(ncols) if (i, j) in grid)
    fill = covered / max(1, nrows * ncols)
    return "<table>\n" + "\n".join(rows) + "\n</table>", f"{len(rows)}x{ncols}", fill


def clone_page(pg, ppg, known_text: str = "") -> dict:
    """Dựng bảng HTML cho phần sơ đồ của một trang. `known_text`: chữ của trang đã có ngoài hình
    (Markdown của MinerU) — khối chữ tự do quanh sơ đồ mà chưa có ở đó (vd dòng thời gian) được đưa vào
    bảng để không mất chữ. Trả về {"accepted", "html", "info", "reasons"}."""
    import pymupdf as fitz
    raw = ppg.extract_words()
    has_notes = any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in raw)
    x_max = NOTES_X if has_notes else pg.rect.width
    boxes, ops, arrows = _shapes(pg, x_max)
    res = {"accepted": False, "html": None, "info": "", "reasons": []}
    if len(boxes) < 2:
        res["reasons"].append("ít hơn 2 khung")
        return res
    region = fitz.Rect(boxes[0])
    for b in boxes[1:] + [o[0] for o in ops]:
        region |= b
    arrows = [a for a in arrows if region.contains(a[0])]

    def between(r):  # dấu "=" / "−" thật nằm giữa hai khung cùng hàng (không phải ô cửa sổ của hình vẽ)
        mid = (r.y0 + r.y1) / 2
        side = [b for b in boxes if b.y0 - 2 <= mid <= b.y1 + 2]
        return (any(0 <= r.x0 - b.x1 < 15 for b in side) and any(0 <= b.x0 - r.x1 < 15 for b in side))
    ops = [o for o in ops if between(o[0])]
    snapped = []
    for r, sym in ops:  # dấu nằm giữa hàng: lấy đúng chiều cao của khung bên trái để cùng một hàng lưới
        mid = (r.y0 + r.y1) / 2
        left = [b for b in boxes if b.y0 - 2 <= mid <= b.y1 + 2 and 0 <= r.x0 - b.x1 < 15]
        snapped.append((fitz.Rect(r.x0, left[0].y0, r.x1, left[0].y1) if left else r, sym))
    ops = snapped
    cells = [{"rect": b, "words": []} for b in boxes]
    free = []
    for w in _words(pg, ppg, x_max):
        c = fitz.Point((w[0].x0 + w[0].x1) / 2, (w[0].y0 + w[0].y1) / 2)
        inside = [cl for cl in cells if cl["rect"].contains(c)]
        if inside:
            min(inside, key=lambda cl: cl["rect"].get_area())["words"].append(w)
        else:
            free.append(w)
    cells = [c for c in cells if c["words"]]
    if sum(1 for c in cells if sum(1 for w in c["words"] if re.search(r"[A-Za-z]{2}", w[1])) >= 2) < 2:
        res["reasons"].append("ít hơn 2 khung có chữ")
        return res
    blocks: list[dict] = []
    for w in sorted(free, key=lambda w: (w[0].y0, w[0].x0)):
        for b in blocks:
            br = b["rect"]
            if (w[0].y0 - br.y1 < 0.9 * w[3] and w[0].x0 < br.x1 + 2 * w[3] and w[0].x1 > br.x0 - 2 * w[3]
                    and w[0].y0 >= br.y0 - 2):
                b["words"].append(w)
                b["rect"] |= w[0]
                break
        else:
            blocks.append({"rect": fitz.Rect(w[0]), "words": [w]})
    known = _known(known_text)
    in_region, extra = [], []
    for b in blocks:
        b["text"] = cell_text(b["words"])
        center = fitz.Point((b["rect"].x0 + b["rect"].x1) / 2, (b["rect"].y0 + b["rect"].y1) / 2)
        if region.contains(center):
            in_region.append(b)
        elif _known(re.sub(r"<[^>]+>", "", b["text"])) not in known:
            extra.append(b)  # chữ quanh sơ đồ chưa có trong trang (MinerU coi là ảnh) → đưa vào bảng
    _move_badges(cells)
    for c in cells:
        c["text"] = cell_text(c["words"])
    if len(in_region) > MAX_FREE_IN_REGION:
        res["reasons"].append(f"{len(in_region)} khối chữ ngoài khung trong vùng sơ đồ (sơ đồ tự do)")
        return res
    all_cells = cells + in_region + extra + [{"rect": r, "sym": s} for r, s in ops + arrows]
    for tol in (7, 4, 2):
        table, shape, fill = _grid([dict(c) for c in all_cells], tol)
        if table:
            break
        res["reasons"].append(shape)
    if not table:
        return res
    res.update(html=table, info=f"{shape}, {len(cells)} khung, phủ {fill:.0%}")
    # Mọi chữ trên trang (trừ đầu trang / cột ghi chú) phải có trong Markdown của trang hoặc trong bảng;
    # thiếu → có khung không nhận ra (vd khung bo tròn vẽ bằng đường cong, SBR p28) → từ chối.
    have = _known(re.sub(r"<[^>]+>", " ", table)) + _known(known_text)
    page_words = {_known(w[1]) for w in _words(pg, ppg, x_max)} - {""}
    lost = sorted(w for w in page_words if len(w) >= 3 and w not in have)
    if lost and len(lost) > 0.03 * len(page_words):
        res["reasons"].append(f"mất {len(lost)} từ của trang, vd: {', '.join(lost[:8])}")
        return res
    if fill < MIN_FILL:
        res["reasons"].append(f"lưới thưa ({fill:.0%} ô có nội dung)")
        return res
    res["accepted"], res["reasons"] = True, []
    return res


# ---------------------------------------------------------------------------------------------------
# Sơ đồ tự do (vòng tròn, kim tự tháp, mũi tên cong…): clone thành SVG đúng tỉ lệ. Hình vẽ giữ nguyên
# đường nét nhưng đổi sang thang xám (nền trắng, đọc được ở giao diện tối), chữ là chữ thật của PDF
# (<text>, giữ in đậm), xếp theo khối đọc từ trên xuống, trái sang phải.

def _gray(c, light: bool = True) -> str:
    lum = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    v = int(255 * (0.55 + 0.45 * lum)) if light else int(255 * lum * 0.7)
    return f"#{v:02x}{v:02x}{v:02x}"


def _path_d(items) -> str:
    d, cur = [], None
    for it in items:
        k = it[0]
        if k in ("l", "c"):
            p, q = it[1], it[-1]
            if cur is None or abs(cur.x - p.x) > .01 or abs(cur.y - p.y) > .01:
                d.append(f"M{p.x:.0f} {p.y:.0f}")
            if k == "l":
                d.append(f"L{q.x:.0f} {q.y:.0f}")
            else:
                c1, c2 = it[2], it[3]
                d.append(f"C{c1.x:.0f} {c1.y:.0f} {c2.x:.0f} {c2.y:.0f} {q.x:.0f} {q.y:.0f}")
            cur = q
        elif k == "re":
            r = it[1]
            n = 1 if min(r.width, r.height) < 1.5 else 0  # đường kẻ là khung mảnh: làm tròn số nguyên thì mất nét
            d.append(f"M{r.x0:.{n}f} {r.y0:.{n}f}H{r.x1:.{n}f}V{r.y1:.{n}f}H{r.x0:.{n}f}Z")
            cur = None
        elif k == "qu":
            q = it[1]
            d.append(f"M{q.ul.x:.0f} {q.ul.y:.0f}L{q.ur.x:.0f} {q.ur.y:.0f}L{q.lr.x:.0f} {q.lr.y:.0f}"
                     f"L{q.ll.x:.0f} {q.ll.y:.0f}Z")
            cur = None
    return "".join(d)


def _rotated_lines(pg, x_max: float) -> list[dict]:
    """Dòng chữ in xoay (vd. nhãn dọc "Initial cost of PPE"): lấy cả dòng từ PyMuPDF để đọc đúng chiều."""
    import math

    import pymupdf as fitz
    out = []
    for b in pg.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            dx, dy = ln["dir"]
            if abs(dx) > 0.5:
                continue
            r = fitz.Rect(ln["bbox"])
            text = "".join(sp["text"] for sp in ln["spans"]).strip()
            if not text or r.x0 >= x_max or r.y1 < HEADER_Y or ln["spans"][0]["color"] == 0xFFFFFF:
                continue
            ox, oy = ln["spans"][0]["origin"]
            out.append({"rect": r, "text": text, "x": ox, "y": oy, "angle": math.degrees(math.atan2(dy, dx)),
                        "size": ln["spans"][0]["size"],
                        "bold": any(sp["flags"] & 16 or "bold" in sp["font"].lower() for sp in ln["spans"])})
    return out


def _text_blocks(ppg, x_max: float) -> list[list[dict]]:
    # Ký tự in xoay (ma trận không nằm ngang) bỏ ở đây — đã lấy cả dòng từ PyMuPDF. Không dựa vào cờ
    # `upright` của pdfplumber: với PDF này nó vẫn là True cho chữ xoay 90° (sai số -4e-08 trong ma trận).
    src = ppg.filter(lambda o: o.get("object_type") != "char" or (
        abs((o.get("matrix") or (1, 0))[0]) >= abs((o.get("matrix") or (1, 0))[1])
        and not _is_white(o.get("non_stroking_color"))))
    words = [w for w in src.extract_words(x_tolerance=1.5, extra_attrs=["fontname", "size"])
             if w["x0"] < x_max and w["top"] >= HEADER_Y]
    lines: list[dict] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        for ln in lines:
            if abs(ln["top"] - w["top"]) < 2 and 0 <= w["x0"] - ln["x1"] < 1.2 * w["size"]:
                ln["words"].append(w)
                ln["x1"] = w["x1"]
                break
        else:
            lines.append({"top": w["top"], "x0": w["x0"], "x1": w["x1"], "bottom": w["bottom"], "words": [w],
                          "size": w["size"]})
    blocks: list[list[dict]] = []
    for ln in sorted(lines, key=lambda ln: (ln["top"], ln["x0"])):
        for b in blocks:
            last = b[-1]
            if (0 <= ln["top"] - last["bottom"] < 0.8 * ln["size"] and ln["x0"] < last["x1"] + 5
                    and ln["x1"] > last["x0"] - 5):
                b.append(ln)
                break
        else:
            blocks.append([ln])
    blocks.sort(key=lambda b: (round(b[0]["top"] / 8), b[0]["x0"]))
    return blocks


def _reading_order(items: list) -> list:
    """Xếp (rect, …) theo thứ tự đọc: theo hàng (khối có tâm nằm trong khoảng dọc của khối mở hàng thì cùng
    hàng), trong hàng từ trái sang phải. Nhãn ô và lời giải thích 2 dòng bên cạnh (p869 "1 Operating" ↔
    "Comprises all…") bắt đầu lệch nhau vài điểm nên xếp theo toạ độ đỉnh sẽ đọc lời giải thích trước."""
    rows: list[list] = []
    for it in sorted(items, key=lambda t: (t[0].y0, t[0].x0)):
        mid = (it[0].y0 + it[0].y1) / 2
        for row in rows:
            seed = row[0][0]
            if seed.y0 <= mid <= seed.y1 or it[0].y0 <= (seed.y0 + seed.y1) / 2 <= it[0].y1:
                row.append(it)
                break
        else:
            rows.append([it])
    return [it for row in rows for it in sorted(row, key=lambda t: (round(t[0].x0 / 20), t[0].y0))]


def svg_clone_page(pg, ppg, known_text: str = "", book_headings: set[str] | None = None,
                   lost_rect=None, rebuilt: bool = False) -> dict:
    """SVG đúng tỉ lệ cho phần sơ đồ của trang. Vùng sơ đồ = các nét vẽ (trừ đầu trang, thanh tiêu đề mục,
    cột ghi chú) + khối chữ nằm trong/sát vùng đó + khối chữ chưa có trong Markdown của trang.
    `lost_rect`: vùng chữ engine bỏ sót (bảng không kẻ khung, p571) — dùng làm vùng sơ đồ dù ít nét vẽ.
    `rebuilt`: trang dựng lại bảng engine đọc hỏng — không kéo tên chương/mục ở đầu slide vào hình."""
    import pymupdf as fitz
    raw = ppg.extract_words()
    has_notes = any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in raw)
    x_max = NOTES_X if has_notes else pg.rect.width
    res = {"accepted": False, "html": None, "info": "", "reasons": []}
    drawings = []
    bars = []
    for dr in pg.get_drawings():
        r = dr["rect"]
        if r.width > 0.9 * pg.rect.width and r.height > 0.9 * pg.rect.height:
            continue
        if r.x0 >= x_max - 1 or r.y1 < HEADER_Y:
            continue
        if r.y0 < 85 and r.height < 20 and r.width > 200:  # thanh tiêu đề mục (khung sơ đồ hẹp hơn, p225)
            bars.append(fitz.Rect(r))
            continue
        drawings.append(dr)
    drawings = [dr for dr in drawings if not any(b.y0 - 1 <= (dr["rect"].y0 + dr["rect"].y1) / 2 <= b.y1 + 1
                                                 for b in bars)]
    if len(drawings) < 3 and lost_rect is None:
        res["reasons"].append("ít nét vẽ")
        return res
    region = fitz.Rect(lost_rect) if lost_rect is not None else fitz.Rect(drawings[0]["rect"])
    for dr in drawings[0 if lost_rect is not None else 1:]:
        if lost_rect is None or dr["rect"].intersects(region):
            region |= dr["rect"]
    known = _known(known_text)
    rotated = [r for r in _rotated_lines(pg, x_max)
               if (r["rect"].intersects(region + (-6, -6, 6, 6)) or _known(r["text"]) not in known)
               and not any(r["rect"].intersects(x) for x in bars)]
    # Tiêu đề Markdown của trang (so nguyên văn, không so phần đuôi: nhãn ô "Investment property" p181 trùng
    # đuôi tiêu đề "2. IAS 40 – Investment property" nhưng là chữ của sơ đồ). Dạng bỏ số mục ("2.4 Transfer…"
    # → "transfer…") chỉ tính khi ngay bên trái cùng hàng có ô ghi đúng số đó ("1.2 ▸ Scope", "3 ▸ Financing
    # category"); không thì là nhãn ô trùng tên mục ("Control" p461, "1 ▸ Operating" dưới "1 7 Operating" p869).
    headings: set[str] = set()
    bare_headings: dict[str, set[str]] = {}
    num = re.compile(r"^(\d+(?:\.\d+)*|[IVXL]+)\.?\s+|^(\d+(?:\.\d+)*|[IVXL]+)\.(?=\S)")
    for ln in known_text.split("\n"):
        if ln.lstrip().startswith("#"):
            title = re.sub(r"^#+\s*", "", ln.strip())
            if num.match(title) or re.match(r"(?i)example\b", title):  # tiêu đề không số ("What are the requirements…?" p1058) là chữ ô sơ đồ:
                headings.add(_known(title))  # giữ trong SVG, bản Markdown bị bỏ ở bước render
            while (m := num.match(title)):  # "3.2 3.2.2. Professional…" (p16): mỗi dạng còn số đều là tiêu đề
                title = title[m.end():]
                if num.match(title):
                    headings.add(_known(title))
                bare_headings.setdefault(_known(title), set()).add(m.group(1) or m.group(2))
    headings.discard("")
    bare_headings.pop("", None)
    lrect = lambda ln: fitz.Rect(ln["x0"], ln["top"], ln["x1"], ln["bottom"])  # noqa: E731
    line_text = lambda ln: " ".join(w["text"] for w in ln["words"])  # noqa: E731
    cands, keep = [], []
    all_blocks = _text_blocks(ppg, x_max)
    badges = [(b[0], m.group(1)) for b in all_blocks
              if len(b) == 1 and (m := re.fullmatch(r"(\d+(?:\.\d+)*|[IVXL]+)\.?", line_text(b[0])))]
    # Ô số xếp thành cột (danh sách 1…5 của sơ đồ p869) không phải số mục.
    badges = [(n, no) for n, no in badges if sum(abs(n2["x0"] - n["x0"]) < 4 for n2, _ in badges) < 3]
    for b in all_blocks:
        br = fitz.Rect(min(ln["x0"] for ln in b), b[0]["top"], max(ln["x1"] for ln in b), b[-1]["bottom"])
        text = " ".join(w["text"] for ln in b for w in ln["words"])
        if any(br.intersects(x) for x in bars):
            # Tiêu đề mục trên thanh: chỉ giữ dòng engine bỏ sót (p964 "2.1 Reclassification adjustments"); xét
            # từng dòng vì tên chương 2 dòng có thể dính vào khối của thanh ngay dưới (p103 "OF REVENUE").
            for ln in b:
                k = _known(line_text(ln))
                in_heads = any(h.endswith(k) for h in book_headings or ()) if len(k) >= 6 else k in (book_headings or ())
                if k not in known and not in_heads:
                    cands.append((lrect(ln), [ln]))
                    keep.append(True)
            continue
        key = _known(text)
        if rebuilt and br.y1 <= TITLE_Y and any(key in h for h in book_headings or ()):
            continue
        if key and (key in headings or any(
                no in bare_headings.get(key, ()) and abs(n["top"] - b[0]["top"]) < 6 and 0 <= b[0]["x0"] - n["x1"] < 80
                for n, no in badges)):
            # tiêu đề nằm sát sơ đồ ("2.3.1. Significant…", "3.2.2.Professional…") đã là heading Markdown
            continue
        cands.append((br, b))
        keep.append(br.intersects(region + (-6, -6, 6, 6)) or _known(text) not in known)
    # Chữ đặt ngay cạnh sơ đồ, trong cùng dải dọc (3 yêu cầu bên phải vòng tròn, p163) là một phần của sơ đồ.
    grown = True
    while grown:
        grown = False
        for i, (br, _) in enumerate(cands):
            mid = (br.y0 + br.y1) / 2
            gap = max(br.x0 - region.x1, region.x0 - br.x1)
            if not keep[i] and region.y0 <= mid <= region.y1 and gap < 15:
                keep[i] = grown = True
                region |= br
    # Dòng căn đều hai bên có khoảng trống rộng giữa các từ nên bị tách thành mảnh riêng ("out ⎵ insurance
    # policies"); mảnh nằm cùng hàng, sát một khối đã giữ thì cũng giữ, không thì mất chữ giữa câu (p705).
    changed = True
    while changed:
        changed = False
        for i, (_, b) in enumerate(cands):
            if keep[i]:
                continue
            for j, (_, b2) in enumerate(cands):
                if keep[j] and any(abs(ln["top"] - ln2["top"]) < 1.5 and min(abs(ln["x0"] - ln2["x1"]), abs(ln2["x0"] - ln["x1"]))
                                   < 3 * ln["size"] for ln in b for ln2 in b2):
                    keep[i] = changed = True
                    break
    blocks = [c for c, k in zip(cands, keep) if k]
    if sum(len(b[1]) for b in blocks) < 2:
        res["reasons"].append("sơ đồ gần như không có chữ (chữ nằm trong ảnh)")
        return res
    for br, _ in blocks:
        region |= br
    for r in rotated:
        region |= r["rect"]
    shapes = []
    for dr in drawings:
        # đường kẻ ngang/dọc có bề dày 0 → rect "rỗng", intersects() luôn False: nới ra để giữ gạch chân cột số, chữ T
        if not (dr["rect"] + (-0.5, -0.5, 0.5, 0.5)).intersects(region):
            continue
        if dr["rect"].is_empty and _is_white(dr.get("color")):  # vạch trắng ngăn các ô màu (p1343): nền đã trắng
            continue
        d = _path_d(dr["items"])
        if not d:
            continue
        fill = _gray(dr["fill"]) if dr.get("fill") else "none"
        stroke = _gray(dr["color"], light=False) if dr.get("color") else "none"
        dash = ' stroke-dasharray="3 2"' if dr.get("dashes") not in (None, "", "[] 0", "[] 0.0") else ""
        sw = f' stroke="{stroke}" stroke-width="{dr.get("width") or 0.8:.1f}"{dash}' if stroke != "none" else ""
        shapes.append(f'<path d="{d}" fill="{fill}"{sw}/>')
    texts = []  # (thứ tự đọc, svg): trên xuống, trái sang phải — AI đọc chữ theo thứ tự này
    for br, b in blocks:
        g = []
        for ln in b:
            parts = []
            for w in ln["words"]:
                t = html.escape(w["text"])
                parts.append(f'<tspan font-weight="bold">{t}</tspan>' if "bold" in w["fontname"].lower() else t)
            line = " ".join(parts).replace('</tspan> <tspan font-weight="bold">', " ")
            # textLength = bề rộng dòng trong PDF: font máy người đọc (Arial…) rộng/hẹp hơn font gốc nên
            # không ép thì chữ tràn khỏi khung hoặc bị cắt ở mép hình (p163 "which i…").
            x0 = round(ln["x0"])
            g.append(f'<text x="{x0}" y="{ln["bottom"] - 0.2 * ln["size"]:.0f}" font-size="{ln["size"]:.1f}" '
                     f'textLength="{ln["x1"] - x0:.0f}" lengthAdjust="spacing">{line}</text>')
        texts.append((br, "<g>" + "".join(g) + "</g>"))
    for r in rotated:
        bold = ' font-weight="bold"' if r["bold"] else ""
        texts.append((r["rect"],
                      f'<text x="{r["x"]:.1f}" y="{r["y"]:.1f}" font-size="{r["size"]:.1f}"{bold} '
                      f'textLength="{max(r["rect"].width, r["rect"].height):.0f}" lengthAdjust="spacing" '
                      f'transform="rotate({r["angle"]:.0f} {r["x"]:.1f} {r["y"]:.1f})">{html.escape(r["text"])}</text>'))
    texts = [t for _, t in _reading_order(texts)]
    pad = 4
    vb = f"{region.x0 - pad:.0f} {region.y0 - pad:.0f} {region.width + 2 * pad:.0f} {region.height + 2 * pad:.0f}"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="100%" style="background:#fff;'
           f'max-width:{(region.width + 2 * pad) * 2.6:.0f}px" font-family="Arial, Helvetica, sans-serif">'
           + "".join(shapes) + '<g fill="#111">' + "".join(texts) + "</g></svg>")
    res.update(accepted=True, html=svg, info=f"SVG {len(drawings)} nét, {len(blocks)} khối chữ, {len(svg)} ký tự")
    # Chữ trang nằm ngoài SVG: bước render giữ các dòng này dù SVG có cùng chữ (p178 "• Cost model" trên sơ đồ).
    res["outside"] = [line_text(ln) for (_, b), k in zip(cands, keep) if not k for ln in b]
    return res


def side_by_side_rows(pg, ppg) -> tuple[int, int]:
    """(số hàng có ≥2 khối chữ đặt cạnh nhau, số nét vẽ) trong phần nội dung trang.

    Sơ đồ vẽ bằng nét vector (không phải ảnh) thì engine không cắt thành hình nên không qua bước phân loại.
    Dấu hiệu chắc nhất là các ô chữ đứng cạnh nhau trên nhiều hàng (Có/Không p141, "A ≫ B" p181, nhãn ↔ lời
    giải thích p869): trải thành đoạn văn thì mất cặp nào đi với cặp nào. Danh sách ô số xếp dọc (p258) hay
    một hàng biểu tượng (p77) đọc tuần tự vẫn đúng nên không tính."""
    raw = ppg.extract_words()
    has_notes = any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in raw)
    x_max = NOTES_X if has_notes else pg.rect.width
    n_draw = sum(1 for dr in pg.get_drawings()
                 if dr["rect"].y1 >= 90 and dr["rect"].x0 < x_max - 1
                 and not (dr["rect"].width > 0.9 * pg.rect.width and dr["rect"].height > 0.9 * pg.rect.height))
    boxes = []
    for b in _text_blocks(ppg, x_max):
        if b[0]["top"] < 88:  # đầu trang + thanh tiêu đề mục
            continue
        if not re.search(r"[A-Za-z]{2,}", " ".join(w["text"] for ln in b for w in ln["words"])):
            continue  # ô chỉ có số/ký hiệu (số thứ tự, "≫")
        boxes.append((min(ln["x0"] for ln in b), b[0]["top"], max(ln["x1"] for ln in b), b[-1]["bottom"]))
    keys = set()
    for a in boxes:
        for c in boxes:
            if a[2] + 8 < c[0]:
                overlap = min(a[3], c[3]) - max(a[1], c[1])
                if overlap > 0.5 * min(a[3] - a[1], c[3] - c[1]):
                    keys.add(round(max(a[1], c[1]) / 6))
    rows, last = 0, -9
    for k in sorted(keys):
        if k - last > 2:
            rows += 1
        last = k
    return rows, n_draw


def vector_diagram_pages(doc, pl, bodies: dict[int, str], skip: set[int], min_rows: int = 2) -> list[int]:
    """Trang (từ 0) có sơ đồ vẽ bằng nét vector mà bước hình không bắt được. Bỏ trang engine đã ra bảng
    (bảng Markdown/HTML giữ được hàng-cột) và trang đã là ứng viên clone."""
    out = []
    for i in range(len(doc)):
        body = bodies.get(i, "")
        if i in skip or "<table" in body or re.search(r"^\|.*\|$", body, re.M):
            continue
        rows, n_draw = side_by_side_rows(doc[i], pl.pages[i])
        pl.pages[i].flush_cache()
        if rows >= min_rows and n_draw >= 3:
            out.append(i)
    return out


def layout_dir(work_dir: Path) -> Path:
    return work_dir / "layout"


def load_layouts(work_dir: Path) -> dict[int, dict]:
    d = layout_dir(work_dir)
    out = {}
    if d.exists():
        for p in d.glob("*.json"):
            if p.stem.isdigit():  # bỏ tệp phụ (lost_tables.json)
                out[int(p.stem)] = json.loads(p.read_text(encoding="utf-8"))
    return out


def good_layouts(work_dir: Path) -> dict[int, dict]:
    return {i: r for i, r in load_layouts(work_dir).items() if r.get("status") == "converted" and r.get("html")}


_LOST_NUM = re.compile(r"\d[\d,.]*\d")


def lost_number_rects(doc, pl, bodies: dict[int, str], skip: set[int], min_lost: int = 4,
                      stripped: dict[int, str] | None = None) -> dict[int, list]:
    """Trang mà engine bỏ sót số liệu (bảng không kẻ khung MinerU không nhận, p571): ≥`min_lost` số (≥3 chữ số,
    không phải năm) của PDF và ≥30% số của trang không có trong chữ engine. Trả về vùng [x0, y0, x1, y1]
    bao các số bị sót (mở rộng hết bề ngang nội dung và lên 30pt để lấy nhãn hàng, tiêu đề cột)."""
    out = {}
    for idx in range(len(doc)):
        if idx in skip or idx not in bodies:
            continue
        nums = [n for n in _LOST_NUM.findall(doc[idx].get_text()) if len(re.sub(r"\D", "", n)) >= 3
                and not re.fullmatch(r"(19|20)\d\d", n)]
        have = set(_LOST_NUM.findall(bodies[idx]))
        ppage = pl.pages[idx]
        ws = []
        if sum(n not in have for n in nums) >= max(min_lost, 0.3 * len(nums)):
            ws = [w for w in ppage.extract_words() if w["top"] > HEADER_Y + 20 and (m := _LOST_NUM.search(w["text"]))
                  and m.group() not in have and len(re.sub(r"\D", "", m.group())) >= 3]
        if len(ws) >= min_lost:
            x1 = NOTES_X if any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in ppage.extract_words()) \
                else doc[idx].rect.width
            out[idx] = [0, min(w["top"] for w in ws) - 30, x1, max(w["bottom"] for w in ws) + 2]
        elif (rect := _lost_label_rect(doc[idx], ppage, bodies[idx])) is not None:
            out[idx] = rect
        elif (rect := _broken_table_rect(doc[idx], ppage, bodies[idx], (stripped or {}).get(idx, ""))) is not None:
            out[idx] = rect
        pl.pages[idx].flush_cache()
    return out


def _lost_label_rect(page, ppage, body: str, min_lost: int = 2) -> list | None:
    """Bảng của engine có đủ số nhưng mất cột nhãn hàng (p1002: hàng "Other net assets", "Share capital" chỉ còn số):
    hàng PDF gồm nhãn chữ ngắn cách xa ≥2 số, mà nhãn không có ở đâu trong chữ engine của trang. ≥`min_lost` hàng và ≥30% số hàng
    như vậy → vùng [x0, y0, x1, y1] bao các hàng (dựng lại bằng SVG như bảng bị sót)."""
    if "<table" not in body:
        return None
    text = _norm_text(body)
    rows: dict[int, list] = {}
    for w in ppage.extract_words():
        if w["top"] > HEADER_Y + 20 and w["x1"] < NOTES_X + 2:
            rows.setdefault(round(w["top"] / 3), []).append(w)
    labelled, lost = [], []
    for ws in rows.values():
        ws.sort(key=lambda w: w["x0"])
        k = next((i for i, w in enumerate(ws) if re.fullmatch(r"[($]?-?\d[\d,.]*\)?%?|-", w["text"])), len(ws))
        label = " ".join(w["text"] for w in ws[:k])
        # nhãn hàng bảng: ngắn, cách xa cột số đầu tiên (câu văn có số thì số nằm sát chữ)
        if k == 0 or k > 6 or len(ws) - k < 2 or not re.search(r"[A-Za-z]{3}", label) or ws[k]["x0"] - ws[k - 1]["x1"] < 20:
            continue
        labelled.append(ws)
        if _norm_text(re.sub(r"\(.*", "", label)) not in text:
            lost.append(ws)
    if len(lost) < max(min_lost, 0.3 * len(labelled)):
        return None
    x1 = NOTES_X if any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in ppage.extract_words()) \
        else page.rect.width
    return [0, min(w["top"] for ws in labelled for w in ws) - 30, x1, max(w["bottom"] for ws in labelled for w in ws) + 2]


_VALUE = re.compile(r"[($€£]*-?\d[\d,.·]*\)?%?|-|\(?[Xx]\)?")


def _label_rows(words: list[dict]) -> list[tuple[str, list[dict], list[dict]]]:
    """Hàng bảng số liệu trong lớp chữ PDF: (nhãn, các từ của hàng, các từ từ cột số đầu tiên trở đi). Nhãn là chữ ngắn
    cách cột số ≥20pt (câu văn có số thì số nằm sát chữ)."""
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        row = next((r for r in reversed(rows[-4:]) if abs(r[0]["top"] - w["top"]) < 2.5), None)
        if row is None:
            rows.append([w])
        else:
            row.append(w)
    out = []
    for ws in rows:
        ws.sort(key=lambda w: w["x0"])
        k = next((i for i, w in enumerate(ws) if _VALUE.fullmatch(w["text"])), len(ws))
        label = " ".join(w["text"] for w in ws[:k])
        if 0 < k <= 8 and k < len(ws) and re.search(r"[A-Za-z]{3}", label) and ws[k]["x0"] - ws[k - 1]["x1"] >= 20:
            out.append((label, ws, ws[k:]))
    return out


def _broken_table_rect(page, ppage, body: str, stripped: str = "") -> list | None:
    """Bảng số liệu engine đọc hỏng, đối chiếu với lớp chữ PDF. Một trong các dấu hiệu (đếm trên cả sách SBR, soát ảnh):
    - ≥2 (và ≥30%) hàng có nhãn bị mất số — so số chứ không so nhãn (p1044 "(10)", "7", "(3)");
    - một ô bảng chứa nhãn của ≥2 hàng, nên số lệch hàng (p1146, p880);
    - ≥3 (và ≥6%) từ của trang không có trong chữ engine (p1049 mất hai cột);
    - ≥2 từ của bảng không có trong PDF, tức OCR đọc sai (p1191 "iivestient inf Assuclate"). Quá nhiều từ như vậy thì
      bảng là ảnh, lớp chữ không có nội dung để dựng lại (p850).
    `stripped`: tiêu đề lặp đã bị bỏ khỏi chữ trang (không tính là mất). Trả vùng dựng lại bằng SVG: [x0, y0, x1, y1] bao các hàng có nhãn, [] nếu không có hàng nhãn (lấy theo nét vẽ)."""
    # chữ đậm in chồng hai lần (p1181 "MMaajjoorr") chỉ tính một
    words = ppage.dedupe_chars().extract_words(x_tolerance=1.5)
    x1 = NOTES_X if any(w["text"].lower() == "notes" and w["x0"] > NOTES_X for w in words) else page.rect.width
    words = [w for w in words if w["x0"] < x1 and w["top"] > HEADER_Y + 20]
    if not words:
        return None
    rows = _label_rows(words)
    plain = html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", body))
    have = set(re.findall(r"\d+(?:[.,]\d+)*", plain))
    numeric = [ws for _, ws, vals in rows if any(re.search(r"\d", w["text"]) for w in vals)]
    no_number = [ws for _, ws, vals in rows
                 if any(n not in have for w in vals for n in re.findall(r"\d+(?:[.,]\d+)*", w["text"]))]
    broken = len(no_number) >= max(2, 0.3 * len(numeric))
    tables = " ".join(re.findall(r"<table.*?</table>", body, re.S))
    if not broken and tables:
        labels = {_norm_text(label) for label, _, _ in rows}
        for cell in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tables, re.S):
            c = _norm_text(html.unescape(re.sub(r"<[^>]+>", " ", cell)))
            found = [x for x in labels if len(x) > 4 and x in c]
            found = [x for x in found if not any(x != y and x in y for y in found)]
            if len(found) >= 2 and sum(map(len, found)) >= 0.6 * len(c):  # ô dài chứa mẩu nhãn hai dòng (p877) thì không
                broken = True
                break
    if not broken and tables:
        text = _norm_text(plain) + _norm_text(stripped)
        page_words = [w for w in words if w["top"] > 80 and len(_norm_text(w["text"])) >= 4
                      and re.search(r"[A-Za-z]", w["text"])]
        missing = sum(_norm_text(w["text"]) not in text for w in page_words)
        broken = missing >= max(3, 0.06 * len(page_words))
    if not broken and tables:
        page_text = _norm_text("".join(w["text"] for w in words))
        cell_words = re.findall(r"[A-Za-z]{4,}", html.unescape(re.sub(r"<[^>]+>", " ", tables)))
        odd = [w for w in cell_words if w.lower() not in page_text]
        broken = 2 <= len(odd) <= 0.2 * len(cell_words)
    if not broken:
        return None
    if len(rows) < 2:
        return []
    ws = [w for _, r, _ in rows for w in r]
    return [0, min(w["top"] for w in ws) - 30, x1, max(w["bottom"] for w in ws) + 6]  # +6: gạch chân dòng cuối


def raster_data_figure(res, page_text: str, min_numbers: int = 3) -> bool:
    """Biểu đồ/bảng là ảnh nằm trong slide: ≥`min_numbers` số trong nội dung đã chuyển không có ở lớp chữ PDF. Bản clone
    (chỉ có nét và chữ PDF) không chứa số liệu đó nên không được thay chỗ hình (p1306: chỉ còn khung "Exhibit 7").
    Chỉ xét chữ trong ô bảng, không xét thuộc tính HTML hay cú pháp Mermaid."""
    from .types import CHART, CONVERTED, TABLE

    if res.status != CONVERTED or res.kind not in (CHART, TABLE):
        return False
    cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", res.output, re.S)
    num = r"\d+(?:[.,]\d+)*"
    have = set(re.findall(num, page_text))
    return len({n for c in cells for n in re.findall(num, re.sub(r"<[^>]+>", " ", c))} - have) >= min_numbers


def _norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def page_bodies(raw: str) -> dict[int, str]:
    from ..engines.base import PAGE_MARK_RE

    parts = re.split(PAGE_MARK_RE, raw)  # [trước trang đầu, số, nội dung, số, nội dung, ...]
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def scan_layouts(cfg: dict, output_dir: Path, work_dir: Path, done: dict[int, dict]) -> set[int]:
    """Trang ảnh (scan): dò sơ đồ trên ảnh và clone thành SVG (OpenCV + chữ OCR, xem cvclone.py).
    Dùng lại dòng OCR của bước vá dòng (`_work/ocr_lines.json`); chữ được thay bằng chữ MinerU cùng vị trí.
    Trả tập trang ảnh (các trang này không qua clone vector)."""
    from ..ocrfill import PageOCR, bigrams, snap_to_text, table_from_lines, unglue_words
    from .cvclone import clone_scan_page
    from .slides import render_page_image

    listed = work_dir / "ocr_pages.json"
    pages = set(json.loads(listed.read_text(encoding="utf-8"))) if listed.exists() else set()
    lcfg = cfg.get("layout", {})
    if not pages or not lcfg.get("scan", True):
        return pages
    raw_path = work_dir / "book_raw.md"
    raw = raw_path.read_text(encoding="utf-8") if raw_path.exists() else ""
    bodies = page_bodies(raw)
    cache_path = work_dir / "ocr_lines.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    src = work_dir / "scan_clean.pdf"
    src = src if src.exists() else Path(cfg["input_pdf"])
    todo = sorted(p for p in pages if (p not in done or lcfg.get("redo")) and "<table" not in bodies.get(p, "<table"))
    if not todo:
        return pages
    try:
        ocr = PageOCR(src, int(cfg.get("ocr_fill", {}).get("dpi", 200)))
    except Exception as e:  # noqa: BLE001
        print(f"Bỏ qua clone sơ đồ trang ảnh: {e}", flush=True)
        return pages
    pairs = bigrams(raw)
    ldir = layout_dir(work_dir)
    ldir.mkdir(parents=True, exist_ok=True)
    ok = 0
    for idx in todo:
        try:
            img = ocr.image(idx)
            lines = cache.get(str(idx)) or ocr.lines(idx, img)
            for ln in lines:
                ln["text"] = unglue_words(ln["text"], pairs)
            snap_to_text(lines, bodies.get(idx, ""))
            lines = lines + ocr.badge_digits(img, lines)
            heads = {re.sub(r"[^a-z0-9]", "", h.lower()) for h in re.findall(r"(?m)^#+\s*(.+)$", bodies.get(idx, ""))}
            r = clone_scan_page(img, lines, int(lcfg.get("scan_min_boxes", 3)), heads)
            kind = "svg"
            if r is None and (table := table_from_lines(lines)):
                r, kind = {"html": table, "region": "bảng"}, "table"
        except Exception as exc:  # noqa: BLE001 - lỗi một trang không dừng cả sách
            r, err = None, repr(exc)
        else:
            err = None
        if r is None:
            if err:
                print(f"Trang {idx + 1}: lỗi clone sơ đồ ảnh {err}", flush=True)
            continue
        rec = {"status": "converted", "html": r["html"], "kind": kind, "info": f"vùng {r['region']}",
               "reasons": [], "source": "scan"}
        rel = f"assets/slide_p{idx + 1:04d}.jpg"
        if not (output_dir / rel).exists():
            render_page_image(src, idx, output_dir / rel, float(lcfg.get("scale", 1.5)))
        rec["image"] = rel
        (ldir / f"{idx}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        done[idx] = rec
        ok += 1
    print(f"Sơ đồ trên trang ảnh: clone {ok}/{len(todo)} trang", flush=True)
    return pages


def process_layouts(cfg: dict, figures, results, output_dir: Path, work_dir: Path) -> dict[int, dict]:
    """Chạy clone bố cục (CPU) cho mọi trang có sơ đồ/bảng/biểu đồ; lưu `_work/layout/<trang từ 0>.json`."""
    from .slides import SLIDE_KINDS, render_page_image, slide_pages
    from .types import TABLE

    lcfg = cfg.get("layout", {})
    done = load_layouts(work_dir)
    if not lcfg.get("enabled", True) or not cfg.get("input_pdf"):
        return done
    scanned = scan_layouts(cfg, output_dir, work_dir, done)
    try:
        import pdfplumber
        import pymupdf
    except ImportError as exc:  # noqa: F841
        print("Bỏ qua clone bố cục: thiếu pymupdf/pdfplumber (pip install pymupdf pdfplumber)", flush=True)
        return done
    kinds = set(cfg.get("slides", {}).get("kinds") or SLIDE_KINDS)
    pages = [p for p in slide_pages(figures, results, kinds) if p not in scanned]
    page_kinds: dict[int, set[str]] = {}
    for f in figures:
        r = results.get(f.id)
        if r is not None and r.kind in kinds:
            page_kinds.setdefault(f.page, set()).add(r.kind)
    raw_path = work_dir / "book_raw.md"
    raw_text = raw_path.read_text(encoding="utf-8") if raw_path.exists() else ""
    bodies = page_bodies(raw_text)
    # Tên mục trên thanh đầu trang bị bỏ khỏi chữ trang (header lặp) nhưng vẫn là tiêu đề ở trang khác.
    book_headings = {_known(h) for h in re.findall(r"^#+\s*(.+)$", raw_text, re.M)} - {""}
    ldir = layout_dir(work_dir)
    ldir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(cfg["input_pdf"])
    pl = pdfplumber.open(cfg["input_pdf"])
    vector: set[int] = set()
    if lcfg.get("vector_pages", True):
        vfile = ldir / "vector_pages.txt"  # dò cả sách ~1 phút → lưu lại
        if vfile.exists() and not lcfg.get("redo"):
            vector = set(json.loads(vfile.read_text(encoding="utf-8")))
        else:
            vector = set(vector_diagram_pages(doc, pl, bodies, set(pages) | set(page_kinds) | scanned,
                                              int(lcfg.get("vector_min_rows", 2))))
            vfile.write_text(json.dumps(sorted(vector)), encoding="utf-8")
        print(f"Sơ đồ vector không qua bước hình: {len(vector)} trang", flush=True)
        pages = sorted(set(pages) | vector)
    stripped: dict[int, str] = {}
    tsv = work_dir / "stripped_lines.tsv"
    for ln in tsv.read_text(encoding="utf-8").splitlines() if tsv.exists() else ():
        no, _, text = ln.partition("\t")
        stripped[int(no) - 1] = stripped.get(int(no) - 1, "") + " " + text
    lost: dict[int, list] = {}
    if lcfg.get("lost_tables", True):
        lfile = ldir / "lost_tables.json"
        if lfile.exists() and not lcfg.get("redo"):
            lost = {int(k): v for k, v in json.loads(lfile.read_text(encoding="utf-8")).items()}
        else:
            lost = lost_number_rects(doc, pl, bodies, set(pages) | set(page_kinds) | scanned, stripped=stripped)
            lfile.write_text(json.dumps(lost), encoding="utf-8")
        print(f"Bảng engine bỏ sót (dựng lại từ chữ PDF): {len(lost)} trang", flush=True)
        vector |= set(lost)
        pages = sorted(set(pages) | set(lost))
    only = lcfg.get("only_pages")
    if only:
        pages = [p for p in pages if p + 1 in set(only)]
    todo = [p for p in pages if p not in done or lcfg.get("redo")]
    ok = 0
    for idx in todo:
        raster = [f.id for f in figures if f.page == idx and (res := results.get(f.id)) is not None
                  and raster_data_figure(res, doc[idx].get_text())]
        if raster:
            done[idx] = {"status": "rejected", "html": None, "kind": None, "info": "", "source": "figure",
                         "reasons": [f"số liệu nằm trong ảnh, giữ bản chuyển của hình: {', '.join(raster)}"]}
            (ldir / f"{idx}.json").write_text(json.dumps(done[idx], ensure_ascii=False, indent=1), encoding="utf-8")
            continue
        known = re.sub(r"<!-- pdf2md:figure \S+ -->", " ", bodies.get(idx, ""))
        if idx in lost:  # bảng engine đọc hỏng sẽ bị bỏ: chữ chỉ có trong bảng đó phải vào SVG (p651, p1191)
            known = re.sub(r"<table.*?</table>", " ", known, flags=re.S)
        heads = book_headings | ({_known(stripped.get(idx, ""))} if idx in lost else set())
        # Sơ đồ: SVG trước (đúng tỉ lệ slide). Trang chỉ có bảng số liệu: bảng HTML trước (giữ hàng/cột).
        order = ["table", "svg"] if (page_kinds.get(idx) == {TABLE} or lcfg.get("prefer") == "table") else ["svg", "table"]
        if not lcfg.get("svg", True):
            order = ["table"]
        try:
            why: list[str] = []
            for kind in order:
                lrect = pymupdf.Rect(lost[idx]) if lost.get(idx) else None
                r = (svg_clone_page(doc[idx], pl.pages[idx], known, heads, lrect, idx in lost) if kind == "svg"
                     else clone_page(doc[idx], pl.pages[idx], known))
                r["kind"] = kind
                r["reasons"] = why + r["reasons"]
                if r["accepted"]:
                    break
                why = r["reasons"]
        except Exception as exc:  # noqa: BLE001 - lỗi một trang không dừng cả sách
            r = {"accepted": False, "html": None, "info": "", "reasons": [f"lỗi: {exc!r}"], "kind": None}
        pl.pages[idx].flush_cache()
        if r["accepted"] and r["html"]:  # dòng chữ khít (dòng cuối đoạn căn đều): pdfplumber nối từ — tách lại
            r["html"] = split_joined_words(r["html"], vocabulary(doc[idx].get_text()))
        rec = {"status": "converted" if r["accepted"] else "rejected", "html": r["html"] if r["accepted"] else None,
               "kind": r.get("kind"), "info": r["info"], "reasons": r["reasons"],
               "source": "vector" if idx in vector else "figure"}
        if idx in lost:
            rec["rebuilt"] = True  # bảng engine đọc hỏng: bước render bỏ bảng cũ dù chữ không khớp hết
        if r["accepted"] and r.get("outside"):
            rec["outside"] = r["outside"]
        if r["accepted"]:
            rel = f"assets/slide_p{idx + 1:04d}.jpg"
            if not (output_dir / rel).exists():
                render_page_image(cfg["input_pdf"], idx, output_dir / rel, float(lcfg.get("scale", 1.5)))
            rec["image"] = rel
            ok += 1
        (ldir / f"{idx}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        done[idx] = rec
    kinds_n = {k: sum(1 for p in pages if done.get(p, {}).get("status") == "converted" and done[p].get("kind") == k)
               for k in ("table", "svg")}
    print(f"Clone bố cục: bảng {kinds_n['table']}, SVG {kinds_n['svg']}; "
          f"{len(pages)} trang có sơ đồ/bảng, làm {len(todo)}, nhận thêm {ok}; "
          f"tổng nhận {sum(1 for p in pages if done.get(p, {}).get('status') == 'converted')}", flush=True)
    return done
