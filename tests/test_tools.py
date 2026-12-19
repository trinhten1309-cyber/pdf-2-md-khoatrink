import json

import yaml
from conftest import make_text_pdf
from test_pipeline import fake_vlm_fn, make_cfg

from pdf2md import pipeline
from pdf2md.__main__ import parse_pages
from pdf2md.figures.vlm import ScriptedVLM
from pdf2md.tools import compare, eval_figures, samples


def test_parse_pages():
    assert parse_pages("1-3,10, 12") == [0, 1, 2, 9, 11]
    assert parse_pages(None) is None


def test_samples_extract_and_suggest(tmp_path):
    pdf = make_text_pdf(tmp_path / "a.pdf", 8)
    out = samples.extract(pdf, [1, 5, 6], tmp_path / "s" / "sample.pdf")
    from pypdf import PdfReader
    assert len(PdfReader(str(out)).pages) == 3
    assert json.loads((tmp_path / "s" / "sample_map.json").read_text()) == {"0": 1, "1": 5, "2": 6}
    index = samples.suggest(pdf, tmp_path / "sug", per_kind=3)
    assert "PDF p." in index.read_text() and len(list((tmp_path / "sug" / "thumbs").glob("*.jpg"))) == 8


def test_compare(tmp_path):
    cfg = make_cfg(tmp_path)
    pipeline.step_ocr(cfg)
    (tmp_path / "checklist.yaml").write_text(yaml.safe_dump({"pages": [
        {"page": 3, "kind": "text", "expect": {"contains": ["Body text for page 3"], "headings": ["Section 3"],
                                               "images": 1}},
        {"page": 4, "kind": "table", "expect": {"tables": 1}},
    ]}))
    ref = tmp_path / "ref"
    ref.mkdir()
    (ref / "p0003.md").write_text("Section 3\nBody text for page 3 about audit information and evidence.")
    md = compare.compare({"fake": tmp_path / "out"}, tmp_path / "checklist.yaml", None, ref)
    assert "| fake | 6 |" in md and "| 1/2 |" in md
    assert "p.4 (table): tables: 0 < 1" in md


def test_eval_figures(tmp_path):
    cfg = make_cfg(tmp_path)
    pipeline.run_all(cfg, vlm_factory=lambda: ScriptedVLM(fake_vlm_fn()))
    results = eval_figures.load_results(tmp_path / "out" / "_work")
    labels = {"fig_p001_01": "photo", "fig_p002_01": "diagram", "fig_p003_01": "table"}
    ev = eval_figures.evaluate(labels, results)
    assert ev["dangerous"] == ["fig_p003_01"]   # bảng bị nhầm thành ảnh chụp → phải báo
    assert ev["photo_recall"] == 1.0
    # Dò ngưỡng: bộ ngưỡng xếp đầu luôn ưu tiên 0 nhầm nguy hiểm (kể cả phải hy sinh tỉ lệ bắt ảnh chụp)
    rows = eval_figures.tune(labels, results)
    assert rows[0][0] == 0
    assert all(r[0] >= rows[0][0] for r in rows)


def test_label_template(tmp_path):
    cfg = make_cfg(tmp_path)
    pipeline.run_all(cfg, vlm_factory=lambda: ScriptedVLM(fake_vlm_fn()))
    out = eval_figures.write_template(tmp_path / "out" / "_work", tmp_path / "labels.yaml")
    data = yaml.safe_load(out.read_text())
    assert data["fig_p001_01"] == "photo" and data["fig_p002_01"] == "diagram"


def test_time_budget_defers(tmp_path):
    from pdf2md.batching import plan_batches, run_batches
    from pdf2md.engines import get_engine

    pdf = make_text_pdf(tmp_path / "a.pdf", 4)
    runs = run_batches(get_engine("fake"), pdf, plan_batches(4, 2), tmp_path / "w", False, gpus=0,
                       deadline=0.0)
    assert [r["status"] for r in runs] == ["deferred", "deferred"]


def test_mineru_drops_empty_notes_table():
    from pdf2md.engines.mineru import content_list_to_markdown, table_is_empty

    notes = "<table><tr><td>Your Notes</td></tr>" + "<tr><td></td></tr>" * 12 + "</table>"
    real = "<table><tr><td>Year</td><td>Liability</td></tr><tr><td>1</td><td>7,860</td></tr></table>"
    assert table_is_empty(notes) and not table_is_empty(real)
    md, _ = content_list_to_markdown([{"type": "table", "table_body": notes, "page_idx": 0},
                                      {"type": "table", "table_body": real, "page_idx": 0}], 0, 0)
    assert "Your Notes" not in md and "7,860" in md


def test_fidelity_scores_pages():
    from pdf2md.tools.fidelity import report, score, split_book

    md = ('<div align="right"><sub>— PDF p.1 —</sub></div>\n\nDr Land 2,500 Cr Goodwill 1,600\n\n'
          '<div align="right"><sub>— Trang 7 (PDF p.2) —</sub></div>\n\nOnly part 9,999\n')
    pages = split_book(md)
    assert set(pages) == {0, 1}
    rows = score(["130 Dr Land 2,500\nCr Goodwill 1,600", "Only part of the text 1,234"], pages)
    assert rows[0]["coverage"] == 1.0 and rows[0]["invented"] == []
    assert rows[1]["coverage"] < 0.9 and rows[1]["invented"] == ["9999"]
    assert "| 2 |" in report(rows)
