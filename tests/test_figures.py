import pytest
from conftest import make_diagram, make_photo, make_table

from pdf2md.figures.classify import classify, decide_photo
from pdf2md.figures.signals import count_words, features_look_like_photo, image_features
from pdf2md.figures.types import CALLOUT, CHART, DIAGRAM, FORMULA, PHOTO, TABLE
from pdf2md.figures.validate import validate_callout, validate_html, validate_latex, validate_mermaid
from pdf2md.figures.vlm import extract_code, parse_checklist

PHOTO_CL = {"has_text": False, "has_grid": False, "has_boxes_arrows": False, "has_axes": False,
            "is_real_photo": True}


def test_features(tmp_path):
    photo = image_features(make_photo(tmp_path / "p.png"))
    diag = image_features(make_diagram(tmp_path / "d.png"))
    table = image_features(make_table(tmp_path / "t.png"))
    assert features_look_like_photo(photo)
    assert not features_look_like_photo(diag)
    assert not features_look_like_photo(table)
    assert table.line_density > diag.line_density > photo.line_density


def test_count_words():
    assert count_words("Audit risk = Inherent risk × Control risk") == 6
    assert count_words("") == 0
    assert count_words(None) is None


def test_decide_photo_requires_all_signals():
    allp = {"engine": "photo", "words": "photo", "features": "photo", "vlm": "photo"}
    assert decide_photo(allp)
    for k in allp:
        assert not decide_photo({**allp, k: "structured"})
        assert not decide_photo({**allp, k: "missing"}, "disagree")
        assert decide_photo({**allp, k: "missing"}, "abstain")
    assert not decide_photo({"engine": "photo", "words": "missing", "features": "missing", "vlm": "missing"},
                            "abstain")


def test_classify_paths(tmp_path):
    pf = image_features(make_photo(tmp_path / "p.png"))
    df = image_features(make_diagram(tmp_path / "d.png"))
    assert classify("Picture", 0, pf, PHOTO_CL).kind == PHOTO
    # Engine gắn nhãn Table: không bao giờ là ảnh chụp
    assert classify("Table", 0, pf, PHOTO_CL).kind == TABLE
    assert classify("Equation", 0, pf, PHOTO_CL).kind == FORMULA
    # Có chữ trong hình → không phải ảnh chụp
    assert classify("Picture", 9, pf, PHOTO_CL).kind != PHOTO
    # Đặc trưng ảnh giống sơ đồ → không phải ảnh chụp
    assert classify("Picture", 0, df, PHOTO_CL).kind != PHOTO
    # Không hỏi được VLM → mặc định an toàn
    assert classify("Picture", 0, pf, None).kind == DIAGRAM
    cl = dict(PHOTO_CL, is_real_photo=False)
    assert classify("Figure", 20, df, dict(cl, has_boxes_arrows=True)).kind == DIAGRAM
    assert classify("Figure", 20, df, dict(cl, has_axes=True)).kind == CHART
    assert classify("Figure", 20, df, dict(cl, has_grid=True)).kind == TABLE
    assert classify("Figure", 20, df, dict(cl, has_text=True)).kind == CALLOUT


def test_parse_checklist():
    ans = 'Sure: {"has_text": true, "has_grid": "false", "has_boxes_arrows": false, "has_axes": false, "is_real_photo": false}'
    assert parse_checklist(ans)["has_text"] is True
    assert parse_checklist(ans)["has_grid"] is False
    assert parse_checklist("no json") is None
    assert parse_checklist('{"has_text": true}') is None


def test_extract_code():
    assert extract_code("Here:\n```html\n<table></table>\n```\nbye") == ("html", "<table></table>")
    assert extract_code("```mermaid\nflowchart TD\nA-->B\n```") == ("mermaid", "flowchart TD\nA-->B")
    assert extract_code("plain") == ("", "plain")


@pytest.mark.parametrize("html,ok", [
    ("<table><tr><td>a</td><td>b</td></tr></table>", True),
    ("<table><tr><td>a<td>b</tr></table>", True),                      # td/tr đóng ngầm
    ("<table>\n<tr><td>a</td></tr>\n\n</table>", False),               # dòng trống
    ("<table><tr><td>a</td></tr>", False),                             # thiếu </table>
    ("<div><script>x()</script></div>", False),
    ("<div onclick='x'>a</div>", False),
])
def test_validate_html(html, ok):
    assert validate_html(html)[0] is ok


