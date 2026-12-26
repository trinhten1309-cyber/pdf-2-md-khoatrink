from pdf2md.pages import (Page, dehyphenate, dehyphenate_across, detect_printed_numbers, find_repeated,
                          is_page_number_line, normalize_headings, page_marker, process_pages,
                          split_pages)


def book_pages(n=8, offset=-6):
    pages = []
    for i in range(10, 10 + n):
        top = f"{i + 1 + offset} | Chapter 3 Audit planning" if i % 2 else f"Audit planning | {i + 1 + offset}"
        pages.append(Page(i, f"{top}\n\n## Heading {i}\n\nBody of page {i}.\n\nACCA Study Text"))
    return pages


def test_split_pages():
    md = "<!-- pdf2md:page 3 -->\n\nA\n\n<!-- pdf2md:page 4 -->\n\nB\n"
    ps = split_pages(md)
    assert [(p.index, p.text) for p in ps] == [(3, "A"), (4, "B")]
    assert split_pages("no marks")[0].index == -1


def test_page_number_lines():
    assert is_page_number_line("57")
    assert is_page_number_line("**xii**")
    assert is_page_number_line("Page 12")
    assert not is_page_number_line("Audit risk 2023 update")


def test_detect_and_strip():
    pages = book_pages()
    rep = find_repeated(pages)
    assert "acca study text" in rep and "audit planning" in rep
    nums = detect_printed_numbers(pages, rep)
    assert nums == {i: str(i + 1 - 6) for i in range(10, 18)}
    process_pages(pages)
    assert all("Study Text" not in p.text and "Audit planning |" not in p.text for p in pages)
    assert pages[0].printed == "5"
    assert "## Heading 10" in pages[0].text


def test_offset_filter_rejects_noise():
    pages = book_pages()
    pages[3].text = pages[3].text.replace("ACCA Study Text", "2019")  # năm, không phải số trang
    nums = detect_printed_numbers(pages, find_repeated(pages))
    assert nums[13] == "8"


def test_printed_offset_fallback():
    words = ["alpha", "beta", "gamma", "delta", "epsilon"]
    pages = [Page(i, f"Plain body about {w}.") for i, w in enumerate(words)]
    process_pages(pages, printed_offset=-2, body_start=3)
    assert [p.printed for p in pages] == [None, None, "1", "2", "3"]


def test_dehyphenate():
    assert dehyphenate("audit infor-\nmation is") == "audit information is"
    assert dehyphenate("cost-\nBenefit") == "cost-\nBenefit"
    a, b = Page(1, "the infor-"), Page(2, "mation, then more")
    dehyphenate_across([a, b])
    assert a.text == "the information," and b.text == "then more"


def test_normalize_headings():
    md = "## A\n\ntext\n\n#### **B**\n\n##### C ##"
    assert normalize_headings(md) == "# A\n\ntext\n\n## B\n\n### C"


def test_page_marker():
    assert page_marker(62, "57") == '<div align="right"><sub>— Trang 57 (PDF p.63) —</sub></div>'
    assert page_marker(62, None) == '<div align="right"><sub>— PDF p.63 —</sub></div>'
    assert page_marker(62, "57", "comment") == "<!-- Trang 57 (PDF p.63) -->"
    assert page_marker(62, "57", "off") == ""


def test_chapter_number_is_not_page_number():
    # "Chapter 1" lặp ở header trên mọi trang; số trang thật ở footer
    pages = [Page(i, f"Book | Chapter 1\n\nBody {w}.\n\n{i + 1 - 2}")
             for i, w in zip(range(2, 8), ["a", "b", "c", "d", "e", "f"])]
    nums = detect_printed_numbers(pages, find_repeated(pages))
    assert nums == {i: str(i - 1) for i in range(2, 8)}


def test_roman_front_matter():
    pages = [Page(0, "Preface\n\nSome words.\n\nxi"), Page(1, "Contents\n\nMore words.\n\nxii")] + \
            [Page(i, f"Body {w}\n\n{i - 1}") for i, w in zip(range(2, 6), "abcd")]
    nums = detect_printed_numbers(pages, find_repeated(pages))
    assert nums == {0: "xi", 1: "xii", 2: "1", 3: "2", 4: "3", 5: "4"}


def test_content_labels_at_page_edges_are_kept():
    # "Solution"/"Required"/"Example 3" ở đầu nhiều trang là nội dung, không phải header.
    pages = [Page(i, f"**Solution**\n\nAnswer text {i}.\n\nExample {i}") for i in range(6)]
    assert find_repeated(pages) == set()
    process_pages(pages)
    assert all(p.text.startswith("**Solution**") and f"Example {p.index}" in p.text for p in pages)


