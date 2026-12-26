# Báo Telegram từ notebook Kaggle / Colab

## 1. Tạo bot, lấy BOT_TOKEN

1. Mở Telegram, tìm **@BotFather** (có dấu tích xanh) → bấm **Start**.
2. Gõ `/newbot` → đặt tên hiển thị (vd `Notebook bao xong`) → đặt username kết thúc bằng `bot`
   (vd `khoa_notebook_bot`).
3. BotFather trả về một dòng dạng `123456789:AAH...` — đó là **BOT_TOKEN**. Giữ bí mật (ai có token là
   điều khiển được bot). Lộ thì vào @BotFather → `/revoke` để đổi token.

## 2. Lấy CHAT_ID

1. Tìm bot vừa tạo (theo username) → bấm **Start** và nhắn một câu bất kỳ, vd `hi`.
2. Mở trình duyệt: `https://api.telegram.org/bot<BOT_TOKEN>/getUpdates` (thay `<BOT_TOKEN>`, giữ chữ `bot`).
3. Tìm đoạn `"chat":{"id":123456789` → số đó là **CHAT_ID**. Thấy `"result":[]` thì nhắn bot thêm một câu
   rồi tải lại trang.

## 3. Lưu vào secret (không ghi trong code)

- **Kaggle**: notebook → **Add-ons → Secrets → Add Secret**: `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID`
  → tick ô gắn vào notebook. Bật **Internet: On**.
- **Colab**: biểu tượng **chìa khoá** ở thanh trái → **Add new secret**: hai tên như trên → bật
  **Notebook access**.

## 4. Dùng trong notebook

Dán `scripts/telegram_notify.py` vào ô đầu tiên (hoặc tải file lên rồi `from telegram_notify import *`).

```python
notify("Bắt đầu train")                      # thử ngay: điện thoại phải nhận được tin
install_error_hook("Đồ án CNN")              # tuỳ chọn: ô nào lỗi cũng báo, không cần bọc

progress = Progress(every=5, total=EPOCHS)    # tuỳ chọn: báo mỗi 5 epoch
with notify_on_error("train"):               # báo traceback rút gọn nếu crash
    for epoch in range(1, EPOCHS + 1):
        loss, acc = train_one_epoch()
        progress(epoch, loss=loss, acc=acc)

send_figure(caption="Biểu đồ loss")          # tuỳ chọn: gửi hình matplotlib đang vẽ
send_file("history.csv", caption="log")      # tuỳ chọn: gửi file nhỏ (≤ 50 MB)
notify_done("Đồ án CNN", loss=loss, acc=acc)  # ô cuối: báo xong + thời gian + số liệu
```

## pdf2md

`scripts/kaggle/remote_run.py` tự báo khi xong / lỗi / lưu kết quả lỗi nếu notebook có hai secret
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (không cần sửa ô notebook).