def test_validate_html_requires_table():
    assert not validate_html("<p>trend</p>", require="table")[0]


def test_validate_mermaid_basic(monkeypatch):
    monkeypatch.setenv("PDF2MD_MMDC", "")
    from pdf2md.figures import validate as v
    v._mmdc.cache_clear()
    monkeypatch.setattr(v.shutil, "which", lambda _: None)
    assert validate_mermaid('flowchart TD\nA["Plan"] --> B["Do"]')[0]
    assert not validate_mermaid("A --> B")[0]
    assert not validate_mermaid('flowchart TD\nA["Plan --> B')[0]
    v._mmdc.cache_clear()


def test_validate_latex():
    assert validate_latex(r"\text{AR} = \text{IR} \times \text{CR} \times \text{DR}")[0]
    assert validate_latex(r"\begin{aligned} a &= b \\ c &= d \end{aligned}")[0]
    assert not validate_latex(r"\frac{a}{b")[0]
    assert not validate_latex(r"\begin{aligned} a \end{array}")[0]


def test_validate_callout():
    assert validate_callout("> [!note] Key term\n> Materiality is…")[0]
    assert not validate_callout("Key term\n> x")[0]
    assert not validate_callout("> [!note] T\nmissing prefix")[0]


def _one_figure(tmp_path):
    from pdf2md.figures.types import Figure

    out = tmp_path / "out"
    (out / "assets").mkdir(parents=True)
    make_diagram(out / "assets" / "fig_p001_01.png")
    return out, [Figure("fig_p001_01", 0, "Picture", "assets/fig_p001_01.png", words=12)]


def test_vlm_load_failure_stops_and_saves_nothing(tmp_path):
    from pdf2md.figures.convert import VLMLoadError, load_results, process_figures

    out, figs = _one_figure(tmp_path)
    work = tmp_path / "work"

    def broken():
        raise OSError("mất mạng khi tải model")

    with pytest.raises(VLMLoadError):
        process_figures(figs, out, work, {"figures": {}}, broken)
    assert load_results(work) == {}


def test_transient_error_is_retried_on_next_run(tmp_path):
    from pdf2md.figures.convert import load_results, process_figures
    from pdf2md.figures.vlm import ScriptedVLM

    out, figs = _one_figure(tmp_path)
    work = tmp_path / "work"

    def oom(image, prompt):
        raise RuntimeError("CUDA out of memory")

    res = process_figures(figs, out, work, {"figures": {}}, lambda: ScriptedVLM(oom))
    assert "fig_p001_01" not in res and load_results(work) == {}
    assert "CUDA out of memory" in (work / "figures" / "errors.jsonl").read_text(encoding="utf-8")

    def ok(image, prompt):
        if "has_text" in prompt:
            return '{"has_text": true, "has_grid": false, "has_boxes_arrows": true, "has_axes": false, ' \
                   '"is_real_photo": false}'
        return "```mermaid\nflowchart TD\n  A[Plan] --> B[Do]\n```"

    res = process_figures(figs, out, work, {"figures": {}}, lambda: ScriptedVLM(ok))
    assert "fig_p001_01" in load_results(work)


def test_tiny_images_are_decoration_without_vlm(tmp_path):
    from PIL import Image

    from pdf2md.figures.convert import process_figures
    from pdf2md.figures.types import DECOR, Figure

    out = tmp_path / "out"
    (out / "assets").mkdir(parents=True)
    Image.new("RGB", (80, 45), "red").save(out / "assets" / "fig_p001_01.png")  # logo nhỏ
    figs = [Figure("fig_p001_01", 0, "Picture", "assets/fig_p001_01.png")]

    def no_vlm():
        raise AssertionError("không được gọi VLM cho logo")

    res = process_figures(figs, out, tmp_path / "work", {"figures": {}}, no_vlm)
    assert res["fig_p001_01"].kind == DECOR


