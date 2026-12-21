"""Clone bố cục: bảng HTML dựng từ khung + chữ trong PDF (không VLM)."""
import re

import pytest

pytest.importorskip("pymupdf")
pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")


def make_pdf(path):
    from reportlab.lib.pagesizes import landscape
    from reportlab.pdfgen import canvas

    W, H = 453.48, 306.12
    c = canvas.Canvas(str(path), pagesize=(W, H))

    def box(x0, top, x1, bottom, lines, bold=False):
        c.setFillColorRGB(0.95, 0.9, 0.7)
        c.rect(x0, H - bottom, x1 - x0, bottom - top, fill=1, stroke=0)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 7)
        for i, t in enumerate(lines):
            c.drawString(x0 + 3, H - top - 9 - 9 * i, t)

    c.setFont("Helvetica", 7)
    c.drawString(10, H - 110, "Intro paragraph above the diagram.")
    box(20, 130, 90, 230, ["Initial cost"], bold=True)          # nhãn trải 3 hàng
    box(95, 130, 260, 150, ["Purchase price less discount"])
    box(95, 155, 260, 175, ["Dismantling costs"])
    box(95, 180, 160, 230, ["Directly", "attributable"])
    box(165, 180, 260, 200, ["Employee benefits"])
    box(165, 205, 260, 230, ["Site preparation"])
    # dấu "−" giữa hai khung cùng hàng
    box(20, 250, 80, 270, ["Carrying amount"])
    c.setFillColorRGB(0.6, 0.6, 0.6)
    c.rect(85, H - 261, 9, 2.5, fill=1, stroke=0)
    box(99, 250, 160, 270, ["Cost"])
    c.showPage()
    c.save()


def test_clone_page_builds_merged_cell_table(tmp_path):
    import pdfplumber
    import pymupdf

    from pdf2md.figures.layout import clone_page

    pdf = tmp_path / "p.pdf"
    make_pdf(pdf)
    r = clone_page(pymupdf.open(pdf)[0], pdfplumber.open(pdf).pages[0], "Intro paragraph above the diagram.")
    assert r["accepted"], r["reasons"]
    html = r["html"]
    assert re.search(r'<td rowspan="4"[^>]*><b>Initial cost</b></td>', html)
    assert "Purchase price less discount" in html and "Site preparation" in html
    assert re.search(r'<td rowspan="2"[^>]*>Directly attributable</td>', html)
    assert re.search(r"<td>Carrying amount</td>(<td></td>)*<td>−</td>(<td></td>)*<td[^>]*>Cost</td>", html)
    assert "Intro paragraph" not in html  # chữ ngoài sơ đồ đã có trong Markdown của trang


def test_cell_text_keeps_dr_cr_lines():
    import pymupdf

    from pdf2md.figures.layout import cell_text

    R = pymupdf.Rect
    words = [(R(10, 10, 20, 18), "Dr", False, 8), (R(22, 10, 40, 18), "PPE", False, 8),
             (R(10, 20, 20, 28), "Cr", False, 8), (R(22, 20, 60, 28), "Revaluation", True, 8),
             (R(62, 20, 90, 28), "surplus", True, 8)]
    assert cell_text(words) == "Dr PPE<br>Cr <b>Revaluation surplus</b>"


def test_page_bodies_split_by_page_marker():
    from pdf2md.figures.layout import page_bodies

    raw = "head<!-- pdf2md:page 0 -->\nA\n<!-- pdf2md:page 1 -->\nB <!-- pdf2md:figure f -->\n"
    assert page_bodies(raw) == {0: "\nA\n", 1: "\nB <!-- pdf2md:figure f -->\n"}


