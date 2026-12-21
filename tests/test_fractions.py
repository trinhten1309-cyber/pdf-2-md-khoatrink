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
