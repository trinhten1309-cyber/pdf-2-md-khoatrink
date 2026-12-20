from pdf2md.ocrfill import fill_page, unglue_badges


def L(text, score=0.95):
    return {"text": text, "score": score}


def test_fill_page_restores_the_first_line_of_a_box_and_drops_ocr_junk():
    md = ("### Example 13: Answer\n\n1-year warranty\n\nthe product?\n\n"
          "#### Measurement\n\nl the asset to its present location and condition\n\nBorrowing costs (IAS 23)")
    lines = [L("Example13:Answer"), L("1-year warranty"),
             L("The customer have option to purchase the warranty separately from"), L("the product?"),
             L("The initial cost of a tangible non-current asset is all the expenditure in bringing"),
             L("the asset to its present location and condition"),
             L("Purchase price less any trade discount or rebate (*)", 0.7), L("Borrowing costs (IAS23)")]
    out, added = fill_page(md, lines)
    assert len(added) == 3
    assert "The customer have option to purchase the warranty separately from the product?" in out
    assert "bringing the asset to its present location" in out and "l the asset" not in out
    # dòng kém tin cậy được tô, và đứng riêng trước đoạn kế tiếp
    assert "==Purchase price less any trade discount or rebate (*)==\n\nBorrowing costs" in out


def test_fill_page_leaves_pages_alone_when_nothing_is_missing_or_lines_are_glued():
    md = "Accounted for in accordance with IAS 37"
    out, added = fill_page(md, [L("Accounted for in accordance with IAS 37"),
                                L("Accountedinaccordancewithsomethingelse")])
    assert out == md and added == []


def test_unglue_badges():
    assert unglue_badges("1Operating\n\n#### 2Investing\n\nIAS 16") == "1 Operating\n\n#### 2 Investing\n\nIAS 16"


def test_unglue_words_only_splits_pairs_seen_elsewhere_and_drops_icon_junk():
    from pdf2md.ocrfill import bigrams, unglue_words

    pairs = bigrams("Allocate the price to the performance obligation. Stand-alone selling price.")
    md = "<td>Performanceobligation</td><td>Stand-alone sellingprice</td> notwithstanding"
    assert unglue_words(md, pairs) == ("<td>Performance obligation</td><td>Stand-alone selling price</td> "
                                       "notwithstanding")
    assert unglue_badges("Condition\n\n0\n\nLocation\n\n4\n\nCan you conclude?") == \
        "Condition\n\nLocation\n\nCan you conclude?"


def test_snap_to_text_fixes_ocr_glue_but_keeps_correct_lines():
    from pdf2md.ocrfill import snap_to_text

    lines = [{"text": t} for t in ["Operating", "the price of s50 per year", "(*)Less trade discount instead of cash",
                                   "IAs12Income Taxes.", "Initial cost of PPE"]]
    snap_to_text(lines, "#### 1 Operating\n\nthe price of \\$50 per year operations\n\n(\\*) Less trade discount "
                        "instead of cash discount\n\nfrom applying IAS 12 Income Taxes.\n\nInitial estimate of PPE: "
                        "the initial cost of a tangible asset")
    assert [ln["text"] for ln in lines] == ["Operating", "the price of $50 per year",
                                           "(*) Less trade discount instead of cash", "IAS 12 Income Taxes.",
                                           "Initial cost of PPE"]
