# Simple Python Socket File Transfer CLI

<p align=center >
    <img src="screenshot.png">
</p>

CLI truyền file siêu đơn giản qua TCP socket, chỉ dùng thư viện chuẩn của Python (`socket`, `struct`, `argparse`, `pathlib`, `hashlib`) — không cần cài đặt thêm thư viện ngoài.

Phù hợp làm project minh hoạ lập trình mạng socket trong Python:
- Truyền file trực tiếp đến IP/Port đích (không mã hoá, không xác thực).
- Đọc/ghi theo từng chunk `64 KiB` nên gửi được file lớn mà không tốn nhiều RAM.
- Xử lý đúng bài toán phân mảnh gói tin trên TCP stream bằng header cố định (`struct`) và hàm `recv_exact()`.
- Kiểm tra toàn vẹn end-to-end bằng SHA-256: bên nhận chỉ ghi file đích sau khi hash khớp.

## Cách dùng

### 1. Bên nhận (Receiver / Server)

Mở cổng lắng nghe (mặc định `0.0.0.0:3667`, lưu vào thư mục hiện tại `.`):

```bash
python3 file_transfer.py recv
```

Chỉ định đích đến kiểu `cp` với `-o`:
- Nếu là thư mục đang tồn tại hoặc kết thúc bằng `/` (ví dụ `-o ./received/`), file được lưu vào trong thư mục đó với tên gốc:

```bash
python3 file_transfer.py recv -p 3667 -o ./received/
```

- Nếu là đường dẫn file cụ thể (không phải thư mục và không có `/` ở cuối), file nhận được sẽ lưu đúng tên đó:

```bash
python3 file_transfer.py recv -p 3667 -o ./output/new_name.txt
```

Mặc định server nhận xong một file rồi thoát. Thêm `--multiple` để phục vụ nhiều kết nối liên tiếp (chỉ hợp lệ khi `-o` là thư mục). Có thể đặt timeout bằng `--timeout <giây>` (mặc định `30`).

### 2. Bên gửi (Sender / Client)

```bash
python3 file_transfer.py send <HOST_ĐÍCH> <PORT> <ĐƯỜNG_DẪN_FILE> [--timeout <giây>]
```

Ví dụ gửi trên cùng máy (`127.0.0.1`) hoặc qua mạng LAN (`192.168.1.10`):

```bash
python3 file_transfer.py send 127.0.0.1 3667 ./sample.zip
```

Lệnh trả exit code `0` khi gửi thành công, `1` khi lỗi/timeout/ACK sai (in một dòng lỗi ra `stderr`, không in traceback).

## Giao thức truyền (TCP Binary Framing)

Vì TCP là luồng byte liên tục (byte stream) chứ không tự tách thông điệp, mỗi lần truyền sử dụng khung sau (17 byte header, thứ tự big-endian `!`):

```text
+------------------+-------+-----------------+------------------+---------------------+--------------------------+------------------+
| magic (4 bytes)  | flags | name_len        | file_size        | filename            | file_data (64KB chunks)  | sha256 (32 bytes)|
| b"PFTP"          | uint8 | big-endian u32  | big-endian u64   | độ dài = name_len   | độ dài = file_size       | digest plaintext |
+------------------+-------+-----------------+------------------+---------------------+--------------------------+------------------+
```

`flags`: bit 0 = payload có mã hoá, bits [3:1] = version, bits [7:4] dự phòng (bên nhận bỏ qua). Hiện tại version = 0, chưa bật mã hoá, và checksum **luôn** được gửi.

1. **Sender** `struct.pack("!4sBIQ", ...)` rồi gửi header + tên file + nội dung file theo từng chunk `64 KiB`, đồng thời `hasher.update(chunk)`.
2. **Receiver** đọc đủ 17 byte header, kiểm tra magic, đọc tên file (`name_len` byte) và lọc an toàn bằng `Path(...).name`.
3. Receiver ghi dữ liệu vào `<đích>.part` (không ghi thẳng file đích), vừa ghi vừa hash luồng.
4. Sender gửi tiếp **32 byte** SHA-256 của plaintext. Receiver:
   - `f.flush()` + `os.fsync()` rồi đóng file,
   - đọc lại `.part` từ đĩa và hash lần hai,
   - so sánh **cả hai** hash với digest của sender: khác nhau → phân biệt được hỏng do *đường truyền/framing* hay do *ghi đĩa*,
   - khớp → `os.replace(".part", đích)` (atomic) rồi mới gửi `b"OK "`.
5. Lỗi ở bất kỳ bước nào: receiver gửi `b"ERR"`, xoá `.part`, giữ nguyên file đích cũ nếu có. Sender coi `ERR` hoặc ACK không hợp lệ là thất bại và trả exit code `1`.

Digest luôn tính trên **plaintext**, nên có thể đối chiếu trực tiếp với `sha256sum <file>` bên ngoài.

## Chạy kiểm thử

Chưa có bộ test tự động trong repo (xem *Giai đoạn 4* trong [PLAN.md](PLAN.md)). Hiện tại kiểm thử bằng tay: mở hai terminal, chạy `recv` ở một bên và `send` ở bên kia, rồi so sánh:

```bash
sha256sum ./sample.zip ./received/sample.zip
```

## Lịch sử phát triển

Kế hoạch các tính năng tiếp theo **và** nhật ký những gì đã hoàn thành (kèm thời điểm commit) nằm chung trong [PLAN.md](PLAN.md). File đó được cập nhật liên tục, không bị xoá sau mỗi đợt làm xong.
