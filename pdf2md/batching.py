"""Bước 1 – Chia batch, chạy tiếp khi bị ngắt, log từng batch, chạy song song nhiều GPU.

- Mỗi batch ghi vào `<work>/batches/batchNNN_pAAAA-BBBB/`.
- Batch chỉ được coi là xong khi có file `DONE` (ghi cuối cùng). Engine chạy trong
  thư mục `.partial`, xong mới đổi tên, nên phiên bị ngắt giữa chừng không để lại
  batch dở dang bị nhận nhầm là xong.
- Có N GPU thì GPU k chạy các batch có chỉ số i với i % N == k
  (Kaggle 2× T4: GPU 0 chạy batch lẻ, GPU 1 chạy batch chẵn).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .engines.base import Engine


@dataclass(frozen=True)
class Batch:
    index: int   # từ 1
    first: int   # trang PDF từ 0, tính cả hai đầu
    last: int
    ocr: bool | None = None  # file lẫn: batch toàn trang ảnh (True) / toàn trang có chữ (False)

    @property
    def name(self) -> str:
        return f"batch{self.index:03d}_p{self.first + 1:04d}-{self.last + 1:04d}" + ("_ocr" if self.ocr else "")

    @property
    def n_pages(self) -> int:
        return self.last - self.first + 1


def plan_batches(total_pages: int, per_batch: int, pages: list[int] | None = None,
                 ocr_pages: list[int] | None = None) -> list[Batch]:
    """Chia [0, total_pages) thành các batch liên tiếp, mỗi batch tối đa per_batch trang.

    `pages` (tuỳ chọn): chỉ xử lý các trang này (từ 0); các trang liên tiếp được gom
    thành dải, mỗi dải lại chia theo per_batch.
    `ocr_pages` (file lẫn): dải cũng tách ở chỗ đổi loại trang, mỗi batch mang cờ OCR riêng.
    """
    for p in pages or ():
        if not 0 <= p < total_pages:
            raise ValueError(f"Trang {p + 1} vượt quá số trang ({total_pages})")
    want = sorted(set(pages)) if pages is not None else range(total_pages)
    ocr = set(ocr_pages) if ocr_pages is not None else None
    ranges: list[tuple[int, int, bool | None]] = []
    for p in want:
        kind = (p in ocr) if ocr is not None else None
        if ranges and p == ranges[-1][1] + 1 and ranges[-1][2] == kind:
            ranges[-1] = (ranges[-1][0], p, kind)
        else:
            ranges.append((p, p, kind))
    out: list[Batch] = []
    for a, b, kind in ranges:
        s = a
        while s <= b:
            e = min(s + per_batch - 1, b)
            out.append(Batch(len(out) + 1, s, e, kind))
            s = e + 1
    return out


def is_done(batch_dir: Path) -> bool:
    return (batch_dir / "DONE").exists()


def detect_gpus() -> int:
    try:
        r = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=20)
        return sum(1 for line in r.stdout.splitlines() if line.startswith("GPU "))
    except (OSError, subprocess.SubprocessError):
        return 0


def run_one(engine: Engine, pdf: Path, batch: Batch, batches_dir: Path, log_dir: Path,
            force_ocr: bool, gpu: int | None, deadline: float | None = None) -> dict:
    final = batches_dir / batch.name
    if is_done(final):
        print(f"[{batch.name}] đã có sẵn → BỎ QUA", flush=True)
        return {"batch": batch.name, "status": "skipped", "seconds": 0.0}
    if deadline is not None and time.time() > deadline:
        return {"batch": batch.name, "status": "deferred", "seconds": 0.0}
    partial = batches_dir / (batch.name + ".partial")
    for d in (partial, final):  # dọn thư mục dở dang của lần chạy lỗi trước
        if d.exists():
            shutil.rmtree(d)
    partial.mkdir(parents=True)
    env = {"CUDA_VISIBLE_DEVICES": str(gpu)} if gpu is not None else None
    log_file = log_dir / f"{batch.name}.log"
    print(f"[{batch.name}] bắt đầu trên GPU {gpu if gpu is not None else '-'} "
          f"(trang {batch.first + 1}-{batch.last + 1})", flush=True)
    t0 = time.time()
    try:
        engine.run(pdf, batch.first, batch.last, partial, force_ocr=force_ocr if batch.ocr is None else batch.ocr,
                   env=env, log_file=log_file)
    except Exception as exc:  # noqa: BLE001 - ghi log rồi báo lỗi cho batch này
        with open(log_file, "a", encoding="utf-8") as log:
            log.write(traceback.format_exc())
        return {"batch": batch.name, "status": "error", "error": str(exc),
                "seconds": time.time() - t0}
    seconds = time.time() - t0
    (partial / "DONE").write_text(f"{seconds:.1f}\n", encoding="utf-8")
    partial.rename(final)
    print(f"[{batch.name}] xong sau {seconds:.0f}s ({seconds / batch.n_pages:.1f}s/trang)", flush=True)
    return {"batch": batch.name, "status": "done", "seconds": seconds, "pages": batch.n_pages}


def run_batches(engine: Engine, pdf: Path, batches: list[Batch], work_dir: Path,
                force_ocr: bool, gpus: int | str = "auto", deadline: float | None = None) -> list[dict]:
    """Chạy mọi batch, trả về danh sách kết quả. Lỗi ở một batch không dừng batch khác;
    gọi lại hàm này sẽ chỉ chạy các batch chưa xong. Quá `deadline` (time.time()) thì
    không bắt đầu batch mới (trạng thái "deferred"), để kịp lưu kết quả trước khi
    phiên Kaggle/Colab bị ngắt."""
    batches_dir = work_dir / "batches"
    log_dir = work_dir / "_logs"
    batches_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    n = detect_gpus() if gpus == "auto" else int(gpus)

    if n <= 1:
        gpu = 0 if n == 1 else None
        return [run_one(engine, pdf, b, batches_dir, log_dir, force_ocr, gpu, deadline) for b in batches]

    queues: list[list[Batch]] = [[] for _ in range(n)]
    for i, b in enumerate(batches):
        queues[i % n].append(b)

    def worker(k: int) -> list[dict]:
        return [run_one(engine, pdf, b, batches_dir, log_dir, force_ocr, k, deadline) for b in queues[k]]

    with ThreadPoolExecutor(max_workers=n) as pool:
        results = [r for rs in pool.map(worker, range(n)) for r in rs]
    order = {b.name: i for i, b in enumerate(batches)}
    return sorted(results, key=lambda r: order[r["batch"]])


_BATCH_NAME_RE = re.compile(r"^batch\d+_p(\d+)-(\d+)$")


def done_batch_dirs(work_dir: Path) -> list[Path]:
    """Các batch đã xong, theo đúng thứ tự trang, KHÔNG chồng trang lên nhau.

    Cùng thư mục output có thể còn batch của lần chạy thử trước (vd `--pages 1-5` tạo
    batch001_p0001-0005, rồi chạy cả sách tạo batch001_p0001-0050). Khi hai batch chồng
    trang, giữ batch nhiều trang hơn (bằng nhau thì giữ batch mới hơn) và bỏ qua batch
    kia, để không trang nào bị lặp trong sách.
    """
    d = work_dir / "batches"
    if not d.exists():
        return []
    cands, others = [], []
    for p in d.iterdir():
        if not (p.is_dir() and is_done(p)):
            continue
        m = _BATCH_NAME_RE.match(p.name)
        if m:
            first, last = int(m.group(1)), int(m.group(2))
            cands.append((first, last, (p / "DONE").stat().st_mtime, p))
        else:  # batch không theo dải trang (vd batch001_office): luôn giữ
            others.append(p)
    chosen: list[tuple[int, int, Path]] = []
    skipped: list[str] = []
    for first, last, _mtime, p in sorted(cands, key=lambda c: (-(c[1] - c[0]), -c[2], c[0])):
        if any(first <= b and a <= last for a, b, _ in chosen):
            skipped.append(p.name)
        else:
            chosen.append((first, last, p))
    if skipped:
        print(f"Bỏ qua {len(skipped)} batch chồng trang với batch lớn hơn: {', '.join(sorted(skipped))}",
              flush=True)
    return sorted(others) + [p for _, _, p in sorted(chosen, key=lambda c: c[0])]
