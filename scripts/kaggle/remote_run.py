"""Chạy pdf2md trên Kaggle (GPU T4). File này được `kaggle_ctl.py run` đẩy lên làm kernel script.

`kaggle_ctl.py` thay dòng `PARAMS = {}` bên dưới bằng tham số của lượt chạy:
  input_name   tên file PDF đầu vào (tìm trong /kaggle/input)
  map_name     (tuỳ chọn) sample_map.json đi kèm PDF mẫu
  pages        (tuỳ chọn) '1-5,57' như `--pages`
  config       (tuỳ chọn) dict đè lên config.yaml, vd {"figures": {"vlm": "..."}, "engine": "mineru"}
  pip          (tuỳ chọn) danh sách gói cài thêm, vd ["mineru[core]>=2.6,<3"]
  code_version (tuỳ chọn) mã commit mong đợi; khác với VERSION của code được gắn thì dừng ngay
  resume       (tuỳ chọn) true: chép output/ của phiên trước (kernel source) vào /kaggle/working rồi chạy
               tiếp — batch và hình đã xong được bỏ qua (sách dài hơn giới hạn 12 giờ của một phiên)

Kết quả trong /kaggle/working: output/ (book.md, assets, report.html, _work), run.log, env.txt, run_info.json.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time

PARAMS = {}  # noqa: F811 - thay khi đẩy lên Kaggle

WORK = "/kaggle/working"
SRC = "/tmp/pdf2md-src"
LOG = os.path.join(WORK, "run.log")
T0 = time.time()


def log(msg: str) -> None:
    line = f"[{time.time() - T0:7.0f}s] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sh(cmd: str, cwd: str | None = None, env: dict | None = None) -> int:
    """Chạy lệnh, chép đầu ra vào run.log."""
    log(f"$ {cmd}")
    p = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1)
    with open(LOG, "a", encoding="utf-8") as f:
        for line in p.stdout:
            print(line, end="", flush=True)
            f.write(line)
    code = p.wait()
    log(f"exit {code}")
    return code


def find_input(name: str) -> str:
    hits = glob.glob(f"/kaggle/input/**/{glob.escape(name)}", recursive=True)
    if not hits:
        raise SystemExit(f"Không thấy {name} trong /kaggle/input")
    return hits[0]


def locate_code() -> None:
    for py in glob.glob("/kaggle/input/**/pyproject.toml", recursive=True):
        root = os.path.dirname(py)
        if os.path.isdir(os.path.join(root, "pdf2md")):
            shutil.copytree(root, SRC)
            return
    arc = glob.glob("/kaggle/input/**/pdf2md-src.tar.gz", recursive=True)
    if not arc:
        raise SystemExit("Không thấy mã nguồn pdf2md trong /kaggle/input")
    with tarfile.open(arc[0]) as t:
        t.extractall(SRC)


def restore_previous_output() -> None:
    """Chép output/ của phiên trước (gắn qua kernel_sources) để pipeline chạy tiếp."""
    hits = [h for h in glob.glob("/kaggle/input/**/output/_work", recursive=True)]
    if not hits:
        log("resume: không thấy output/_work của phiên trước → chạy từ đầu")
        return
    prev = os.path.dirname(hits[0])
    shutil.copytree(prev, os.path.join(WORK, "output"), dirs_exist_ok=True)
    n_batches = len(glob.glob(os.path.join(WORK, "output/_work/batches/*/DONE")))
    n_figs = len(glob.glob(os.path.join(WORK, "output/_work/figures/results/*.json")))
    log(f"resume: đã chép {prev} ({n_batches} batch xong, {n_figs} hình có kết quả)")


def deep_merge(a: dict, b: dict) -> dict:
    for k, v in b.items():
        a[k] = deep_merge(dict(a.get(k) or {}), v) if isinstance(v, dict) else v
    return a


def main() -> None:
    open(LOG, "w").close()
    info = {"params": PARAMS, "steps": {}}
    sh("nvidia-smi -L")
    locate_code()
    got = open(os.path.join(SRC, "VERSION")).read().strip() if os.path.exists(os.path.join(SRC, "VERSION")) else "?"
    info["code_version"] = got
    want = PARAMS.get("code_version")
    if want and got != want:
        log(f"SAI PHIÊN BẢN CODE: cần {want}, đang gắn {got}. Dừng để không tốn GPU; đẩy lại kernel sau ít phút.")
        json.dump(info, open(os.path.join(WORK, "run_info.json"), "w"), indent=1, ensure_ascii=False)
        sys.exit(3)
    sh("git log --oneline -1 2>/dev/null; cat VERSION 2>/dev/null; ls", cwd=SRC)

    t = time.time()
    py = sys.executable
    engine = (PARAMS.get("config") or {}).get("engine", "marker")
    if engine == "marker":
        sh(f'{py} -m pip install -q "marker-pdf==1.10.2"')
    else:
        sh(f"{py} -m pip install -q pypdfium2")
    for spec in PARAMS.get("pip") or []:
        sh(f'{py} -m pip install -q "{spec}"')
    sh(f'{py} -m pip install -q "transformers>=4.57,<5" accelerate rapidocr_onnxruntime opencv-python-headless')
    sh(f"{py} -m pip install -q -e {SRC}")
    sh("npm i -g --silent katex @mermaid-js/mermaid-cli")
    # Thư viện hệ thống cho Chrome của mermaid-cli (thiếu thì mmdc báo "Failed to launch the browser").
    libs = ("libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 "
            "libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libcairo2")
    sh(f"(apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "
       f"{libs} && (apt-get install -y -qq libasound2t64 || apt-get install -y -qq libasound2)) > /tmp/apt.log 2>&1;"
       " tail -3 /tmp/apt.log")
    info["steps"]["install_s"] = round(time.time() - t)
    with open("/tmp/versions.py", "w") as f:
        f.write("import torch\nfrom importlib.metadata import version, PackageNotFoundError\n"
                "print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.device_count())\n"
                "for p in ('marker-pdf', 'surya-ocr', 'mineru', 'transformers', 'accelerate'):\n"
                "    try:\n        print(p, version(p))\n    except PackageNotFoundError:\n        pass\n")
    sh(f"{py} /tmp/versions.py | tee {WORK}/env.txt")

    import yaml  # có sẵn trên Kaggle

    cfg = yaml.safe_load(open(os.path.join(SRC, "config.yaml"), encoding="utf-8"))
    cfg = deep_merge(cfg, PARAMS.get("config") or {})
    cfg["input_pdf"] = find_input(PARAMS["input_name"])
    cfg["output_dir"] = os.path.join(WORK, "output")
    cfg["overrides"] = os.path.join(SRC, "overrides.yaml")
    with open("/tmp/run_config.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True)
    log("config: " + json.dumps(cfg, ensure_ascii=False))

    puppeteer = "/tmp/puppeteer.json"
    json.dump({"args": ["--no-sandbox"]}, open(puppeteer, "w"))
    env = dict(os.environ, PDF2MD_PUPPETEER_CONFIG=puppeteer,
               PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
    with open("/tmp/t.mmd", "w") as f:
        f.write("flowchart TD\n  A[Start] --> B[End]\n")
    if sh(f"mmdc -i /tmp/t.mmd -o /tmp/t.svg -q -p {puppeteer}") != 0:
        log("mmdc không chạy được → chỉ kiểm tra cú pháp Mermaid cơ bản")
        env["PDF2MD_MMDC"] = "none"
    info["mmdc_ok"] = env.get("PDF2MD_MMDC") != "none"
    if PARAMS.get("resume"):
        restore_previous_output()
    pages = f" --pages {PARAMS['pages']}" if PARAMS.get("pages") else ""
    t = time.time()
    info["exit_code"] = sh(f"{py} -m pdf2md run -c /tmp/run_config.yaml{pages}", cwd=SRC, env=env)
    info["steps"]["pipeline_s"] = round(time.time() - t)

    if PARAMS.get("map_name"):
        shutil.copy(find_input(PARAMS["map_name"]), os.path.join(WORK, "output", "sample_map.json"))
    info["total_s"] = round(time.time() - T0)
    json.dump(info, open(os.path.join(WORK, "run_info.json"), "w"), indent=1, ensure_ascii=False)
    log(f"XONG sau {info['total_s']}s, exit {info['exit_code']}")


if __name__ == "__main__":
    main()
