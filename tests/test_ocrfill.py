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


def test_table_from_lines_rebuilds_a_flattened_balance_sheet():
    from pdf2md.ocrfill import table_from_lines

    def L(x0, y, x1, t):
        return {"text": t, "bbox": (x0, y, x1, y + 24)}

    lines = [L(30, 100, 600, "Group statement of financial position"),
             L(30, 200, 100, "Assets"), L(400, 200, 580, "Equity and liabilities"),
             L(30, 230, 230, "Property, plant"), L(330, 230, 370, "365"), L(400, 230, 560, "Retained earnings"),
             L(710, 230, 740, "56"),
             L(330, 260, 370, "388"), L(700, 260, 740, "148"),
             L(30, 290, 160, "Current assets"), L(330, 290, 370, "133"), L(400, 290, 590, "Non-current liabilities"),
             L(700, 290, 740, "101"),
             L(30, 400, 700, "A closing paragraph of ordinary text that is not part of the table.")]
    html = table_from_lines(lines, top=0)
    assert html.count("<tr>") == 4
    assert "<tr><td></td><td>388</td><td></td><td>148</td></tr>" in html
    assert "closing paragraph" not in html and "Group statement" not in html


def test_slide_problem_rejects_a_scanned_page_rewrite_that_drops_a_number():
    from pdf2md.figures.slides import slide_problem

    ocr = ("Intangible assets 23 Non-controlling interest 3 388 148 Current assets 133 Non-current liabilities 101 "
           "Total assets 521 Trade payables 272 Total liabilities 373 Total equity and liabilities 521")
    code = ocr.replace(" 148", "")
    assert "148" in slide_problem(code, "", ocr)
    assert slide_problem(ocr, "", ocr) is None


def test_repair_words_replaces_only_misreads_the_book_never_uses():
    from pdf2md.ocrfill import repair_words, word_counts

    book = "to sell an asset; sell; Purchase price less any trade discount or rebate; initial estimate"
    md = ("Fair value is the price that would be received to sel an asset or paid\n\n"
          "Purcase ric syradeiscuntb 20 Initial estimate of dismantling\n\nThe lessee pays rent")
    lines = [{"text": "Fair value is the price that would be received to sell an asset or paid"},
             {"text": "Purchase price less any trade discount or rebate (*)"},
             {"text": "Initial estimate of dismantling"}, {"text": "The lesser pays rent"}]
    out, fixes = repair_words(md, lines, word_counts(book + " " + md))
    assert "received to sell an asset" in out
    assert out.split("\n\n")[1] == "Purchase price less any trade discount or rebate (*) Initial estimate of dismantling"
    assert "The lessee pays rent" in out  # "lesser" chưa gặp trong sách: không thay
    assert len(fixes) == 2


def test_restore_heading_numbers_from_the_second_ocr():
    from pdf2md.ocrfill import heading_levels, restore_heading_numbers

    md = "# II. FAIR VALUE\n\n## The definition of fair value\n\nStatement of profit or loss and other income\n\nText"
    lines = [{"text": "1. The definition of fair value"}, {"text": "3.Statement of profit or loss and other income"},
             {"text": "Text"}]
    out = restore_heading_numbers(md, lines, heading_levels("## 2. Warranties\n### 2.4 Allocate"))
    assert "## 1. The definition of fair value" in out
    assert "## 3. Statement of profit or loss and other income" in out
    assert out.endswith("\n\nText")
