"""Điều khiển Kaggle từ máy khác (vd session Claude Code trên cloud): đẩy code, chạy GPU, lấy kết quả.

Cần Kaggle API token (Settings → API → Generate New Token) trong biến KAGGLE_API_TOKEN.
Trong session cloud có proxy tự gắn token, đặt KAGGLE_API_TOKEN=proxy-injected.

  python scripts/kaggle/kaggle_ctl.py push-code  --dataset khoatrink/pdf2md-code
  python scripts/kaggle/kaggle_ctl.py push-files --dataset khoatrink/sbr-samples a.pdf sample_map.json
  python scripts/kaggle/kaggle_ctl.py run    --kernel khoatrink/pdf2md-sbr-sample \\
      --datasets khoatrink/pdf2md-code,khoatrink/sbr-samples --params params.json
  python scripts/kaggle/kaggle_ctl.py status --kernel khoatrink/pdf2md-sbr-sample
  python scripts/kaggle/kaggle_ctl.py wait   --kernel khoatrink/pdf2md-sbr-sample
  python scripts/kaggle/kaggle_ctl.py output --kernel khoatrink/pdf2md-sbr-sample --out runs/sbr1

Mọi dataset và kernel tạo ra đều ở chế độ RIÊNG TƯ (sách/slide có bản quyền).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LAST_CODE = HERE / ".last_code_version"  # mã commit đẩy lên gần nhất (không commit file này)


def api():
    from kaggle.api.kaggle_api_extended import KaggleApi

    if os.environ.get("KAGGLE_API_TOKEN") == "proxy-injected":
        # CLI kiểm tra token bằng cách gửi chính token trong nội dung yêu cầu; với token do
        # proxy gắn vào header thì bước này luôn sai, nên bỏ qua (header vẫn được xác thực).
        user = os.environ.get("KAGGLE_USERNAME", "me")
        KaggleApi._introspect_token = lambda self, t: user
    import contextlib
    import io

    a = KaggleApi()
    with contextlib.redirect_stdout(io.StringIO()):  # bỏ lời nhắc đăng nhập in ra khi dò token
        a.authenticate()
    return a


def _version(a, ref: str) -> int | None:
    owner, slug = ref.split("/")
    for d in a.dataset_list(user=owner, search=slug):
        if d.ref == ref:
            return int(d.current_version_number or 0)
    return None


def _exists(a, ref: str) -> bool:
    return _version(a, ref) is not None


def push_folder(ref: str, folder: Path, title: str, message: str) -> None:
    a = api()
    owner, slug = ref.split("/")
    meta = {"title": title, "id": ref, "licenses": [{"name": "unknown"}]}
    (folder / "dataset-metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    before = _version(a, ref)
    if before is not None:
        a.dataset_create_version(str(folder), message, quiet=True, dir_mode="skip")
        print(f"Đã tạo phiên bản mới cho {ref} (trước đó: v{before})")
    else:
        a.dataset_create_new(str(folder), public=False, quiet=True, dir_mode="skip")
        print(f"Đã tạo dataset riêng tư {ref}")
    wait_dataset(a, ref, after_version=before)


def wait_dataset(a, ref: str, timeout: int = 900, after_version: int | None = None) -> None:
    """Chờ tới khi Kaggle xử lý xong phiên bản MỚI (kernel chạy ngay có thể còn gắn bản cũ)."""
    t = time.time()
    while time.time() - t < timeout:
        try:
            v = _version(a, ref)
        except Exception:  # noqa: BLE001
            v = None
        if after_version is not None and (v is None or v <= after_version):
            time.sleep(10)
            continue
        try:
            st = str(a.dataset_status(ref)).lower()
        except Exception as exc:  # noqa: BLE001 - lúc mới tạo, Kaggle có thể trả 403/404 một lúc
            st = f"lỗi tạm: {exc}"
        if "ready" in st:
            print(f"{ref}: sẵn sàng (v{_version(a, ref)})")
            time.sleep(30)  # để chắc bản mới đã tới nơi gắn dữ liệu của kernel
            return
        time.sleep(10)
    print(f"{ref}: chưa sẵn sàng sau {timeout}s (vẫn có thể dùng được sau ít phút)")


def cmd_push_code(args) -> None:
    sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True).strip()
    dirty = subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=REPO).returncode != 0
    if dirty:
        print("CẢNH BÁO: có thay đổi chưa commit; chỉ commit HEAD được đẩy lên.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp / "pdf2md-src"
        src.mkdir()
        subprocess.run(f"git archive HEAD | tar -x -C {src}", shell=True, cwd=REPO, check=True)
        (src / "VERSION").write_text(sha + "\n", encoding="utf-8")
        up = tmp / "upload"
        up.mkdir()
        shutil.make_archive(str(up / "pdf2md-src"), "gztar", root_dir=src)
        push_folder(args.dataset, up, "pdf2md code", f"code {sha}")
    LAST_CODE.write_text(sha + "\n", encoding="utf-8")
    print(f"Đã đẩy code {sha}")


def cmd_push_files(args) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        up = Path(tmp)
        for f in args.files:
            shutil.copy(f, up / Path(f).name)
        push_folder(args.dataset, up, args.title or args.dataset.split("/")[1], args.message)


def cmd_run(args) -> None:
    params = json.loads(Path(args.params).read_text(encoding="utf-8")) if args.params else {}
    if LAST_CODE.exists() and "code_version" not in params:
        params["code_version"] = LAST_CODE.read_text(encoding="utf-8").strip()  # kernel tự kiểm tra
    if args.resume_from:
        params["resume"] = True  # kernel chép output/ của phiên trước (gắn làm kernel source) rồi chạy tiếp
    code = (HERE / "remote_run.py").read_text(encoding="utf-8")
    code = code.replace("PARAMS = {}  # noqa: F811 - thay khi đẩy lên Kaggle",
                        "PARAMS = json.loads(" + repr(json.dumps(params, ensure_ascii=False)) + ")", 1)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "run.py").write_text(code, encoding="utf-8")
        meta = {
            "id": args.kernel, "title": args.title or args.kernel.split("/")[1],
            "code_file": "run.py", "language": "python", "kernel_type": "script",
            "is_private": True, "enable_gpu": not args.cpu, "enable_internet": True,
            **({} if args.cpu else {"machine_shape": "NvidiaTeslaT4"}),
            "dataset_sources": [s for s in args.datasets.split(",") if s],
            "competition_sources": [], "model_sources": [],
            "kernel_sources": [args.resume_from] if args.resume_from else [],
        }
        (d / "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        r = api().kernels_push(str(d))
        print("Đã đẩy kernel:", getattr(r, "url", r), "| lỗi:", getattr(r, "error", None) or "không")


def _status(a, kernel: str) -> tuple[str, str]:
    r = a.kernels_status(kernel)
    st = str(getattr(r, "status", r)).split(".")[-1].lower()
    return st, getattr(r, "failure_message", "") or ""


def cmd_status(args) -> None:
    st, msg = _status(api(), args.kernel)
    print(st, msg)


def cmd_wait(args) -> None:
    a = api()
    t = time.time()
    while True:
        st, msg = _status(a, args.kernel)
        print(f"[{time.time() - t:6.0f}s] {st} {msg}", flush=True)
        if any(k in st for k in ("complete", "error", "cancel")):
            sys.exit(0 if "complete" in st else 1)
        if time.time() - t > args.timeout:
            sys.exit(2)
        time.sleep(args.interval)


def cmd_output(args) -> None:
    """Tải output kernel theo từng trang (page_size lớn), tự chờ khi Kaggle trả 429.

    kernels_output() mặc định 20 file/lần gọi và tự gọi tiếp mọi trang → output hàng nghìn file
    (output/_work của cả sách) bị 429 Too Many Requests giữa chừng. Ở đây gọi từng trang (page_token
    khác None nên thư viện không tự đệ quy), thử lại có giãn cách, và không tải lại file đã có.
    """
    from requests.exceptions import HTTPError

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    a = api()
    token, n_pages, n_files = "", 0, 0
    while True:
        for attempt in range(8):
            try:
                files, nxt = a.kernels_output(args.kernel, str(out), file_pattern=args.pattern, force=False,
                                              quiet=True, page_token=token, page_size=args.page_size)
                break
            except HTTPError as exc:
                code = getattr(exc.response, "status_code", None)
                if code not in (429, 500, 502, 503, 504) or attempt == 7:
                    raise
                wait = 30 * (attempt + 1)
                print(f"HTTP {code}, chờ {wait}s rồi thử lại trang {n_pages + 1}", flush=True)
                time.sleep(wait)
        n_pages += 1
        n_files += len(files)
        if not nxt:
            break
        token = nxt
    print(f"Đã tải kết quả về {out} ({n_files} file, {n_pages} trang)")


def cmd_fetch(args) -> None:
    """Tải kết quả phiên tương tác (dataset publish_dataset chứa pdf2md-output.tar.gz) và giải nén."""
    import tarfile

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    api().dataset_download_files(args.dataset, path=str(out), unzip=True, quiet=True, force=True)
    for arc in out.rglob("pdf2md-output.tar.gz"):
        with tarfile.open(arc) as t:
            t.extractall(out)
        arc.unlink()
    print(f"Đã tải {args.dataset} về {out}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="kaggle_ctl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push-code")
    p.add_argument("--dataset", required=True)
    p.set_defaults(fn=cmd_push_code)
    p = sub.add_parser("push-files")
    p.add_argument("--dataset", required=True)
    p.add_argument("--title")
    p.add_argument("--message", default="update")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_push_files)
    p = sub.add_parser("run")
    p.add_argument("--kernel", required=True)
    p.add_argument("--datasets", required=True, help="danh sách owner/slug, cách nhau dấu phẩy")
    p.add_argument("--params")
    p.add_argument("--title")
    p.add_argument("--cpu", action="store_true", help="máy CPU (không xếp hàng GPU, không trừ quota GPU)")
    p.add_argument("--resume-from", help="kernel owner/slug có output/ của phiên trước (chạy tiếp sách dài)")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("fetch", help="tải kết quả phiên tương tác từ dataset publish_dataset")
    p.add_argument("--dataset", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_fetch)
    for name, fn in (("status", cmd_status), ("wait", cmd_wait), ("output", cmd_output)):
        p = sub.add_parser(name)
        p.add_argument("--kernel", required=True)
        if name == "wait":
            p.add_argument("--interval", type=int, default=60)
            p.add_argument("--timeout", type=int, default=6 * 3600)
        if name == "output":
            p.add_argument("--out", required=True)
            p.add_argument("--pattern", help="regex: chỉ tải file có tên khớp (vd '^(run|output/[^/]+$)')")
            p.add_argument("--page-size", type=int, default=500)
        p.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
