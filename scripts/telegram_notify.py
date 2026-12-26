"""Gửi thông báo Telegram từ notebook Kaggle / Colab (xong, lỗi, tiến độ, ảnh, file).

Dán cả file này vào ô ĐẦU TIÊN của notebook (hoặc tải file lên rồi `from telegram_notify import *`).
Token và chat id KHÔNG ghi trong code, mà đọc theo thứ tự:
  1. biến môi trường TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID
  2. Kaggle: Add-ons > Secrets (kaggle_secrets.UserSecretsClient)
  3. Colab: biểu tượng chìa khoá bên trái (google.colab.userdata, nhớ bật "Notebook access")
Mọi lỗi mạng/thiếu token chỉ in cảnh báo, không bao giờ làm hỏng notebook.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
import time
import traceback

import requests

START_TIME = time.time()  # mốc tính thời gian chạy (lúc chạy ô này)
TIMEOUT = 15  # giây chờ tối đa mỗi lần gửi


def platform() -> str:
    """'kaggle', 'colab' hoặc 'local'."""
    if os.environ.get("KAGGLE_KERNEL_RUN_TYPE") or os.path.isdir("/kaggle/working"):
        return "kaggle"
    if "google.colab" in sys.modules or os.environ.get("COLAB_RELEASE_TAG"):
        return "colab"
    return "local"


def get_secret(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    try:
        if platform() == "kaggle":
            from kaggle_secrets import UserSecretsClient
            return UserSecretsClient().get_secret(name)
        if platform() == "colab":
            from google.colab import userdata
            return userdata.get(name)
    except Exception as e:  # chưa tạo secret / chưa gắn vào notebook
        print(f"[telegram] không đọc được secret {name}: {type(e).__name__}")
    return None


BOT_TOKEN = get_secret("TELEGRAM_BOT_TOKEN")
CHAT_ID = get_secret("TELEGRAM_CHAT_ID")


def _call(method: str, data: dict, files: dict | None = None) -> bool:
    if not BOT_TOKEN or not CHAT_ID:
        print("[telegram] thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID → bỏ qua")
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
                          data={"chat_id": CHAT_ID, **data}, files=files, timeout=TIMEOUT)
        if not r.ok:
            print(f"[telegram] {method} lỗi {r.status_code}: {r.text[:200]}")
        return r.ok
    except Exception as e:  # mất mạng, timeout, Internet đang tắt...
        print(f"[telegram] {method} không gửi được: {type(e).__name__}: {e}")
        return False


def notify(msg: str) -> bool:
    """Gửi tin nhắn chữ (tự cắt nếu dài quá giới hạn 4096 ký tự của Telegram)."""
    return _call("sendMessage", {"text": str(msg)[:4000]})


def send_file(path: str, caption: str = "") -> bool:
    """Gửi file nhỏ (≤ 50 MB), vd csv, log, model nhỏ."""
    with open(path, "rb") as f:
        return _call("sendDocument", {"caption": caption[:1000]}, files={"document": f})


def send_figure(fig=None, caption: str = "") -> bool:
    """Gửi biểu đồ matplotlib (mặc định: hình đang vẽ) dưới dạng ảnh."""
    import matplotlib.pyplot as plt

    buf = io.BytesIO()
    (fig or plt.gcf()).savefig(buf, format="png", dpi=120, bbox_inches="tight")
    buf.seek(0)
    return _call("sendPhoto", {"caption": caption[:1000]}, files={"photo": ("plot.png", buf, "image/png")})


def fmt_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def notify_done(name: str = "Notebook", **metrics) -> bool:
    """Ô cuối notebook: báo xong + thời gian chạy + số liệu, vd notify_done("CNN", loss=0.12, acc=0.97)."""
    lines = [f"✅ {name} xong sau {fmt_time(time.time() - START_TIME)} ({platform()})"]
    for k, v in metrics.items():
        lines.append(f"• {k}: {v:.4f}" if isinstance(v, float) else f"• {k}: {v}")
    return notify("\n".join(lines))


def _error_text(name: str, et, ev, tb) -> str:
    full = "".join(traceback.format_exception(et, ev, tb))
    return (f"❌ {name} lỗi sau {fmt_time(time.time() - START_TIME)} ({platform()})\n"
            f"{et.__name__}: {ev}\n\n…{full[-1500:]}")


class notify_on_error(contextlib.ContextDecorator):
    """Báo lỗi (traceback rút gọn) rồi vẫn để lỗi hiện ra như bình thường.

    Dùng như khối:            hoặc như decorator:
        with notify_on_error("train"):      @notify_on_error("train")
            train()                         def train(): ...
    """

    def __init__(self, name: str = "Notebook"):
        self.name = name

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if et is KeyboardInterrupt:
            notify(f"⏹ {self.name} bị dừng tay sau {fmt_time(time.time() - START_TIME)}")
        elif et is not None:
            notify(_error_text(self.name, et, ev, tb))
        return False  # không nuốt lỗi


def install_error_hook(name: str = "Notebook") -> None:
    """Báo MỌI ô bị lỗi mà không cần bọc từng ô (chỉ trong Jupyter/Kaggle/Colab)."""
    from IPython import get_ipython

    ip = get_ipython()
    if ip is None:
        return

    def handler(shell, et, ev, tb, tb_offset=None):
        notify(_error_text(name, et, ev, tb))
        shell.showtraceback((et, ev, tb), tb_offset=tb_offset)

    ip.set_custom_exc((Exception,), handler)
    print(f"[telegram] sẽ báo khi có ô bị lỗi ({platform()})")


class Progress:
    """Báo tiến độ mỗi `every` epoch: p = Progress(every=5, total=50); p(epoch, loss=..., acc=...)."""

    def __init__(self, every: int = 5, total: int | None = None, name: str = "Train"):
        self.every, self.total, self.name = every, total, name

    def __call__(self, epoch: int, **metrics) -> None:
        if epoch % self.every and epoch != self.total:
            return
        done = f"{epoch}/{self.total}" if self.total else str(epoch)
        vals = ", ".join(f"{k}={v:.4f}" if isinstance(v, float) else f"{k}={v}" for k, v in metrics.items())
        notify(f"⏳ {self.name} epoch {done} ({fmt_time(time.time() - START_TIME)}): {vals}")
