from pathlib import Path

from conftest import make_scan_pdf, make_text_pdf

from pdf2md.batching import done_batch_dirs, plan_batches, run_batches
from pdf2md.engines import get_engine
from pdf2md.router import route, text_quality


def test_text_quality():
    assert text_quality("Audit evidence and materiality") > 0.8
    assert text_quality("%%$#@ ¤¤ ### 123 ~~") < 0.3
    assert text_quality("") == 0.0


def test_route_text_pdf(tmp_path):
    d = route(make_text_pdf(tmp_path / "a.pdf"))
    assert d.kind == "pdf" and d.force_ocr is False and d.total_pages == 5


def test_route_scan_pdf(tmp_path):
    d = route(make_scan_pdf(tmp_path / "s.pdf", tmp_path))
    assert d.kind == "pdf" and d.force_ocr is True


def test_route_office_and_force():
    assert route(Path("x.docx")).kind == "office"
    assert route(Path("x.EPUB")).kind == "office"


def test_plan_batches():
    b = plan_batches(924, 50)
    assert len(b) == 19
    assert (b[0].first, b[0].last) == (0, 49)
    assert (b[-1].first, b[-1].last) == (900, 923)
    assert b[0].name == "batch001_p0001-0050"


def test_plan_batches_pages_subset():
    b = plan_batches(100, 2, pages=[4, 5, 6, 10, 50])
    assert [(x.first, x.last) for x in b] == [(4, 5), (6, 6), (10, 10), (50, 50)]


def test_run_batches_skip_and_resume(tmp_path):
    pdf = make_text_pdf(tmp_path / "a.pdf", 6)
    engine = get_engine("fake", fail_on=2)
    batches = plan_batches(6, 2)
    runs = run_batches(engine, pdf, batches, tmp_path / "w", force_ocr=False, gpus=0)
    assert [r["status"] for r in runs] == ["done", "error", "done"]
    assert len(done_batch_dirs(tmp_path / "w")) == 2
    assert (tmp_path / "w" / "_logs" / "batch002_p0003-0004.log").exists()
    # chạy lại: batch đã xong được bỏ qua, batch lỗi chạy lại
    engine.options["fail_on"] = None
    runs = run_batches(engine, pdf, batches, tmp_path / "w", force_ocr=False, gpus=0)
    assert [r["status"] for r in runs] == ["skipped", "done", "skipped"]
    assert len(done_batch_dirs(tmp_path / "w")) == 3
    assert not list((tmp_path / "w" / "batches").glob("*.partial"))


def test_run_batches_two_gpus(tmp_path):
    from conftest import FakeEngine

    pdf = make_text_pdf(tmp_path / "a.pdf", 8)
    runs = run_batches(get_engine("fake"), pdf, plan_batches(8, 2), tmp_path / "w", False, gpus=2)
    assert [r["status"] for r in runs] == ["done"] * 4
    gpu_of = {first: gpu for first, _, gpu in FakeEngine.calls}
    assert gpu_of == {0: "0", 2: "1", 4: "0", 6: "1"}


def test_done_batch_dirs_skips_overlapping_trial_batches(tmp_path):
    # Chạy thử `--pages 1-5` rồi chạy cả sách vào cùng thư mục: không được gộp trang 1–5 hai lần.
    bd = tmp_path / "w" / "batches"
    for name in ("batch001_p0001-0005", "batch001_p0001-0050", "batch002_p0051-0100",
                 "batch001_p0120-0121", "batch003_p0101-0110.partial"):
        (bd / name).mkdir(parents=True)
        if not name.endswith(".partial"):
            (bd / name / "DONE").write_text("1\n")
    names = [p.name for p in done_batch_dirs(tmp_path / "w")]
    assert names == ["batch001_p0001-0050", "batch002_p0051-0100", "batch001_p0120-0121"]


def test_plan_batches_splits_mixed_files_by_page_kind():
    b = plan_batches(10, 4, ocr_pages=[3, 4, 5, 9])
    assert [(x.first, x.last, x.ocr) for x in b] == [(0, 2, False), (3, 5, True), (6, 8, False), (9, 9, True)]
    assert b[1].name.endswith("_ocr") and not b[0].name.endswith("_ocr")


def test_route_finds_image_only_pages_in_a_mixed_pdf(tmp_path):
    import pytest
    pytest.importorskip("pypdfium2")
    pymupdf = pytest.importorskip("pymupdf")
    from pdf2md.router import route

    src = pymupdf.open()
    p = src.new_page()
    p.insert_text((72, 72), "This page has a real text layer with enough words to be read. " * 3)
    pix = p.get_pixmap(dpi=72)
    img = src.new_page()  # trang scan: chỉ một ảnh phủ cả trang, không có lớp chữ
    img.insert_image(img.rect, stream=pix.tobytes("png"))
    src.new_page()  # trang trắng: không cần OCR
    pdf = tmp_path / "mixed.pdf"
    src.save(pdf)
    d = route(pdf)
    assert d.ocr_pages == [1] and not d.force_ocr and "lẫn" in d.reason


def test_mineru_marks_low_confidence_ocr_lines():
    from pdf2md.engines.mineru import content_list_to_markdown, low_confidence_spans

    middle = {"pdf_info": [{"page_idx": 0, "para_blocks": [{"type": "text", "lines": [
        {"spans": [{"type": "text", "content": "Revenue was $1,2O0 in 20X1", "score": 0.71}]},
        {"spans": [{"type": "text", "content": "Fair value hierarchy", "score": 0.99}]}]}]}]}
    low = low_confidence_spans(middle, 0.9)
    assert low == {0: ["Revenue was $1,2O0 in 20X1"]}
    items = [{"type": "text", "page_idx": 0, "text": "Fair value hierarchy Revenue was $1,2O0 in 20X1"}]
    md, _ = content_list_to_markdown(items, 0, 0, low)
    assert "==Revenue was $1,2O0 in 20X1==" in md and "==Fair value" not in md
