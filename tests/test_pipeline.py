import json
import re
import subprocess

import yaml
from conftest import make_diagram, make_text_pdf

from pdf2md import pipeline
from pdf2md.config import load_config
from pdf2md.engines.marker import collect_marker_output, normalize_marker_markdown
from pdf2md.engines.mineru import content_list_to_markdown
from pdf2md.figures.vlm import ScriptedVLM

CHECK_PHOTO = '{"has_text": false, "has_grid": false, "has_boxes_arrows": false, "has_axes": false, "is_real_photo": true}'
CHECK_DIAG = '{"has_text": true, "has_grid": false, "has_boxes_arrows": true, "has_axes": false, "is_real_photo": false}'


def fake_vlm_fn(bad_first=False):
    state = {"n": 0}

    def fn(image, prompt):
        is_diagram = int(re.search(r"fig_p(\d+)", image).group(1)) % 2 == 0  # trang PDF chẵn (từ 1) = sơ đồ
        if "true or false" in prompt:
            return CHECK_DIAG if is_diagram else CHECK_PHOTO
        if "photograph" in prompt:
            return "Một khu vườn nhiều màu sắc."
        if "Mermaid" in prompt or "rejected" in prompt:
            state["n"] += 1
            if bad_first and state["n"] == 1:
                return "```mermaid\nA --> B\n```"  # thiếu dòng loại sơ đồ → bị từ chối
            return '```mermaid\nflowchart LR\nA["Step 1"] --> B["Step 2"] --> C["Step 3"]\n```'
        return "```html\n<table><tr><td>x</td></tr></table>\n```"
    return fn


def make_cfg(tmp_path, **kw):
    pdf = make_text_pdf(tmp_path / "book.pdf", 6)
    cfg = load_config(None, input_pdf=str(pdf), output_dir=str(tmp_path / "out"), engine="fake",
                      pages_per_batch=4, gpus=0, overrides=str(tmp_path / "overrides.yaml"), **kw)
    cfg["figures"]["missing_signal"] = "disagree"
    cfg["slides"]["enabled"] = kw.get("slides", {}).get("enabled", False) if "slides" in kw else False
    return cfg


def test_full_pipeline(tmp_path):
    cfg = make_cfg(tmp_path)
    vlm = ScriptedVLM(fake_vlm_fn(bad_first=True))
    book, report = pipeline.run_all(cfg, vlm_factory=lambda: vlm)
    md = book.read_text(encoding="utf-8")
    out = tmp_path / "out"

    # dấu trang có cả số in (= PDF − 2, đọc từ footer) và số PDF
    assert '<div align="right"><sub>— Trang ii (PDF p.2) —</sub></div>' in md
    assert '<div align="right"><sub>— Trang 1 (PDF p.3) —</sub></div>' in md
    assert '<div align="right"><sub>— Trang 4 (PDF p.6) —</sub></div>' in md
    # header lặp và dòng số trang đã bị xoá
    assert "AUDITING AND ASSURANCE |" not in md
    assert "information and evidence" in md  # nối từ bị gạch nối
    # sơ đồ → Mermaid + ảnh gốc trong callout gập; ảnh chụp → callout mô tả
    assert "```mermaid\nflowchart LR" in md
    assert "> [!quote]- Ảnh gốc (trang 1)\n> ![Ảnh gốc](assets/fig_p003_01.png)" in md
    assert "<details>" not in md
    assert "> [!info] Ảnh minh hoạ (" in md and "> Một khu vườn nhiều màu sắc." in md
    assert "pdf2md:" not in md
    assert (out / "assets" / "fig_p001_01.png").exists()

    results = {p.stem: json.loads(p.read_text()) for p in (out / "_work/figures/results").glob("*.json")}
    assert len(results) == 6
    kinds = {k: v["kind"] for k, v in results.items()}
    assert kinds["fig_p002_01"] == "diagram" and kinds["fig_p001_01"] == "photo"
    # lần đầu Mermaid sai → thử lại 1 lần → đạt
    first_diag = results["fig_p002_01"]
    assert first_diag["status"] == "converted" and first_diag["attempts"] == 2

    rep = report.read_text(encoding="utf-8")
    assert "Ảnh đã mô tả bằng chữ (3)" in rep and "fig_p001_01" in rep

    # chạy lại: không gọi VLM nữa (đã lưu kết quả từng hình)
    n_calls = len(vlm.calls)
    pipeline.run_all(cfg, vlm_factory=lambda: vlm)
    assert len(vlm.calls) == n_calls

    # sửa tay: ảnh chụp p.1 thực ra là bảng → chỉ hình đó được xử lý lại
    (tmp_path / "overrides.yaml").write_text(yaml.safe_dump({"fig_p001_01": "table"}))
    pipeline.step_figures(cfg, vlm_factory=lambda: vlm)
    pipeline.step_render(cfg)
    assert len(vlm.calls) == n_calls + 1
    md = book.read_text(encoding="utf-8")
    assert "<table><tr><td>x</td></tr></table>" in md


def test_vlm_failure_keeps_image(tmp_path):
    cfg = make_cfg(tmp_path)

    def fn(image, prompt):
        if "true or false" in prompt:
            return CHECK_DIAG
        return "```mermaid\nnot a diagram\n```"

    book, _ = pipeline.run_all(cfg, vlm_factory=lambda: ScriptedVLM(fn))
    md = book.read_text(encoding="utf-8")
    assert "![fig_p002_01](assets/fig_p002_01.png)" in md
    res = json.loads((tmp_path / "out/_work/figures/results/fig_p002_01.json").read_text())
    # 2 lần sơ đồ + 1 lần chép chữ (callout) đều sai → giữ ảnh
    assert res["status"] == "failed" and res["attempts"] == 3 and len(res["errors"]) == 3