class _FakePages:
    def __init__(self, text, size=(453.0, 306.0)):
        self.text, self.size = text, size

    def get(self, page):
        return (*self.size, self.text)


PAGE_TEXT = ("130 Your Notes\nIII. IDENTIFIABLE ASSETS AND LIABILITIES ACQUIRED\nExample 7: Answer\nJournal:\n"
             "Dr Land 2,500\nDr Impairment loss (profit or loss) 600\nCr Goodwill (9,000 - 7,400) 1,600\n"
             "Cr Non-controlling interest (2,500 x 20%) 500\nCr Opening retained earnings 1,000\n"
             "Provisional accounting adjustments are made retrospectively within the measurement period "
             "when new information about facts and circumstances becomes available to the acquirer")


def test_full_page_figure_with_text_is_page(tmp_path):
    from PIL import Image

    from pdf2md.figures.convert import classify_by_size
    from pdf2md.figures.types import PAGE, Figure

    p = tmp_path / "page.png"
    Image.new("RGB", (1210, 817), "white").save(p)
    fig = Figure("fig_p001_01", 0, "Figure", "page.png")
    kind, info = classify_by_size(str(p), fig, {}, _FakePages(PAGE_TEXT))
    assert kind == PAGE and info["page_words"] >= 25
    kind, _ = classify_by_size(str(p), fig, {}, _FakePages("1 Your Notes WELCOME TO SBR"))  # bìa: ít chữ
    assert kind is None


def test_check_page_output_and_text_layer_fallback():
    from pdf2md.figures.convert import check_page_output, text_layer_markdown

    good = PAGE_TEXT.replace("130 Your Notes\n", "# ").replace("\n", "\n\n")
    assert check_page_output(good, PAGE_TEXT) == (True, "")
    ok, err = check_page_output(good.replace("1,600", "1,700"), PAGE_TEXT)
    assert not ok and "1700" in err
    ok, err = check_page_output("# III. IDENTIFIABLE ASSETS", PAGE_TEXT)
    assert not ok and "thiếu" in err
    md = text_layer_markdown(PAGE_TEXT)
    assert "Your Notes" not in md and "Dr Land 2,500" in md


def test_page_conversion_falls_back_to_text_layer(tmp_path):
    from pdf2md.figures.convert import convert_page
    from pdf2md.figures.types import CONVERTED, Figure, FigureResult
    from pdf2md.figures.vlm import ScriptedVLM

    fig = Figure("fig_p001_01", 0, "Figure", "page.png")
    res = FigureResult(id=fig.id, kind="page", status="kept")
    convert_page(ScriptedVLM(lambda i, p: "```markdown\n# Made up 9,999\n```"), "page.png", fig, PAGE_TEXT, 1, res)
    assert res.status == CONVERTED and res.signals["fallback"] == "text_layer" and "Dr Land" in res.output


def test_blank_ruled_lines_are_decoration_without_vlm(tmp_path):
    from PIL import Image, ImageDraw

    from pdf2md.figures.convert import process_figures
    from pdf2md.figures.types import DECOR, Figure

    out = tmp_path / "out"
    (out / "assets").mkdir(parents=True)
    im = Image.new("RGB", (470, 800), "white")  # khung "Your Notes": chỉ có dòng kẻ ngang
    d = ImageDraw.Draw(im)
    for y in range(40, 800, 35):
        d.line([(0, y), (470, y)], fill=(160, 160, 160), width=2)
    im.save(out / "assets" / "fig_p001_01.png")
    figs = [Figure("fig_p001_01", 0, "Picture", "assets/fig_p001_01.png", words=1)]

    def no_vlm():
        raise AssertionError("không được gọi VLM cho vùng dòng kẻ trống")

    res = process_figures(figs, out, tmp_path / "work", {"figures": {}}, no_vlm)
    assert res["fig_p001_01"].kind == DECOR and res["fig_p001_01"].signals["blank_lines"]


def test_thin_strip_is_decoration(tmp_path):
    from PIL import Image

    from pdf2md.figures.convert import classify_by_size
    from pdf2md.figures.types import DECOR, Figure

    p = tmp_path / "strip.png"
    Image.new("RGB", (900, 30), "white").save(p)
    kind, _ = classify_by_size(str(p), Figure("f", 0, "Picture", "strip.png"), {}, None)
    assert kind == DECOR


