"""Ghép các bước 0–5 (PLAN mục 4)."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from .batching import done_batch_dirs, plan_batches, run_batches
from .config import load_overrides
from .engines import get_engine
from .figures.convert import VLMLoadError, load_results, process_figures
from .merge import collect, load_figures, render
from .report import build_report, write_summary_json
from .router import route


def paths(cfg: dict) -> tuple[Path, Path, str]:
    src = Path(cfg["input_pdf"]) if cfg.get("input_pdf") else None
    output_dir = Path(cfg["output_dir"])
    name = cfg.get("book_name") or (src.stem if src else "book")
    return output_dir, output_dir / "_work", name


_START = time.time()


def deadline(cfg: dict) -> float | None:
    """time_budget_hours: thời gian tối đa tính từ lúc nạp module (≈ đầu phiên)."""
    hours = cfg.get("time_budget_hours")
    return _START + float(hours) * 3600 if hours else None


def default_vlm_factory(cfg: dict):
    fcfg = cfg["figures"]

    def make():
        from .figures.vlm import QwenVL
        return QwenVL(fcfg["vlm"], dtype=fcfg.get("vlm_dtype", "float16"))
    return make


def step_ocr(cfg: dict, pages: list[int] | None = None) -> list[dict]:
    """Bước 0–2: router + chia batch + engine. Trả kết quả từng batch."""
    src = Path(cfg["input_pdf"])
    output_dir, work, _ = paths(cfg)
    decision = route(src, cfg["ocr"])
    print(f"Router: {decision.reason}", flush=True)
    if decision.kind == "office":
        from .office import convert_office
        bdir = work / "batches" / "batch001_office"
        if bdir.exists():
            shutil.rmtree(bdir)
        convert_office(src, bdir)
        return [{"batch": bdir.name, "status": "done", "seconds": 0.0}]
    engine = get_engine(cfg["engine"], **(cfg.get("engine_options") or {}))
    batches = plan_batches(decision.total_pages, int(cfg["pages_per_batch"]), pages, decision.ocr_pages)
    ocr_pages = list(range(decision.total_pages)) if decision.force_ocr else (decision.ocr_pages or [])
    work.mkdir(parents=True, exist_ok=True)
    (work / "ocr_pages.json").write_text(json.dumps(ocr_pages), encoding="utf-8")  # trang không có lớp chữ
    print(f"Engine {engine.name}: {decision.total_pages} trang → {len(batches)} batch", flush=True)
    ocr_src = src
    prep = cfg.get("scan_prep", {})
    if ocr_pages and prep.get("enabled", True):
        clean = work / "scan_clean.pdf"
        if not clean.exists() or clean.stat().st_mtime < src.stat().st_mtime:
            from .scanprep import prepare_scan_pdf
            t = time.time()
            info = prepare_scan_pdf(src, ocr_pages, clean, int(prep.get("dpi", 300)), prep.get("deskew", True),
                                    prep.get("denoise", True), prep.get("contrast", True))
            print(f"Làm sạch {info['pages']} trang ảnh trong {time.time() - t:.0f}s; xoay thẳng: "
                  f"{info['rotated'] or 'không trang nào lệch'}", flush=True)
        ocr_src = clean
    runs = run_batches(engine, ocr_src, batches, work, decision.force_ocr, cfg.get("gpus", "auto"),
                       deadline(cfg))
    (work / "batch_runs.json").write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")
    deferred = [r for r in runs if r["status"] == "deferred"]
    if deferred:
        print(f"Hết thời gian: còn {len(deferred)} batch chưa chạy. Lưu kết quả rồi chạy phiên mới để làm tiếp.",
              flush=True)
    errs = [r for r in runs if r["status"] == "error"]
    if errs:
        print(f"CẢNH BÁO: {len(errs)} batch lỗi: {[r['batch'] for r in errs]}. "
              f"Chạy lại sẽ chỉ làm các batch chưa xong. Log ở {work / '_logs'}", flush=True)
    return runs


def step_collect(cfg: dict):
    output_dir, work, _ = paths(cfg)
    batch_dirs = done_batch_dirs(work)
    if not batch_dirs:
        raise SystemExit(f"Chưa có batch nào xong trong {work / 'batches'}")
    figures = collect(batch_dirs, output_dir, work, cfg)
    print(f"Gộp {len(batch_dirs)} batch, {len(figures)} hình", flush=True)
    return figures


def step_figures(cfg: dict, vlm_factory=None, only: set[str] | None = None, force: bool = False):
    output_dir, work, _ = paths(cfg)
    figures = load_figures(work)
    if not cfg["figures"]["enabled"]:
        return {}
    from .figures.signals import WordCounter
    counter = WordCounter()
    print(f"Đếm chữ trong hình bằng: {counter.backend or 'không có (tín hiệu 2 = không đo được)'}", flush=True)
    return process_figures(figures, output_dir, work, cfg, vlm_factory or default_vlm_factory(cfg),
                           overrides=load_overrides(cfg.get("overrides")), only=only, force=force,
                           word_counter=counter, deadline=deadline(cfg))


def step_slides(cfg: dict, vlm_factory=None, word_counter=None):
    """Bước 3f: chép lại cả slide cho các trang có sơ đồ/bảng/biểu đồ (xem figures/slides.py)."""
    from .figures.slides import process_slides

    output_dir, work, _ = paths(cfg)
    if not cfg["figures"]["enabled"] or not cfg.get("slides", {}).get("enabled", True):
        return {}
    if word_counter is None:
        from .figures.signals import WordCounter
        word_counter = WordCounter()
    factory = vlm_factory or default_vlm_factory(cfg)
    box: list = []

    def get_vlm():
        if not box:
            print("Đang nạp VLM…", flush=True)
            box.append(factory())
        return box[0]

    return process_slides(cfg, load_figures(work), load_results(work), output_dir, work, get_vlm,
                          word_counter, deadline(cfg))


def step_layout(cfg: dict):
    """Bước 3f-a: clone bố cục sơ đồ/bảng thành bảng HTML từ lớp vector PDF (CPU, không VLM)."""
    from .figures.layout import process_layouts

    output_dir, work, _ = paths(cfg)
    if not cfg["figures"]["enabled"]:
        return {}
    return process_layouts(cfg, load_figures(work), load_results(work), output_dir, work)


def step_render(cfg: dict) -> tuple[Path, Path]:
    from .figures.layout import good_layouts
    from .figures.slides import load_slides

    output_dir, work, name = paths(cfg)
    results = load_results(work) if cfg["figures"]["enabled"] else {}
    slides = load_slides(work) if cfg["figures"]["enabled"] and cfg.get("slides", {}).get("enabled", True) else {}
    layouts = good_layouts(work) if cfg["figures"]["enabled"] and cfg.get("layout", {}).get("enabled", True) else {}
    book = render(work, output_dir, cfg, results, name, slides, layouts)
    figures = load_figures(work)
    runs_file = work / "batch_runs.json"
    runs = json.loads(runs_file.read_text(encoding="utf-8")) if runs_file.exists() else None
    report = build_report(figures, results, output_dir / "report.html", name, runs)
    write_summary_json(figures, results, work / "figures_summary.json")
    print(f"Xong: {book}\nBáo cáo: {report}", flush=True)
    return book, report


def run_all(cfg: dict, vlm_factory=None, pages: list[int] | None = None) -> tuple[Path, Path]:
    step_ocr(cfg, pages)
    step_collect(cfg)
    if cfg["figures"]["enabled"]:
        # Một VLM dùng chung cho bước hình và bước chép lại slide (nạp 8B trên 2×T4 mất vài phút).
        base = vlm_factory or default_vlm_factory(cfg)
        box: list = []

        def vlm_factory():
            if not box:
                box.append(base())
            return box[0]
    try:
        step_figures(cfg, vlm_factory)
        step_layout(cfg)
        step_slides(cfg, vlm_factory)
    except VLMLoadError as exc:
        # Vẫn dựng sách (hình chưa xử lý giữ nguyên ảnh) để không mất kết quả OCR của phiên này.
        print(f"CẢNH BÁO: {exc}. Bỏ qua bước hình; sửa lỗi rồi chạy lại `figures` và `render`.", flush=True)
    return step_render(cfg)


def make_zip(cfg: dict, include_work: bool = False) -> Path:
    """Nén kết quả để tải về từ Kaggle (/kaggle/working)."""
    output_dir, work, name = paths(cfg)
    tmp = output_dir.parent / f"{name}__zip"
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(output_dir, tmp, ignore=None if include_work else shutil.ignore_patterns("_work"))
    archive = shutil.make_archive(str(output_dir.parent / name), "zip", tmp)
    shutil.rmtree(tmp)
    return Path(archive)
