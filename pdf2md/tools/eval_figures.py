"""Giai đoạn 2 – Đánh giá bộ phân loại hình và chỉnh ngưỡng.

  python -m pdf2md.tools.eval_figures --work output/_work --labels samples/figure_labels.yaml

`figure_labels.yaml` gán nhãn tay: `fig_p057_03: diagram` (table|formula|diagram|chart|callout|photo).

Báo cáo:
  - Chỉ tiêu BẮT BUỘC: số hình có cấu trúc bị gán nhầm thành ảnh chụp (phải = 0).
  - Tỉ lệ bắt được ảnh chụp (càng cao càng tốt, nhưng không bắt buộc).
  - Ma trận nhầm lẫn, tỉ lệ chuyển đổi thành công theo loại.
  - `--tune`: dò lại ngưỡng tín hiệu 2–3 từ các tín hiệu đã lưu (không cần chạy lại VLM),
    chọn bộ ngưỡng không có nhầm nguy hiểm nào và bắt được nhiều ảnh chụp nhất.
"""
from __future__ import annotations

import argparse
import itertools
from collections import Counter
from pathlib import Path

import yaml

from ..figures.classify import classify
from ..figures.convert import load_results
from ..figures.signals import PHOTO_THRESHOLDS, ImageFeatures
from ..figures.types import CONVERTED, PHOTO


def evaluate(labels: dict[str, str], results: dict) -> dict:
    pairs = [(labels[k], results[k].kind) for k in labels if k in results]
    dangerous = [k for k in labels if k in results and labels[k] != PHOTO and results[k].kind == PHOTO]
    photos = [k for k in labels if labels[k] == PHOTO and k in results]
    caught = [k for k in photos if results[k].kind == PHOTO]
    conv = Counter()
    ok = Counter()
    for k, lab in labels.items():
        if k in results and lab != PHOTO:
            conv[lab] += 1
            ok[lab] += results[k].status == CONVERTED
    return {
        "n": len(pairs),
        "dangerous": dangerous,
        "photo_recall": (len(caught) / len(photos)) if photos else None,
        "confusion": Counter(pairs),
        "conversion": {k: (ok[k], conv[k]) for k in conv},
        "missing": [k for k in labels if k not in results],
    }


def reclassify(results: dict, thresholds: dict, min_words: int, missing: str) -> dict[str, str]:
    out = {}
    for k, r in results.items():
        s = r.signals or {}
        if r.source == "override" or "votes" not in s:
            continue
        feats = ImageFeatures(**s["features"]) if s.get("features") else None
        engine_vote = s["votes"].get("engine")
        etype = "Table" if engine_vote == "structured" else "Picture"
        c = classify(etype, s.get("words"), feats, s.get("checklist"), min_words=min_words,
                     missing_signal=missing, thresholds=thresholds)
        out[k] = c.kind
    return out


def tune(labels: dict[str, str], results: dict, missing: str = "disagree") -> list[tuple]:
    grid = {
        "min_colors": [100, 200, 400, 600, 900],
        "max_flat_ratio": [0.4, 0.55, 0.7, 0.85],
        "max_line_density": [0.005, 0.012, 0.02, 0.04],
        "strong_flat_ratio": [-1.0, 0.35],  # -1: tắt nhánh "ảnh chụp rõ ràng"
    }
    rows = []
    for mw in (3, 5, 8):
        for combo in itertools.product(*grid.values()):
            th = dict(zip(grid, combo))
            pred = reclassify(results, th, mw, missing)
            dangerous = sum(1 for k, lab in labels.items() if lab != PHOTO and pred.get(k) == PHOTO)
            photos = [k for k, lab in labels.items() if lab == PHOTO and k in pred]
            recall = sum(pred[k] == PHOTO for k in photos) / len(photos) if photos else 0.0
            rows.append((dangerous, -recall, mw, th))
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def write_template(work: Path, out: Path) -> Path:
    """Tạo file nhãn mẫu: mỗi hình một dòng, điền sẵn dự đoán hiện tại để sửa tay."""
    from ..merge import load_figures

    results = load_results(work)
    lines = ["# Gán nhãn tay cho bộ hình mẫu (Giai đoạn 2). Sửa giá trị cho đúng với hình thật.",
             "# Loại: table | formula | diagram | chart | callout | photo", ""]
    for f in load_figures(work):
        r = results.get(f.id)
        guess = r.kind if r and r.kind != "keep_image" else "diagram"
        lines.append(f"{f.id}: {guess}    # PDF p.{f.page + 1}, engine={f.engine_type}, ảnh: {f.image}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="pdf2md.tools.eval_figures")
    ap.add_argument("--work", required=True, help="thư mục _work của lần chạy")
    ap.add_argument("--labels", default="samples/figure_labels.yaml")
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--template", help="chỉ tạo file nhãn mẫu tại đường dẫn này rồi thoát")
    a = ap.parse_args(argv)
    if a.template:
        print(write_template(Path(a.work), Path(a.template)))
        return
    labels = {str(k): str(v) for k, v in (yaml.safe_load(Path(a.labels).read_text(encoding="utf-8")) or {}).items()}
    results = load_results(Path(a.work))
    ev = evaluate(labels, results)
    print(f"Đã gán nhãn: {len(labels)}, có kết quả: {ev['n']}, thiếu: {len(ev['missing'])}")
    flag = "ĐẠT" if not ev["dangerous"] else "KHÔNG ĐẠT"
    print(f"[{flag}] Hình có cấu trúc bị nhầm thành ảnh chụp: {len(ev['dangerous'])} {ev['dangerous']}")
    if ev["photo_recall"] is not None:
        print(f"Tỉ lệ bắt được ảnh chụp: {ev['photo_recall']:.0%}")
    print("Ma trận (nhãn tay → dự đoán):")
    for (lab, pred), n in sorted(ev["confusion"].items()):
        print(f"  {lab:8s} → {pred:10s} {n}")
    print("Chuyển đổi thành công theo loại:")
    for k, (ok, n) in sorted(ev["conversion"].items()):
        print(f"  {k:8s} {ok}/{n}")
    if a.tune:
        print(f"\nNgưỡng hiện tại: {PHOTO_THRESHOLDS}")
        print("Top 5 bộ ngưỡng (nhầm nguy hiểm, tỉ lệ bắt ảnh chụp, photo_min_words, ngưỡng):")
        for d, r, mw, th in tune(labels, results)[:5]:
            print(f"  {d}  {-r:.0%}  {mw}  {th}")


if __name__ == "__main__":
    main()
