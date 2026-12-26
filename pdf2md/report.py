"""Bước 5 – Báo cáo kiểm tra `report.html`.

- Tổng hợp số hình theo loại và trạng thái.
- Lưới ảnh nhỏ cho các hình đã MÔ TẢ BẰNG CHỮ (lướt ~1 phút để bắt hình bị nhầm).
- Bảng từng hình: loại, trạng thái, tín hiệu, lỗi, kèm dòng gợi ý sửa trong overrides.yaml.
"""
from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path

from .figures.types import DESCRIBED, FAILED, Figure, FigureResult

CSS = """
:root{--bg:#fff;--fg:#1d1d1f;--muted:#6e6e73;--line:#e5e5ea;--ok:#1a7f37;--warn:#9a6700;--bad:#cf222e;--card:#f6f8fa}
@media (prefers-color-scheme: dark){:root{--bg:#0d1117;--fg:#e6edf3;--muted:#8b949e;--line:#30363d;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--card:#161b22}}
body{background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:16px}
h1{font-size:22px}h2{font-size:18px;margin-top:32px;border-bottom:1px solid var(--line);padding-bottom:4px}
.stats{display:flex;flex-wrap:wrap;gap:8px}.stat{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px}
.stat b{display:block;font-size:20px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px;font-size:12px}
.card img{width:100%;height:140px;object-fit:contain;background:#fff;border-radius:4px}
.card code{font-size:11px}
table{border-collapse:collapse;width:100%;font-size:12px}th,td{border-bottom:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}
td img{max-width:120px;max-height:80px;background:#fff}
.converted,.described{color:var(--ok)}.kept{color:var(--warn)}.failed{color:var(--bad)}
.wrap{overflow-x:auto}
"""


def _e(x) -> str:
    return html.escape("" if x is None else str(x))


def _page(f: Figure) -> str:
    return f"{f.printed_page} (PDF {f.page + 1})" if f.printed_page else f"PDF {f.page + 1}"


def _votes(r: FigureResult) -> str:
    votes = (r.signals or {}).get("votes") or {}
    return " ".join(f"{k}={'📷' if v == 'photo' else ('▦' if v == 'structured' else '?')}"
                    for k, v in votes.items())


def build_report(figures: list[Figure], results: dict[str, FigureResult], out_path: Path,
                 title: str, batch_runs: list[dict] | None = None) -> Path:
    by_kind = Counter(results[f.id].kind for f in figures if f.id in results)
    by_status = Counter(results[f.id].status if f.id in results else "chưa xử lý" for f in figures)
    parts = [f"<!doctype html><html lang='vi'><head><meta charset='utf-8'>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>Báo cáo pdf2md</title><style>{CSS}</style></head><body>",
             f"<h1>Báo cáo kiểm tra: {_e(title)}</h1>", "<div class='stats'>"]
    parts.append(f"<div class='stat'><b>{len(figures)}</b>hình</div>")
    for k, v in sorted(by_status.items()):
        parts.append(f"<div class='stat'><b>{v}</b>{_e(k)}</div>")
    for k, v in sorted(by_kind.items()):
        parts.append(f"<div class='stat'><b>{v}</b>loại {_e(k)}</div>")
    parts.append("</div>")

    if batch_runs:
        errs = [r for r in batch_runs if r.get("status") == "error"]
        parts.append("<h2>Batch OCR</h2><div class='wrap'><table><tr><th>Batch</th><th>Trạng thái</th>"
                     "<th>Giây</th><th>Lỗi</th></tr>")
        for r in batch_runs:
            parts.append(f"<tr><td>{_e(r['batch'])}</td><td class='{'failed' if r in errs else ''}'>"
                         f"{_e(r['status'])}</td><td>{r.get('seconds', 0):.0f}</td><td>{_e(r.get('error', ''))}</td></tr>")
        parts.append("</table></div>")

    photos = [f for f in figures if f.id in results and results[f.id].status == DESCRIBED]
    parts.append(f"<h2>Ảnh đã mô tả bằng chữ ({len(photos)})</h2>"
                 "<p>Lướt lưới này để bắt sơ đồ/bảng bị nhầm thành ảnh chụp. Hình nhầm thì thêm dòng "
                 "<code>ID: diagram</code> (hoặc table, chart…) vào <code>overrides.yaml</code> rồi chạy "
                 "<code>python -m pdf2md figures</code>.</p><div class='grid'>")
    for f in photos:
        r = results[f.id]
        parts.append(f"<div class='card'><a href='{_e(f.image)}'><img loading='lazy' src='{_e(f.image)}'></a>"
                     f"<div><code>{_e(f.id)}</code> · {_e(_page(f))}</div><div>{_e(r.output)}</div></div>")
    parts.append("</div>")

    failed = [f for f in figures if f.id in results and results[f.id].status == FAILED]
    if failed:
        parts.append(f"<h2>Hình chuyển lỗi, đang giữ ảnh ({len(failed)})</h2><ul>")
        for f in failed:
            parts.append(f"<li><code>{_e(f.id)}</code> {_e(_page(f))}: {_e('; '.join(results[f.id].errors))}</li>")
        parts.append("</ul>")

    parts.append("<h2>Tất cả hình</h2><div class='wrap'><table><tr><th>Ảnh</th><th>ID</th><th>Trang</th>"
                 "<th>Engine</th><th>Loại</th><th>Kết quả</th><th>Tín hiệu</th><th>Ghi chú</th></tr>")
    for f in figures:
        r = results.get(f.id)
        status = r.status if r else "chưa xử lý"
        parts.append(
            f"<tr><td><img loading='lazy' src='{_e(f.image)}'></td><td><code>{_e(f.id)}</code></td>"
            f"<td>{_e(_page(f))}</td><td>{_e(f.engine_type)}</td><td>{_e(r.kind if r else '')}"
            f"{' ✋' if r and r.source == 'override' else ''}</td><td class='{_e(status)}'>{_e(status)}</td>"
            f"<td>{_e(_votes(r)) if r else ''}</td><td>{_e('; '.join(r.errors)) if r else ''}</td></tr>")
    parts.append("</table></div></body></html>")
    out_path.write_text("\n".join(parts), encoding="utf-8")
    return out_path


def write_summary_json(figures: list[Figure], results: dict[str, FigureResult], out_path: Path) -> None:
    data = [{"id": f.id, "page": f.page + 1, "printed_page": f.printed_page, "engine_type": f.engine_type,
             **({"kind": results[f.id].kind, "status": results[f.id].status} if f.id in results else {})}
            for f in figures]
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
