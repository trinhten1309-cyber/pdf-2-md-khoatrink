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


def test_settle_edges_keeps_unrepeated_bottom_lines_and_finds_running_heads():
    from pdf2md.ocrfill import settle_edges

    def ln(text, y, edge):
        return {"text": text, "edge": edge, "bbox": (0, y, 100, y + 20)}

    cache = {
        "0": [ln("Your Notes", 10, True), ln("body", 400, False), ln("should be capitalized, with a liability.", 780, True)],
        "1": [ln("YourNotes", 10, True), ln("body", 400, False), ln("12", 780, True)],
        "2": [ln("Your Notes", 10, True), ln("body", 400, False), ln("12", 780, True)],
    }
    running = settle_edges(cache)
    assert "yournotes" in running
    assert cache["0"][2]["edge"] is False  # nội dung sát mép dưới
    assert cache["1"][2]["edge"] is True  # số trang lặp


def test_drop_running_heads_only_near_page_top():
    from pdf2md.ocrfill import drop_running_heads

    md = "#### Your Notes\n\n# Title\n\nText\n\nmore\n\nYour Notes"
    out, dropped = drop_running_heads(md, {"yournotes"})
    assert dropped == ["#### Your Notes"]
    assert out.rstrip().endswith("Your Notes") and "####" not in out


def test_drop_unconfirmed_low_keeps_ocr_confirmed_spans():
    from pdf2md.ocrfill import drop_unconfirmed_low

    md = "of these costs ==l alzabil==\n\nWhen pricing an asset ==ora==, more ==pricing data=="
    lines = [{"text": "of these costs"}, {"text": "pricing data"}]
    out, dropped = drop_unconfirmed_low(md, lines, {"ora": 0, "costs": 5})
    assert dropped == [" ==l alzabil==", " ==ora=="]
    assert "==pricing data==" in out and "alzabil" not in out


def test_repair_words_ignores_spacing_only_differences():
    from pdf2md.ocrfill import repair_words

    md = "professional fees (eg, legal costs and architects' fees)."
    lines = [{"text": "professional fees (eg,legal costs and architects' fees)."}]
    out, fixes = repair_words(md, lines, {"eg": 1, "legal": 1, "professional": 3, "fees": 3})
    assert out == md and not fixes


def test_snap_keeps_words_the_page_already_has():
    from pdf2md.ocrfill import snap_to_text

    text = "The initial cost of a tangible asset. Measurement of PPE. ==Purchase price less any trade discount rebat== (\\*) note. IAS 40 and the fair value"
    lines = [{"text": "Initial cost of PPE"}, {"text": "Purchase price less any trade discount orrebate (*)"},
             {"text": "IAs 40 and the fair value"}]
    snap_to_text(lines, text)
    assert [ln["text"] for ln in lines] == ["Initial cost of PPE", "Purchase price less any trade discount orrebate (*)",
                                            "IAS 40 and the fair value"]


def test_fill_page_joins_lowercase_tail_to_unfinished_paragraph():
    from pdf2md.ocrfill import fill_page

    md = "Note:\n\n(**) Dismantling and restoring costs - the present value (PV) of these costs"
    lines = [{"text": "(**) Dismantling and restoring costs - the present value (PV) of these costs", "score": 0.95},
             {"text": "should be capitalized, with an equivalent liability set up.", "score": 0.95}]
    out, added = fill_page(md, lines)
    assert out.endswith("of these costs should be capitalized, with an equivalent liability set up.")