def test_scattered_repeats_are_not_headers():
    # Một dòng lặp trên 3 trang rải rác trong 40 trang: không đủ dày để là header chạy.
    pages = [Page(i, f"Body {i}.") for i in range(40)]
    for i in (2, 19, 37):
        pages[i].text = "Professional scepticism\n\n" + pages[i].text
    assert "professional scepticism" not in find_repeated(pages)


def test_process_pages_returns_removed_lines():
    removed = process_pages(book_pages())
    assert removed and all(isinstance(i, int) for i, _ in removed)
    assert any("ACCA Study Text" in ln for _, ln in removed)


def test_heading_with_page_number_is_running_header():
    pages = [Page(i, f"## **{100 + i}** *Your Notes*\n\n## Activity {i}\n\nBody {i}.") for i in range(5)]
    process_pages(pages)
    assert all("Your Notes" not in p.text and f"## Activity {p.index}" in p.text for p in pages)


def test_level_flat_headings_by_numbering():
    from pdf2md.pages import level_headings_by_numbering

    md = ("# CHAPTER 6: LEASES\n\n# III. LESSEE ACCOUNTING\n\n# 2. Lease liability\n\n# 3.1\n\n"
          "# Initial measurement\n\ntext\n\n# Example 5 (Answer)\n\nmore")
    out = level_headings_by_numbering(md)
    assert out.splitlines()[0] == "# CHAPTER 6: LEASES"
    assert "## III. LESSEE ACCOUNTING" in out and "### 2. Lease liability" in out
    assert "#### 3.1 Initial measurement" in out and "##### Example 5 (Answer)" in out
    mixed = "# A\n\n## B\n\n### C\n\n## D"
    assert level_headings_by_numbering(mixed) == mixed


def test_number_only_heading_merges_with_title_line_or_heading():
    from pdf2md.pages import merge_number_only_headings

    md = "# 5.3\n\nAccounting treatment for impairment of cash-generating units\n\n# 5.3.2. Impairment loss"
    assert merge_number_only_headings(md).startswith(
        "# 5.3 Accounting treatment for impairment of cash-generating units\n\n# 5.3.2.")
    md = "# 1.3\n\n<!-- pdf2md:figure fig_p022_01 -->\n\n# Summary\n\nBody."
    assert merge_number_only_headings(md) == "# 1.3 Summary\n\n<!-- pdf2md:figure fig_p022_01 -->\n\nBody."
    md = "# 2.1\n\nThis is a full sentence of body text that ends with a period."
    assert merge_number_only_headings(md) == md


def test_split_joined_words_uses_page_text_layer():
    from pdf2md.textfix import split_joined_words, vocabulary

    page = ("Fair value method (as known as full fair value method) NCI is valued at fair value of S\u2019s "
            "shares. Lease liability Fair value of asset 787,800 900,000 right-of-\nuse asset fullness")
    v = vocabulary(page)
    md = ("<td>as known as fullfair value</td><td>S\u2019sshares</td>\n"
          "Lease liabilityFair value = 600,000 x 787,800900,000\nthe right-ofuse asset; fullness stays")
    out = split_joined_words(md, v)
    assert "full fair" in out and "S\u2019s shares" in out and "liability Fair" in out
    assert "787,800 900,000" in out and "right-of-use" in out and "fullness stays" in out
    assert "<td>" in out and split_joined_words("![](images/fullfair.png)", v) == "![](images/fullfair.png)"


def test_clean_mineru_table_html():
    from pdf2md.engines.mineru import clean_table_html

    assert clean_table_html('<td rowspan=1 colspan=1>S&#x27;s</td><td colspan="2">x</td>') == \
        "<td>S's</td><td colspan=\"2\">x</td>"


def test_dedupe_headings_drops_running_slide_headers():
    from pdf2md.pages import dedupe_headings

    md = "\n".join([
        "## I. ETHICS", "", "### 3. Ethic code", "", "#### 3.2 Ethical considerations", "", "Body A", "",
        '<div align="right"><sub>— PDF p.16 —</sub></div>', "",
        # trang sau: tiêu đề in lại, đảo thứ tự, dính hai số
        "## I. ETHICS", "", "#### 3.2 3.2.2. Professional competence", "", "##### Ethical considerations", "",
        "### 3. Ethic code", "", "Body B", "",
        "## II. NEXT PART", "", "### 3. Ethic code", "", "Body C",
    ])
    out = dedupe_headings(md)
    assert out.count("## I. ETHICS") == 1
    assert out.count("Ethic code") == 2  # mở lại dưới phần II là tiêu đề mới, không phải lặp
    assert "Ethical considerations" in out and out.count("Ethical considerations") == 1
    assert "##### 3.2.2. Professional competence" in out and "3.2 3.2.2" not in out
    assert "Body A" in out and "Body B" in out and "Body C" in out
