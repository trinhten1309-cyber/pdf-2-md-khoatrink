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