def test_textless_structured_figure_is_kept_without_conversion(tmp_path):
    from pdf2md.figures.convert import process_figures
    from pdf2md.figures.types import KEPT
    from pdf2md.figures.vlm import ScriptedVLM

    out, figs = _one_figure(tmp_path)
    figs[0].words = 0
    asked = []

    def vlm(image, prompt):
        asked.append(prompt)
        return '{"has_text": false, "has_grid": false, "has_boxes_arrows": true, "has_axes": false, ' \
               '"is_real_photo": false}'

    res = process_figures(figs, out, tmp_path / "work", {"figures": {}}, lambda: ScriptedVLM(vlm))
    r = res["fig_p001_01"]
    assert r.status == KEPT and r.kind != "photo" and len(asked) == 1  # chỉ hỏi checklist


def test_not_a_figure_answer_fails_and_token_budget():
    from pdf2md.figures.convert import convert_structured, token_budget
    from pdf2md.figures.types import FAILED, Figure, FigureResult
    from pdf2md.figures.vlm import ScriptedVLM

    assert token_budget("table", 0) == 384 and token_budget("table", 1000) == 4096
    assert token_budget("table", None) == 4096
    res = FigureResult(id="f", kind="diagram", status="kept")
    convert_structured(ScriptedVLM(lambda i, p: "```html\n<div>Not a diagram</div>\n```"), "x.png",
                       Figure("f", 0, "Picture", "x.png"), "diagram", 0, res, image_words=3)
    assert res.status == FAILED and "không có nội dung" in res.errors[0]


def test_busy_photo_with_straight_edges_counts_as_photo():
    from pdf2md.figures.signals import ImageFeatures, features_look_like_photo

    city = ImageFeatures(511, 217, 145, 0.22, 0.0129, False)  # ảnh bìa SBR: thành phố, nhiều cạnh thẳng
    assert features_look_like_photo(city)
    diagram = ImageFeatures(512, 232, 83, 0.79, 0.0, False)
    assert not features_look_like_photo(diagram)


def test_invented_numbers_and_placeholder_rejected():
    from pdf2md.figures.convert import convert_structured, invented_numbers, output_problem
    from pdf2md.figures.types import CONVERTED, FAILED, Figure, FigureResult
    from pdf2md.figures.vlm import ScriptedVLM

    ref = "01 If an associate uses policies 02 reporting dates 03 IFRS 10 $1,200"
    assert invented_numbers("<td>01</td><td>1200</td><td>IFRS 10</td>", ref) == []
    assert invented_numbers("<td>100</td><td>150</td><td>01</td>", ref) == ["100", "150"]
    assert invented_numbers('A["FV $26.6m"] --> B12["$28.44m"]', "Fairvalue $26.6m $28.44m") == []
    assert "mẫu" in output_problem("<p>One-sentence summary.</p><table></table>", None)
    assert output_problem("<table><tr><td>01</td></tr></table>", None) is None  # không OCR được → không kiểm

    fake = "```html\n<p>Trend.</p><table><tr><td>First</td><td>100</td></tr></table>\n```"
    good = "```html\n<p>Steps.</p><table><tr><td>01</td><td>If an associate uses policies</td></tr></table>\n```"
    answers = iter([fake, good])
    res = FigureResult(id="f", kind="chart", status="kept")
    convert_structured(ScriptedVLM(lambda i, p: next(answers)), "x.png", Figure("f", 0, "Picture", "x.png"),
                       "chart", 1, res, image_words=12, ref_text=ref)
    assert res.status == CONVERTED and "100" in res.errors[0] and "grounding" in res.signals["validators"]

    res = FigureResult(id="f", kind="chart", status="kept")
    convert_structured(ScriptedVLM(lambda i, p: fake), "x.png", Figure("f", 0, "Picture", "x.png"),
                       "chart", 1, res, image_words=12, ref_text=ref)
    assert res.status == FAILED  # vẫn bịa số sau khi thử lại → giữ ảnh


