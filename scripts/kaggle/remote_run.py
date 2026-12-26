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
  input_dataset   (tuỳ chọn) owner/slug chứa input_name; không gắn sẵn thì tải bằng Kaggle API
  publish_dataset (tuỳ chọn) owner/slug dataset RIÊNG TƯ để lưu kết quả (pdf2md-output.tar.gz) — dùng
                  cho phiên tương tác; lưu định kỳ mỗi publish_every_min phút và khi xong. Khi resume,
                  kết quả trước đó được lấy từ dataset này. Cần biến môi trường KAGGLE_API_TOKEN.

Phiên tương tác (notebook): không thay PARAMS mà đặt PDF2MD_PRESET=<tên> (xem presets.json cạnh file
này) hoặc PDF2MD_PARAMS=<json>. Ô notebook mẫu: docs/KAGGLE_INTERACTIVE.md.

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
import threading
import time

PARAMS = {}  # noqa: F811 - thay khi đẩy lên Kaggle
if not PARAMS and os.environ.get("PDF2MD_PARAMS"):
    PARAMS = json.loads(os.environ["PDF2MD_PARAMS"])
if not PARAMS and os.environ.get("PDF2MD_PRESET"):
    _presets = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets.json")))
    PARAMS = _presets[os.environ["PDF2MD_PRESET"]]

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


DL = "/tmp/pdf2md-inputs"  # dataset tải bằng API (khi không gắn sẵn vào notebook)
PUB = "/tmp/pdf2md-publish"
ARCHIVE = "pdf2md-output.tar.gz"
_PUB_LOCK = threading.Lock()