def test_svg_clone_keeps_text_and_reads_rotated_label_once(tmp_path):
    import pdfplumber
    import pymupdf

    from pdf2md.figures.layout import svg_clone_page

    pdf = tmp_path / "p.pdf"
    make_pdf(pdf)
    from reportlab.pdfgen import canvas  # thêm nhãn dọc kiểu "Subsequent measurement" (đọc từ dưới lên)

    W, H = 453.48, 306.12
    pdf2 = tmp_path / "rot.pdf"
    c = canvas.Canvas(str(pdf2), pagesize=(W, H))
    for x0, top, x1, bottom in ((40, 130, 120, 170), (40, 180, 120, 220), (150, 130, 260, 220)):
        c.setFillColorRGB(0.9, 0.9, 0.9)
        c.rect(x0, H - bottom, x1 - x0, bottom - top, fill=1, stroke=1)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 7)
    c.drawString(45, H - 150, "Cost model")
    c.drawString(45, H - 200, "Fair value model")
    c.drawString(155, H - 170, "No depreciation charged")
    c.saveState()
    c.translate(30, H - 215)
    c.rotate(90)
    c.setFont("Helvetica-Bold", 7)
    c.drawString(0, 0, "Subsequent measurement")
    c.restoreState()
    c.showPage()
    c.save()

    r = svg_clone_page(pymupdf.open(pdf2)[0], pdfplumber.open(pdf2).pages[0], "")
    assert r["accepted"], r["reasons"]
    svg = r["html"]
    assert svg.startswith("<svg") and "\n\n" not in svg  # HTML trong Markdown không được có dòng trống
    for t in ("Cost model", "Fair value model", "No depreciation charged"):
        assert t in svg
    assert svg.count("Subsequent measurement") == 1 and 'transform="rotate(-90' in svg
    assert svg.index("Subsequent measurement") < svg.index("Fair value model")  # thứ tự đọc: nhãn trước hàng


def test_strip_cloned_text_removes_lines_already_in_the_diagram():
    from pdf2md.merge import strip_cloned_text

    svg = ('<svg><text>Accounting knowledge</text><text>becomes <tspan>out-of-date</tspan></text>'
           '<text>very quickly</text><text>Insufficient <tspan>time</tspan></text></svg>')
    body = "\n".join(["#### 3.2.2 Professional competence", "", "Accounting knowledge becomes out-of-date very quickly",
                      "", "Insufficient time", "", "An intro sentence that is not in the diagram at all.", "",
                      "<!-- pdf2md:figure fig_p016_01 -->"])
    out = strip_cloned_text(body, svg)
    assert "Accounting knowledge" not in out and "Insufficient time" not in out
    assert "#### 3.2.2 Professional competence" in out and "An intro sentence" in out and "fig_p016_01" in out


def test_strip_cloned_text_drops_a_paragraph_whose_justified_words_are_split_in_the_svg():
    from pdf2md.merge import strip_cloned_text

    # căn đều: mỗi dòng PDF tách thành từ/cụm rời, thứ tự trong SVG lẫn (p1245)
    svg = ("<svg><text>Choice</text><text>significantly affect the view presented by</text>"
           "<text>the accounts, and the ratios computed,</text><text>without affecting the business&#x27;s core ability</text>"
           "<text>to</text><text>revaluation vs cost model).</text><text>generate</text><text>of</text>"
           "<text>accounting</text><text>profits</text><text>and</text><text>policies</text><text>cash</text>"
           "<text>can</text><text>(e.g.</text></svg>")
    para = ("Choice of accounting policies can significantly affect the view presented by the accounts, and the "
            "ratios computed, without affecting the business's core ability to generate profits and cash "
            "(e.g. revaluation vs cost model).")
    other = "Choice of the ratios can affect the business and its profits, without any cost model view."
    out = strip_cloned_text("\n\n".join(["### 4. Accounting Policies", para, other]), svg)
    assert para not in out and "### 4. Accounting Policies" in out
    assert other in out  # đủ từ nhưng cặp từ liền nhau không khớp: không phải bản sao


def _boxes_pdf(path, boxes, extra=None):
    from reportlab.pdfgen import canvas

    W, H = 453.48, 306.12
    c = canvas.Canvas(str(path), pagesize=(W, H))
    for x0, top, x1, bottom, text in boxes:
        c.setFillColorRGB(0.9, 0.9, 0.9)
        c.rect(x0, H - bottom, x1 - x0, bottom - top, fill=1, stroke=1)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica", 7)
        c.drawString(x0 + 4, H - top - 10, text)
    if extra:
        extra(c, H)
    c.showPage()
    c.save()