def test_photos_modes(tmp_path):
    cfg = make_cfg(tmp_path, photos="drop")
    book, _ = pipeline.run_all(cfg, vlm_factory=lambda: ScriptedVLM(fake_vlm_fn()))
    md = book.read_text(encoding="utf-8")
    assert "ảnh chụp đã bỏ" in md and "Ảnh minh hoạ" not in md
    cfg["photos"] = "base64"
    pipeline.step_render(cfg)
    assert "data:image/png;base64," in book.read_text(encoding="utf-8")


def test_figures_disabled(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["figures"]["enabled"] = False
    book, _ = pipeline.run_all(cfg, vlm_factory=lambda: (_ for _ in ()).throw(AssertionError("không nạp VLM")))
    assert "![fig_p001_01](assets/fig_p001_01.png)" in book.read_text(encoding="utf-8")


def test_zip(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["figures"]["enabled"] = False
    pipeline.run_all(cfg)
    z = pipeline.make_zip(cfg)
    assert z.exists() and z.suffix == ".zip"


# ------------------------------------------------------------------ adapter engine

def test_marker_normalize_absolute_and_relative():
    md = "{50}" + "-" * 48 + "\n\nA\n\n{51}" + "-" * 48 + "\n\nB"
    out, off = normalize_marker_markdown(md, 50, 99)
    assert off == 0 and "<!-- pdf2md:page 50 -->" in out and "<!-- pdf2md:page 51 -->" in out
    md = "{0}" + "-" * 48 + "\n\nA\n\n{1}" + "-" * 48 + "\n\nB"
    out, off = normalize_marker_markdown(md, 50, 99)
    assert off == 50 and "<!-- pdf2md:page 51 -->" in out


def test_marker_collect(tmp_path):
    raw = tmp_path / "raw" / "book"
    raw.mkdir(parents=True)
    make_diagram(raw / "_page_63_Figure_2.jpeg")
    (raw / "book.md").write_text("{63}" + "-" * 48 + "\n\nText\n\n![](_page_63_Figure_2.jpeg)\n")
    (raw / "book_meta.json").write_text("{}")
    out = tmp_path / "out"
    out.mkdir()
    collect_marker_output(tmp_path / "raw", out, 60, 69)
    md = (out / "batch.md").read_text()
    assert "<!-- pdf2md:page 63 -->" in md and "![](images/_page_63_Figure_2.jpeg)" in md
    blocks = json.loads((out / "blocks.json").read_text())
    assert blocks[0]["page"] == 63 and blocks[0]["type"] == "Figure"


def test_mineru_content_list():
    items = [
        {"type": "text", "text": "Audit risk", "text_level": 1, "page_idx": 0},
        {"type": "text", "text": "Body", "page_idx": 0},
        {"type": "image", "img_path": "images/abc.jpg", "image_caption": ["Figure 1"], "page_idx": 1},
        {"type": "table", "table_body": "<table><tr><td>1</td></tr></table>", "page_idx": 1},
        {"type": "equation", "text": "$$a=b$$", "page_idx": 1},
    ]
    md, blocks = content_list_to_markdown(items, 100, 149)
    assert md.startswith("<!-- pdf2md:page 100 -->\n\n# Audit risk")
    assert "<!-- pdf2md:page 101 -->" in md and "![](images/abc.jpg)" in md and "<table>" in md
    assert blocks[0].page == 101 and blocks[0].type == "Picture"


def test_office_docx(tmp_path):
    src_md = tmp_path / "in.md"
    make_diagram(tmp_path / "d.png")
    src_md.write_text("# Title\n\nHello world.\n\n![diagram](d.png)\n")
    docx = tmp_path / "doc.docx"
    subprocess.run(["pandoc", str(src_md), "-o", str(docx), f"--resource-path={tmp_path}"], check=True)
    cfg = load_config(None, input_pdf=str(docx), output_dir=str(tmp_path / "out"))
    cfg["figures"]["enabled"] = False
    book, _ = pipeline.run_all(cfg)
    md = book.read_text(encoding="utf-8")
    assert "# Title" in md and "Hello world." in md
    assert re.search(r"!\[fig_p001_01\]\(assets/fig_p001_01\.png\)", md)
    assert "PDF p." not in md


def test_slide_pages_rewritten_and_failed_slide_keeps_image(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["slides"]["enabled"] = True
    base = fake_vlm_fn()

    def fn(image, prompt):
        if "Rewrite the ENTIRE page" in prompt:
            if "slide_p0004" in image:  # trang 4: VLM thêm chữ không có trên trang → không dùng
                return "```markdown\n## Bịa\nCentral Node invented heading words here\n```"
            text = re.search(r"<<<\n(.*?)\n>>>", prompt, re.S).group(1)
            return "```markdown\n## Slide\n" + text + "\n```"
        return base(image, prompt)

    book, _ = pipeline.run_all(cfg, vlm_factory=lambda: ScriptedVLM(fn))
    md = book.read_text(encoding="utf-8")
    slides = {int(p.stem): json.loads(p.read_text()) for p in (tmp_path / "out/_work/slides").glob("*.json")}
    assert slides and all(v["image"].startswith("assets/slide_p") for v in slides.values())
    ok = [i for i, v in slides.items() if v["status"] == "converted"]
    bad = [i for i, v in slides.items() if v["status"] != "converted"]
    assert ok and bad == [3]
    assert "Ảnh gốc (slide PDF p." in md and "## Slide" in md
    assert "fig_p002_01" not in md  # trang 2 chép lại cả slide: bỏ hình rời
    assert "Bản chuyển tự động (PDF p.4" in md or "Bản chuyển tự động (trang" in md  # trang 4: ảnh + bản gập
