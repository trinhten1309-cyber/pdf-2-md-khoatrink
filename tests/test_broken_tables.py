"""Dựng lại bảng engine đọc hỏng, giữ hình ảnh có số liệu, chèn lại dòng engine bỏ sót (chữ trong test là bịa)."""
import pytest

from pdf2md.figures.layout import raster_data_figure
from pdf2md.figures.types import FigureResult
from pdf2md.merge import strip_cloned_text
from pdf2md.textgaps import insert_missing

ROWS = [("Opening balance", "(10)"), ("Cash paid in", "7"), ("Closing balance", "(3)")]


@pytest.fixture
def page(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    pdfplumber = pytest.importorskip("pdfplumber")
    doc = pymupdf.open()
    pg = doc.new_page(width=272, height=306)
    for i, (label, num) in enumerate(ROWS):
        pg.insert_text((20, 120 + 14 * i), label, fontsize=7)
        pg.insert_text((220, 120 + 14 * i), num, fontsize=7)
        pg.draw_line((200, 124 + 14 * i), (250, 124 + 14 * i))
    path = tmp_path / "t.pdf"
    doc.save(path)
    with pdfplumber.open(path) as pl:
        yield pymupdf.open(path)[0], pl.pages[0]


def table(rows):
    return "<table>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"


def test_only_a_broken_table_is_flagged(page):
    from pdf2md.figures.layout import _broken_table_rect as broken

    assert broken(*page, table(ROWS)) is None
    assert broken(*page, "\n\n".join(f"{a} {b}" for a, b in ROWS)) is None  # trải phẳng nhưng đủ số
    assert broken(*page, "\n\n".join(a for a, _ in ROWS))  # có nhãn, mất số
    glued = table([("Opening balance Cash paid in", "(10) 7"), ROWS[2]])
    assert broken(*page, glued)  # hai nhãn dính một ô
    garbled = table([("Openlng balance", "(10)"), ("Cash pald in", "7"), ("Closing balance", "(3)")] + ROWS * 3)
    assert broken(*page, garbled)  # chữ OCR sai
    assert broken(*page, table(ROWS) + table([("Raster words absent here", "1")] * 9)) is None  # bảng là ảnh


def test_rebuilt_svg_keeps_rule_lines_and_text_only_the_broken_table_had(page):
    from pdf2md.figures.layout import _broken_table_rect, svg_clone_page

    body = "\n\n".join(a for a, _ in ROWS)
    r = svg_clone_page(*page, "", set(), pytest.importorskip("pymupdf").Rect(_broken_table_rect(*page, body)), True)
    assert r["accepted"] and all(n in r["html"] for _, n in ROWS)
    assert r["html"].count("<path") == 3


def test_rebuilt_page_drops_a_table_with_misread_words():
    svg = "<svg>" + "".join(f"<text>{a}</text><text>{b}</text>" for a, b in ROWS) + "</svg>"
    bad = table([("Openlng balance", "(10)"), ("Cash pald in", "7"), ("Closlng balance", "(3)")])
    assert "Openlng" in strip_cloned_text(bad, svg, "MARK")
    out = strip_cloned_text(bad, svg, "MARK", rebuilt=True)
    assert "Openlng" not in out and "MARK" in out
    other = table([("Unrelated words", "99")])
    assert "Unrelated" in strip_cloned_text(other, svg, "MARK", rebuilt=True)


def test_chart_image_with_data_missing_from_the_text_layer_is_kept():
    def res(cells, kind="chart"):
        out = '<table style="width:640px">' + "".join(f"<td>{c}</td>" for c in cells) + "</table>"
        return FigureResult(id="f", kind=kind, status="converted", output=out, format="html")

    assert raster_data_figure(res(["EUR 28 M", "EUR 11 M", "1.5 B"]), "Exhibit 7")
    assert not raster_data_figure(res(["28", "11", "1.5"]), "28 and 11 and 1.5")
    assert not raster_data_figure(res(["Scope", "Users"]), "Exhibit 7")  # số trong style không tính
    assert not raster_data_figure(res(["28", "11", "1.5"], "diagram"), "")


def test_insert_missing_puts_lost_lines_before_the_next_known_line():
    md = "#### Guidance\n\nHere is the plan:\n\n(iii) Discuss the remaining points\n"
    lines = ["Here is the plan:", "(i) Compute the tax payable of $5 first", "(ii) Reconcile cash to the ledger",
             "(iii) Discuss the remaining points"]
    out, added = insert_missing(md, lines)
    assert len(added) == 2
    assert out.index("plan:") < out.index("(i) ") < out.index("(ii) ") < out.index("(iii) ")
    assert "\\$5" in out
    assert insert_missing(out, lines)[1] == []


def test_insert_missing_ignores_reordered_or_stripped_lines():
    md = "first column of text here\n\nsecond column goes there"
    assert insert_missing(md, ["first column of text second column goes there"])[1] == []
    assert insert_missing(md, ["Chapter title repeated on slides"], "Chapter title repeated on slides")[1] == []