def test_side_by_side_rows_tells_diagrams_from_box_lists(tmp_path):
    import pdfplumber
    import pymupdf

    from pdf2md.figures.layout import side_by_side_rows

    pairs, lst = tmp_path / "pairs.pdf", tmp_path / "list.pdf"
    _boxes_pdf(pairs, [(20, 110, 120, 130, "Investment property"), (160, 110, 260, 130, "Inventories"),
                       (20, 160, 120, 180, "Owner-occupied"), (160, 160, 260, 180, "Investment property")])
    _boxes_pdf(lst, [(20, 110, 260, 130, "Specific individual costs"), (20, 150, 260, 170, "Not appropriate"),
                     (20, 190, 260, 210, "When costs are increasing")])
    rows, n = side_by_side_rows(pymupdf.open(pairs)[0], pdfplumber.open(pairs).pages[0])
    assert rows == 2 and n >= 3
    assert side_by_side_rows(pymupdf.open(lst)[0], pdfplumber.open(lst).pages[0])[0] == 0


def test_svg_clone_keeps_box_labels_that_match_headings(tmp_path):
    import pdfplumber
    import pymupdf

    from pdf2md.figures.layout import svg_clone_page

    def section_bar(c, H):  # "1.2 ▸ Scope": số mục và tên mục là hai khối chữ cùng hàng
        c.setFont("Helvetica-Bold", 8)
        c.drawString(20, H - 100, "1.2")
        c.drawString(60, H - 100, "Scope")

    pdf = tmp_path / "p.pdf"
    _boxes_pdf(pdf, [(20, 110, 120, 130, "Investment property"), (160, 110, 260, 130, "Inventories"),
                     (20, 160, 120, 180, "Control"), (160, 160, 260, 180, "Derecognised")], section_bar)
    known = "## 2. IAS 40 – Investment property\n\n#### 1.2 Scope\n\n#### 5.4 Control\n"
    r = svg_clone_page(pymupdf.open(pdf)[0], pdfplumber.open(pdf).pages[0], known)
    assert r["accepted"], r["reasons"]
    svg = r["html"]
    assert "Investment property" in svg and ">Control<" in svg  # nhãn ô trùng (đuôi) tên mục vẫn là chữ sơ đồ
    assert "Scope" not in svg  # tên mục cạnh ô số của nó đã là tiêu đề Markdown


def test_strip_cloned_text_places_vector_clone_and_handles_badge_headings():
    from pdf2md.merge import strip_cloned_text

    svg = ('<svg><g><text>1</text></g><g><text>Operating</text></g><g><text>Comprises all income</text></g>'
           '<g><text>a choice of operating category or financing category</text></g></svg>')
    body = "\n".join(["#### 3 Financing category", "", "Income and expenses must be classified:", "",
                      "##### 1 7 Operating", "", "Comprises all income", ""])
    out = strip_cloned_text(body, svg, "<!-- here -->")
    assert "1 7 Operating" not in out and "Comprises all income" not in out
    assert "#### 3 Financing category" in out  # chỉ là một phần câu trong sơ đồ, không phải ô riêng
    assert out.index("classified:") < out.index("<!-- here -->")
    assert strip_cloned_text("Nothing here\n", svg, "<!-- here -->").rstrip().endswith("<!-- here -->")


def test_strip_cloned_text_keeps_lines_also_outside_the_diagram():
    from pdf2md.merge import strip_cloned_text
    svg = "<svg><g><text>Cost model</text></g><g><text>Fair value model</text></g></svg>"
    body = "\nAfter recognition, entities may choose either:\n\n- Cost model\n- Fair value model\n"
    kept = strip_cloned_text(body, svg, outside=["After recognition, entities may choose either:",
                                                  "• Cost model", "• Fair value model"])
    assert "- Cost model" in kept and "- Fair value model" in kept
    assert "- Cost model" not in strip_cloned_text(body, svg)


