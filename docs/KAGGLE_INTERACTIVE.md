# Chạy pdf2md trong phiên tương tác Kaggle (notebook)

Dùng khi chạy qua API (kernel "batch") phải chờ GPU quá lâu. Người dùng mở notebook và bấm chạy; code tự
tải bản mới nhất, tự lưu kết quả lên dataset riêng tư, agent tự lấy kết quả về chấm.

## Thiết lập một lần

1. **Token**: kaggle.com → ảnh đại diện → Settings → mục **API** → **Generate New Token** → chép token.
2. **Notebook mới**: kaggle.com/code → **New Notebook**. Cột bên phải (Session options):
   - **Accelerator**: GPU T4 x2
   - **Internet**: On
3. **Secret**: menu **Add-ons → Secrets → Add Secret**: Label `KAGGLE_API_TOKEN`, Value = token vừa chép
   → Save, rồi tick ô bên cạnh để gắn secret vào notebook này.
4. Xoá ô code mặc định, dán ô dưới đây. Đặt tên notebook (vd `pdf2md interactive`), để **Private**.

```python
# pdf2md — phiên tương tác Kaggle. RUN = "sample" (30 trang mẫu) hoặc "full" (cả sách, tự chạy tiếp).
RUN = "sample"

import glob, os, subprocess, sys, tarfile
from kaggle_secrets import UserSecretsClient
os.environ["KAGGLE_API_TOKEN"] = UserSecretsClient().get_secret("KAGGLE_API_TOKEN")
os.environ["KAGGLE_USERNAME"] = "khoatrink"
os.environ["PDF2MD_PRESET"] = RUN
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "kaggle==2.2.5"], check=True)
code, boot = "/tmp/pdf2md-code", "/tmp/pdf2md-boot"
subprocess.run(["rm", "-rf", code, boot])
subprocess.run(["kaggle", "datasets", "download", "khoatrink/pdf2md-code", "-p", code, "--unzip", "-q"], check=True)
arcs = glob.glob(f"{code}/**/pdf2md-src.tar.gz", recursive=True)
if arcs:
    tarfile.open(arcs[0]).extractall(boot)
else:
    boot = os.path.dirname(glob.glob(f"{code}/**/pyproject.toml", recursive=True)[0])
!{sys.executable} {boot}/scripts/kaggle/remote_run.py
```

## Mỗi lần chạy

1. Mở notebook → bấm **Run All** (hoặc Shift+Enter ở ô trên). Chờ máy GPU khởi động.
2. Để tab mở, máy không ngủ. Kết quả được lưu lên dataset riêng tư định kỳ (mẫu: 20 phút, cả sách:
   45 phút) và khi xong — mất kết nối giữa chừng chỉ mất phần sau lần lưu gần nhất.
3. Khi thấy dòng `XONG sau ...s` rồi `publish (xong...): xong` → bấm **nút nguồn (Stop session)** ở góc
   trên để tắt GPU (phiên mở là vẫn trừ quota dù không chạy gì).
4. Cả sách (`RUN = "full"`): mỗi phiên tự dừng sau ~11 giờ và lưu lại; chạy lại ô (phiên mới) là tự chạy
   tiếp từ chỗ dừng (lấy từ dataset `khoatrink/pdf2md-out-sbr`).

Mã code mới agent đẩy lên dataset `khoatrink/pdf2md-code` được tải lại mỗi lần chạy ô → không phải sửa
notebook. Tham số từng chế độ nằm ở `scripts/kaggle/presets.json`.

## Agent lấy kết quả

```bash
python scripts/kaggle/kaggle_ctl.py fetch --dataset khoatrink/pdf2md-out-sample --out <thư mục>
python scripts/kaggle/kaggle_ctl.py fetch --dataset khoatrink/pdf2md-out-sbr --out <thư mục>
```

Thư mục nhận được có `output/` (book.md, assets, report.html, _work), `run.log`, `run_info.json`, `env.txt`.