def _secret(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    try:  # phiên tương tác: secret gắn vào notebook (Add-ons > Secrets)
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret(name)
    except Exception:
        return None


def telegram(msg: str) -> None:
    """Báo về Telegram nếu có secret TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID; lỗi gì cũng bỏ qua."""
    token, chat = _secret("TELEGRAM_BOT_TOKEN"), _secret("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    import urllib.parse
    import urllib.request

    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": msg[:4000]}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=15)
    except Exception as e:
        log(f"telegram: không gửi được ({type(e).__name__})")


def kaggle_cli(*args: str) -> int:
    """Gọi Kaggle CLI (token lấy từ KAGGLE_API_TOKEN), chép đầu ra vào run.log."""
    log("$ kaggle " + " ".join(args))
    p = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    if out:
        log(out[-1500:])
    return p.returncode


def download_dataset(ref: str) -> str:
    dest = os.path.join(DL, ref.replace("/", "__"))
    if not os.path.isdir(dest) or not os.listdir(dest):
        os.makedirs(dest, exist_ok=True)
        kaggle_cli("datasets", "download", ref, "-p", dest, "--unzip", "-q")
    return dest


def find_input(name: str) -> str:
    pattern = f"**/{glob.escape(name)}"
    hits = glob.glob(f"/kaggle/input/{pattern}", recursive=True) + glob.glob(f"{DL}/{pattern}", recursive=True)
    if not hits and PARAMS.get("input_dataset"):
        hits = glob.glob(f"{download_dataset(PARAMS['input_dataset'])}/{pattern}", recursive=True)
    if not hits:
        raise SystemExit(f"Không thấy {name} trong /kaggle/input")
    return hits[0]


def publish(note: str) -> None:
    """Nén output/ + log thành một file và đẩy thành phiên bản mới của dataset riêng tư publish_dataset."""
    ref = PARAMS.get("publish_dataset")
    if not ref:
        return
    if not os.environ.get("KAGGLE_API_TOKEN"):
        log("publish: thiếu KAGGLE_API_TOKEN → không lưu được kết quả lên dataset")
        return
    with _PUB_LOCK:
        try:
            os.makedirs(PUB, exist_ok=True)
            tmp = os.path.join(PUB, ARCHIVE + ".tmp")
            with tarfile.open(tmp, "w:gz") as t:
                for name in ("output", "run.log", "run_info.json", "env.txt"):
                    path = os.path.join(WORK, name)
                    if os.path.exists(path):
                        t.add(path, arcname=name)
            os.replace(tmp, os.path.join(PUB, ARCHIVE))
            json.dump({"title": ref.split("/")[1], "id": ref, "licenses": [{"name": "unknown"}]},
                      open(os.path.join(PUB, "dataset-metadata.json"), "w"))
            if kaggle_cli("datasets", "status", ref) == 0:
                code = kaggle_cli("datasets", "version", "-p", PUB, "-m", note, "-q")
            else:  # tạo mới: mặc định RIÊNG TƯ (không truyền --public)
                code = kaggle_cli("datasets", "create", "-p", PUB, "-q")
            log(f"publish ({note}): {'xong' if code == 0 else f'lỗi {code}'}")
            if code != 0 and note != "checkpoint":
                telegram(f"⚠️ pdf2md: lưu kết quả lên {ref} lỗi {code} — ĐỪNG tắt phiên, xem run.log")
        except Exception as e:  # lưu thất bại không được làm hỏng lượt chạy
            log(f"publish ({note}) lỗi: {e!r}")


def _checkpoint_loop(stop: threading.Event) -> None:
    every = float(PARAMS.get("publish_every_min") or 60) * 60
    while not stop.wait(every):
        publish("checkpoint")


def locate_code() -> None:
    if os.path.isdir(SRC):  # chạy lại trong cùng phiên tương tác
        shutil.rmtree(SRC)
    # Phiên tương tác: file này nằm trong bản code đã tải về (scripts/kaggle/) → dùng chính bản đó.
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if os.path.isdir(os.path.join(here, "pdf2md")) and os.path.exists(os.path.join(here, "VERSION")):
        shutil.copytree(here, SRC)
        return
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
    """Chép output/ của phiên trước (kernel_sources, hoặc dataset publish_dataset) để pipeline chạy tiếp."""
    if os.path.isdir(os.path.join(WORK, "output", "_work")):
        log("resume: /kaggle/working/output đã có (chạy lại trong cùng phiên) → dùng luôn")
        return
    hits = [h for h in glob.glob("/kaggle/input/**/output/_work", recursive=True)]
    ref = PARAMS.get("publish_dataset")
    if not hits and ref and os.environ.get("KAGGLE_API_TOKEN") and kaggle_cli("datasets", "status", ref) == 0:
        src = download_dataset(ref)
        for arc in glob.glob(f"{src}/**/{ARCHIVE}", recursive=True):
            with tarfile.open(arc) as t:
                t.extractall(os.path.join(src, "unpacked"))
        hits = glob.glob(f"{src}/**/output/_work", recursive=True)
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
    engine = (PARAMS.get("config") or {}).get("engine", "mineru")  # như config.yaml
    if engine == "marker":
        sh(f'{py} -m pip install -q "marker-pdf==1.10.2"')
    else:
        sh(f"{py} -m pip install -q pypdfium2")
    if engine == "mineru" and not any(s.startswith("mineru") for s in PARAMS.get("pip") or []):
        sh(f'{py} -m pip install -q "mineru[core]>=2.6,<3"')
    if PARAMS.get("publish_dataset") or PARAMS.get("input_dataset"):
        sh(f'{py} -m pip install -q "kaggle==2.2.5"')
    for spec in PARAMS.get("pip") or []:
        sh(f'{py} -m pip install -q "{spec}"')
    sh(f'{py} -m pip install -q "transformers>=4.57,<5" accelerate rapidocr_onnxruntime opencv-python-headless')
    sh(f'{py} -m pip install -q -e "{SRC}[layout]"')  # pymupdf + pdfplumber: clone SVG/bảng từ nét vector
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
    stop = threading.Event()
    threading.Thread(target=_checkpoint_loop, args=(stop,), daemon=True).start()
    info["exit_code"] = sh(f"{py} -m pdf2md run -c /tmp/run_config.yaml{pages}", cwd=SRC, env=env)
    stop.set()
    info["steps"]["pipeline_s"] = round(time.time() - t)

    if PARAMS.get("map_name"):
        shutil.copy(find_input(PARAMS["map_name"]), os.path.join(WORK, "output", "sample_map.json"))
    info["total_s"] = round(time.time() - T0)
    json.dump(info, open(os.path.join(WORK, "run_info.json"), "w"), indent=1, ensure_ascii=False)
    log(f"XONG sau {info['total_s']}s, exit {info['exit_code']}")
    publish(f"xong, exit {info['exit_code']}")
    label = os.environ.get("PDF2MD_PRESET") or PARAMS.get("input_name", "")
    icon = "✅" if info["exit_code"] == 0 else "❌"
    telegram(f"{icon} pdf2md {label} xong sau {info['total_s'] // 60} phút, exit {info['exit_code']}. "
             "Kết quả đã lưu (nếu không có cảnh báo lưu lỗi) → có thể Stop session.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (0, None):
            telegram(f"❌ pdf2md dừng: {e.code}")
        raise
    except BaseException as e:
        import traceback

        tb = traceback.format_exc()
        log(tb)
        telegram(f"❌ pdf2md lỗi sau {round(time.time() - T0) // 60} phút: {type(e).__name__}: {e}\n…{tb[-1200:]}")
        publish("lỗi")
        raise