def test_cached_result_with_invented_numbers_is_redone(tmp_path):
    from pdf2md.figures.convert import cached_has_problem
    from pdf2md.figures.types import CONVERTED, Figure, FigureResult

    class FakeOCR:
        def text(self, path):
            return "01 02 03 equity method"

    fig = Figure("f", 0, "Picture", "x.png")
    bad = FigureResult(id="f", kind="chart", status=CONVERTED, output="<table><td>150</td></table>")
    ok = FigureResult(id="f", kind="chart", status=CONVERTED, output="<table><td>02</td></table>")
    assert cached_has_problem(fig, bad, tmp_path, FakeOCR(), None)
    assert cached_has_problem(fig, ok, tmp_path, FakeOCR(), None) is None
    assert cached_has_problem(fig, bad, tmp_path, None, None) is None


def test_fix_mermaid_nested_quotes():
    from pdf2md.figures.convert import fix_mermaid

    src = 'flowchart TD\n    A["What is the<br>\\"normal\\" level"] --> B["Revenue (\"organic\") growth"]'
    out = fix_mermaid(src)
    assert out.count('"') == 4 and "#quot;normal#quot;" in out and "#quot;organic#quot;" in out


def test_failed_diagram_falls_back_to_transcribed_callout():
    from pdf2md.figures.convert import convert_structured
    from pdf2md.figures.types import CONVERTED, Figure, FigureResult
    from pdf2md.figures.vlm import ScriptedVLM

    def vlm(image, prompt):
        if "Transcribe ALL" in prompt:
            return "```markdown\n> [!abstract] Inventory\n> - IAS 2 permits FIFO and weighted average\n```"
        return "```mermaid\nnot a diagram\n```"

    res = FigureResult(id="f", kind="diagram", status="kept")
    convert_structured(ScriptedVLM(vlm), "x.png", Figure("f", 0, "Picture", "x.png"), "diagram", 1, res,
                       image_words=40, ref_text="Inventory IAS 2 permits FIFO and weighted average")
    assert res.status == CONVERTED and res.format == "callout" and res.signals["fallback"] == "transcribe"


def test_invented_words_from_topic_knowledge_rejected():
    from pdf2md.figures.convert import invented_words, output_problem

    # p161 cả sách: hình chỉ có "Cost of PPE", VLM thêm thành phần giá gốc theo IAS 16 từ kiến thức của nó.
    code = 'flowchart TD\n  A["Cost of PPE"] -- "Includes" --> B["Direct costs of acquisition"]'
    assert {"acquisition", "direct"} <= set(invented_words(code, "CostofPPE is measured as the cash price"))
    assert "có chữ không có trong hình" in output_problem(code, "CostofPPE is measured as the cash price")
    # id nút, từ khoá Mermaid, câu tóm tắt biểu đồ và biến thể số nhiều không bị tính
    ok = 'flowchart LR\n  hasJointControl["Joint controls"] --> B["Assets"]\n  classDef x fill:#fff'
    assert invented_words(ok, "joint control asset") == []
    assert invented_words("<p>Revenue rises sharply.</p><table><tr><td>Revenue</td></tr></table>", "revenue") == []


def test_messy_pages_detects_hard_line_breaks():
    from pdf2md.figures.slides import messy_pages

    raw = ("<!-- pdf2md:page 0 -->\n\nNormal paragraph text.\n\n<!-- pdf2md:page 1 -->\n\n"
           + "".join(f"word{i}   \n" for i in range(8)))
    assert messy_pages(raw) == {1}


def test_clean_html_drops_styling_keeps_spans():
    from pdf2md.figures.convert import clean_html
    html = ('<table style="background:#f5d76e" class="x"><tr><td rowspan=\'4\' bgcolor="#fff" width="30%">'
            '<b style="color:#333">Initial cost of PPE</b></td><td colspan="2" align="center">Purchase price<br/>'
            '</td><td colspan="1">x</td></tr></table>')
    assert clean_html(html) == ('<table><tr><td rowspan="4"><b>Initial cost of PPE</b></td>'
                                '<td colspan="2">Purchase price<br/></td><td>x</td></tr></table>')


