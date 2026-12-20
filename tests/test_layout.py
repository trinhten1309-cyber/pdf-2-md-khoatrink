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