def test_lost_borderless_table_is_rebuilt_as_svg(tmp_path):
    """Bảng không kẻ khung mà engine bỏ sót (p571): phát hiện số bị sót, dựng SVG từ chữ PDF."""
    import pdfplumber
    import pymupdf
    from reportlab.pdfgen import canvas

    from pdf2md.figures.layout import lost_number_rects, svg_clone_page

    W, H = 453.48, 306.12
    path = tmp_path / "t.pdf"
    c = canvas.Canvas(str(path), pagesize=(W, H))
    c.setFont("Helvetica", 7)
    c.drawString(10, H - 90, "A loss of 313,000 is recognised in other comprehensive income.")
    rows = [("At 1 January", "13,950", "(15,100)"), ("Cash contributions", "480", "-"),
            ("Interest", "1,116", "(1,208)"), ("At 31 December", "15,080", "(16,620)")]
    for i, (a, b, d) in enumerate(rows):
        c.drawString(20, H - 130 - 18 * i, a)
        c.drawRightString(180, H - 130 - 18 * i, b)
        c.drawRightString(260, H - 130 - 18 * i, d)
    c.showPage()
    c.save()
    doc, pl = pymupdf.open(str(path)), pdfplumber.open(str(path))
    body = "A loss of 313,000 is recognised in other comprehensive income."
    lost = lost_number_rects(doc, pl, {0: body}, set())
    assert 0 in lost
    assert svg_clone_page(doc[0], pl.pages[0], body)["accepted"] is False  # không nét vẽ
    r = svg_clone_page(doc[0], pl.pages[0], body, set(), pymupdf.Rect(lost[0]))
    assert r["accepted"] and "15,080" in r["html"] and "Cash contributions" in r["html"]
    assert lost_number_rects(doc, pl, {0: body + " 13,950 15,100 1,116 1,208 15,080 16,620"}, set()) == {}


def test_engine_table_without_row_labels_is_rebuilt_and_the_copy_dropped(tmp_path):
    import pdfplumber
    import pymupdf

    from pdf2md.figures.layout import _lost_label_rect
    from pdf2md.merge import strip_cloned_text

    doc = pymupdf.open()
    page = doc.new_page(width=453, height=306)
    rows = [("Other net assets", "36,450", "42,950"), ("Share capital", "20,000", "20,000"),
            ("Retained earnings", "16,450", "21,325")]
    for i, (label, a, b) in enumerate(rows):
        y = 120 + 20 * i
        page.insert_text((20, y), label, fontsize=7)
        page.insert_text((150, y), a, fontsize=7)
        page.insert_text((200, y), b, fontsize=7)
    pdf = tmp_path / "t.pdf"
    doc.save(pdf)
    body = ("Retained earnings\n\n<table><tr><td>36,450</td><td>42,950</td></tr><tr><td>20,000</td><td>20,000</td></tr>"
            "<tr><td>16,450</td><td>21,325</td></tr></table>")
    with pdfplumber.open(pdf) as pl:
        rect = _lost_label_rect(doc[0], pl.pages[0], body)
    assert rect is not None and rect[1] < 120 - 7 and rect[3] > 160
    assert _lost_label_rect(doc[0], pdfplumber.open(pdf).pages[0], body.replace("<table", "<p")) is None
    svg = "<svg>" + "".join(f"<text>{c}</text>" for r in rows for c in r) + "</svg>"
    assert "<table" not in strip_cloned_text(body, svg)


def test_empty_vlm_output_falls_back_to_the_image(tmp_path):
    from pdf2md.figures.types import Figure, FigureResult
    from pdf2md.merge import render_figure

    fig = Figure(id="fig_p1374_01", page=1373, engine_type="image", image="assets/fig_p1374_01.jpg")
    junk = FigureResult(id=fig.id, kind="callout", status="converted", format="html",
                        output="```markdown\n> [!note] \n" + "> \n" * 50)
    out = render_figure(fig, junk, {}, tmp_path)
    assert "fig_p1374_01.jpg" in out and "[!note]" not in out and "```" not in out
    good = FigureResult(id=fig.id, kind="callout", status="converted", format="callout",
                        output="> [!note] Key point\n> Related parties must be disclosed.")
    assert "Related parties" in render_figure(fig, good, {}, tmp_path)
