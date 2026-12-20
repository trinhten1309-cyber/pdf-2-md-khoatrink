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