def test_mark_bullets_and_split_bullets():
    import cv2
    import numpy as np

    from pdf2md.ocrfill import mark_bullets, split_bullets

    img = np.full((200, 600, 3), 255, np.uint8)
    lines = []
    for i, t in enumerate(["What is significant influence?", "What is the presumption re-voting rights?"]):
        y = 20 + i * 40
        cv2.circle(img, (60, y + 12), 3, (0, 0, 0), -1)
        cv2.putText(img, "x", (80, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        lines.append({"text": t, "bbox": (80, y, 400, y + 24)})
    lines.append({"text": "plain line here", "bbox": (80, 120, 400, 144)})
    mark_bullets(img, lines)
    assert [bool(ln.get("bullet")) for ln in lines] == [True, True, False]
    md = "Intro: What is significant influence? What is the presumption re-voting rights?"
    assert split_bullets(md, lines) == ("Intro:\n\n- What is significant influence?\n"
                                        "- What is the presumption re-voting rights?")


def test_restore_heading_numbers_promotes_lone_numbered_banner():
    from pdf2md.ocrfill import restore_heading_numbers

    md = "# I. PREPARATION\n\n3. Statement of profit or loss and other comprehensive income\n\n### 3.1 SOPL\n\n1. first item\n2. second item"
    lines = [{"text": "3. Statement of profit or loss and other comprehensive income"}, {"text": "1. first item here"}]
    out = restore_heading_numbers(md, lines, {1: 2, 2: 3})
    assert "\n## 3. Statement of profit or loss" in out
    assert "\n1. first item\n2. second item" in out


def test_repair_words_splits_glued_word_the_ocr_spells_apart():
    from pdf2md.ocrfill import repair_words

    md = "==Market participants are knowledgeable, third parties. When pricing an asset ora== liability, they would take into account:"
    lines = [{"text": "Market participants areknowledgeable,third parties.Whenpricing an asset or a"},
             {"text": "liability,theywouldtakeintoaccount: Location Condition It should be assumedthat market participants"}]
    out, fixes = repair_words(md, lines, {"or": 5, "a": 9, "ora": 1, "liability": 3})
    assert "an asset or a== liability," in out and out.startswith("==Market")
    assert fixes == [("ora==", "or a==")]


def test_stacked_pairs_and_blank_cells():
    from pdf2md.ocrfill import fill_blank_cells, stacked_pairs, unglue_words

    lines = [{"text": "Stand-alone selling", "bbox": (283, 370, 455, 396)},
             {"text": "price", "bbox": (342, 395, 395, 422)},
             {"text": "Servicing", "bbox": (44, 479, 132, 510)}]
    pairs = stacked_pairs(lines)
    assert ("selling", "price") in pairs and ("price", "servicing") not in pairs
    assert unglue_words("<td>Stand-alone sellingprice</td>", pairs) == "<td>Stand-alone selling price</td>"
    t = ("<table><tr><td>PO</td><td></td></tr><tr><td>Car</td><td>.</td><td>...</td></tr>"
         "<tr><td>Servicing</td><td></td><td>…</td></tr><tr><td>Total</td><td>…</td><td>**</td></tr></table>")
    out = fill_blank_cells(t)
    assert out.count("<td>…</td>") == 6 and out.startswith("<table><tr><td>PO</td><td></td>")
    lone = "<table><tr><td>Note</td><td>*</td></tr></table>"
    assert fill_blank_cells(lone) == lone


def test_check_numbers_fixes_a_misread_amount_from_the_ocr_and_marks_doubtful_ones():
    from pdf2md.ocrfill import check_numbers

    def L(t):
        return {"text": t, "bbox": (0, 0, 10, 10)}

    ocr = [L("Thefairvaluelesscostsofdisposalatthatdatewas s77million."), L("revised value of 77million"),
           L("held at s77million within current assets"), L("carrying amount (s79m) and $76 million"),
           L("Carryingamount( $143.000x65%"), L("Notional goodwill (38x100/80) 47.5"), L("$000 125 140")]
    md = ("The fair value less costs of disposal at that date was \\$7 million.\n\n"
          "revised value of \\$77 million, held at \\$77 million and (\\$79m) and \\$76 million\n\n"
          "<table><tr><td>$143,0000 x 65% Carrying amount</td></tr><tr><td>$000</td></tr></table>\n\n"
          "Notional goodwill (36x100/80) 47.5\n\n## 2.4 Heading 9\n\nunder IAS 16) to profit")
    out, fixed, marked = check_numbers(md, ocr)
    assert ("7", "77") in fixed and "was \\$77 million." in out
    assert ("143,0000", "143,000") in fixed and "$143,000 x 65%" in out
    assert marked == ["36"] and "==36==" in out  # OCR đọc được chữ quanh số nhưng ra số khác
    assert "IAS 16)" in out and "## 2.4 Heading 9" in out and "<td>$000</td>" in out


def test_table_from_lines_keeps_label_rows_subtotals_and_a_row_at_the_bottom_edge():
    from pdf2md.ocrfill import settle_edges, table_from_lines

    def L(x0, y, x1, t, edge=False):
        return {"text": t, "bbox": (x0, y, x1, y + 20), "edge": edge}

    lines = [L(50, 100, 400, "Group statement of financial position"), L(50, 150, 200, "Non-current assets"),
             L(50, 200, 250, "Property, plant and equipment"), L(670, 200, 700, "365"),
             L(50, 250, 130, "Goodwill"), L(50, 300, 200, "Intangible assets"), L(680, 300, 700, "23"),
             L(670, 350, 700, "388"), L(50, 400, 180, "Satisfied by"), L(50, 450, 100, "Cash"),
             L(650, 450, 700, "1,000", edge=True)]
    settle_edges({"0": lines})
    html = table_from_lines(lines, top=0)
    for cell in ("Non-current assets", "Goodwill", "<td></td><td>388</td>", "Satisfied by", "<td>Cash</td><td>1,000</td>"):
        assert cell in html
    assert "Group statement" not in html


def test_repair_words_keeps_correct_words_matched_to_another_ocr_line():
    """Bản scan thật p385: "remeasured" chỉ gặp một lần trong 30 trang mẫu nên bị coi là chữ lạ và bị thay bằng
    "depreciated" của dòng OCR khác. Chữ đọc sai thật thì vẫn giống chữ đúng nên vẫn được sửa."""
    from pdf2md.ocrfill import repair_words

    md = "On classification as held for sale, the asset is remeasured to fair value less costs to sell"
    lines = [{"text": "On classification as held for sale, the asset is depreciated to fair value less costs to sell"}]
    counts = {"depreciated": 3, "remeasured": 1}
    out, fixes = repair_words(md, lines, counts)
    assert out == md and not fixes
    out, fixes = repair_words("a revaluatin needs to occur", [{"text": "a revaluation needs to occur"}],
                              {"revaluation": 4, "revaluatin": 1})
    assert out == "a revaluation needs to occur" and len(fixes) == 1


def test_mark_low_confidence_keeps_escape_inside_the_highlight():
    from pdf2md.engines.mineru import mark_low_confidence

    out = mark_low_confidence(r"Dr Deferred tax expense (58,000 - 52,000) \$6,000", ["$6,000"])
    assert out == r"Dr Deferred tax expense (58,000 - 52,000) ==\$6,000=="
    out = mark_low_confidence(r"allocate \$.1il as E ut al sell of", ["$.1il as E ut al"])
    assert r"\==" not in out and r"==\$.1il as E ut al==" in out
    assert mark_low_confidence("plain text here", ["text"]) == "plain ==text== here"