def test_summary_that_drops_most_image_words_is_rejected():
    from pdf2md.figures.convert import output_problem
    ocr = ("The new office building is a qualifying asset Because it takes a substantial period of time to get "
           "ready for its intended use An entity must capitalize borrowing costs That are directly attributable "
           "to the production of a qualifying asset Three events or transactions Commencement Suspension July")
    summary = ("<p>The new office building is a qualifying asset.</p><table><tr><th>Commencement</th>"
               "<th>Suspension</th></tr><tr><td>1 April</td><td>July</td></tr></table>")
    err = output_problem(summary, None, ocr)
    assert err and "thiếu" in err
    full = ocr.replace("Because", "— Because")
    assert output_problem(full, None, ocr) is None


def test_slide_problem_checks_scanned_pages_against_ocr_text():
    from pdf2md.figures.slides import slide_problem

    ocr = ("Fairvalue is the price that would be received tosell an asset in an orderly transaction "
           "between market participants at themeasurementdate 1,200")
    good = ("Fair value is the price that would be received to sell an asset in an orderly transaction "
            "between market participants at the measurement date. Amount 1,200.")
    assert slide_problem(good, "", ocr) is None
    short = "Fair value is the price."
    err = slide_problem(short, "", ocr)
    assert err and "OCR" in err


def test_lost_numbers_ignores_units_badges_and_a_digit_ocr_dropped():
    from pdf2md.figures.slides import lost_numbers

    # bản scan thật: Qwen bị loại oan vì "$'000", huy hiệu "01 02 03" và OCR đọc "$100,00" thay "$100,000"
    assert lost_numbers("Unit 1 $'000 $480 01 02 03 gain of $100,00", "Unit 1 $480 Step 1 2 3 gain of $100,000") == []
    assert lost_numbers("Interest 1,116 (1,208)", "Interest 1,116") == ["1208"]


def test_trouble_scan_pages_picks_tables_and_flagged_text():
    from pdf2md.figures.slides import trouble_scan_pages

    from pdf2md.engines.base import PAGE_MARK

    raw = "".join(PAGE_MARK.format(i) + "\n" + body + "\n" for i, body in
                  enumerate(["plain text", "<table><tr><td>1</td></tr></table>", "some ==garbled== words", "clean"]))
    assert trouble_scan_pages(raw, {0, 1, 2}, {}) == {1, 2}


def test_scan_number_ok_allows_units_standards_and_month_fractions_only():
    from pdf2md.figures.slides import scan_number_ok

    code = "($76m / 20 years x 6/12) to $74.1 million (under IAS 16) | $000 | 125"
    assert scan_number_ok("000", code) and scan_number_ok("16", code) and scan_number_ok("12", code)
    assert not scan_number_ok("125", code) and not scan_number_ok("20", code)
    assert not scan_number_ok("12", "Unit 12 costs $12")
    assert scan_number_ok("16", "revalued (under AS 16) to $80 million")  # p385: chữ I mờ


def test_slide_problem_finds_words_inside_glued_scan_ocr():
    from pdf2md.figures.slides import slide_problem

    ocr = ("An item of propertyplantandequipment measured under therevaluationmodel has a revalued carrying amount "
           "of $76 million at 1 January 20x1 and a remaining useful life of 20 years zero residual value fair")
    code = ("An item of property, plant and equipment measured under the revaluation model has a revalued carrying "
            "amount of $76 million at 1 January 20X1 and a remaining useful life of 20 years (zero residual value).")
    assert slide_problem(code, "", ocr) is None


def test_pad_markdown_tables_keeps_every_column():
    from pdf2md.figures.slides import pad_markdown_tables

    md = ("Intro\n\n| Fair value $000 | Present value $000 |\n|---|---|\n| At 1 January | 13,950 | (15,100) |\n"
          "| Cash | 480 | - |\n\nAfter")
    out = pad_markdown_tables(md)
    assert "| | Fair value $000 | Present value $000 |\n|---|---|---|\n| At 1 January | 13,950 | (15,100) |" in out
    assert out.startswith("Intro\n\n") and out.endswith("\n\nAfter")
    same = "| a | b |\n|---|---|\n| 1 | 2 |"
    assert pad_markdown_tables(same) == same
