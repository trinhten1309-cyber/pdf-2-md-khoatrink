import pytest

from pdf2md.fractions import fix_fractions


def test_fix_fractions_rewrites_flattened_fraction_once():
    md = "by \\$1.9 million (\\$76m / 20 years x 612) to \\$74.1 million.\nUnit 612 stays"
    out = fix_fractions(md, [("6", "12")])
    assert "x 6/12)" in out and "Unit 612 stays" in out


def test_fix_fractions_handles_spaced_and_skips_svg():
    md = '<svg><text>x 75 90</text></svg>\nGoodwill (110 x 75 90) 110 x 40 90'
    out = fix_fractions(md, [("75", "90"), ("40", "90")])
    assert out.split("\n")[0] == '<svg><text>x 75 90</text></svg>'
    assert out.split("\n")[1] == "Goodwill (110 x 75/90) 110 x 40/90"


def test_fix_fractions_needs_operator_before():
    assert fix_fractions("total 612 units", [("6", "12")]) == "total 612 units"


def test_formula_fraction_with_an_exponent_is_rebuilt():
    pymupdf = pytest.importorskip("pymupdf")

    from pdf2md.fractions import page_fractions

    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    page.insert_text((16, 100), "$10m x", fontsize=7)
    page.insert_text((57, 95), "1", fontsize=7)        # tử
    page.insert_text((42, 109.3), "(1+0.08)", fontsize=7)  # mẫu
    page.insert_text((69, 107.3), "10", fontsize=7)     # số mũ, cao hơn mẫu
    page.draw_rect(pymupdf.Rect(42.5, 99.6, 77, 100.1), color=(0, 0, 0), fill=(0, 0, 0))
    fracs = page_fractions(page)
    assert ("1", "(1+0.08)10", "(1+0.08)^10") in fracs
    assert fix_fractions("\\$10m x 1(1+0.08)10 = 4,631,935", fracs) == "\\$10m x 1/(1+0.08)^10 = 4,631,935"
