# Simple Python Socket File Transfer CLI

CLI truyền file siêu đơn giản qua TCP socket, chỉ dùng thư viện chuẩn của Python (`socket`, `struct`, `argparse`, `pathlib`) — không cần cài đặt thêm thư viện ngoài.

Phù hợp làm project minh hoạ lập trình mạng socket trong Python:
- Truyền file trực tiếp đến IP/Port đích (không discovery, không mã hoá, không xác thực).
- Đọc/ghi theo từng chunk `64 KiB` nên gửi được file lớn mà không tốn nhiều RAM.
- Xử lý đúng bài toán phân mảnh gói tin trên TCP stream bằng header cố định (`struct`) và hàm `recv_exact`.

## Cách dùng

### 1. Bên nhận (Receiver / Server)

Mở cổng lắng nghe (mặc định `0.0.0.0:9000`, lưu vào thư mục hiện tại `.`):

```bash
python3 file_transfer.py recv
```

Chỉ định đích đến kiểu `cp` với `-o`:
- Nếu là thư mục đang tồn tại hoặc kết thúc bằng `/` (ví dụ `-o ./received/`), file được lưu vào trong thư mục đó với tên gốc:

```bash
python3 file_transfer.py recv -p 9000 -o ./received/
```

- Nếu là đường dẫn file cụ thể (không phải thư mục và không có `/` ở cuối), file nhận được sẽ lưu đúng tên đó:

```bash
python3 file_transfer.py recv -p 9000 -o ./output/new_name.txt --once
```

### 2. Bên gửi (Sender / Client)

```bash
python3 file_transfer.py send <HOST_ĐÍCH> <PORT> <ĐƯỜNG_DẪN_FILE>
```

Ví dụ gửi trên cùng máy (`127.0.0.1`) hoặc qua mạng LAN (`192.168.1.10`):

```bash
python3 file_transfer.py send 127.0.0.1 9000 ./sample.zip
```

## Giao thức truyền (TCP Binary Framing)

Vì TCP là luồng byte liên tục (byte stream) chứ không tự tách thông điệp, mỗi lần truyền sử dụng cấu trúc khung đơn giản sau:

```text
+-------------------+-------------------+------------------------+-------------------------+
| name_len (4 bytes)| file_size (8 bytes)| filename (UTF-8 bytes) | file_data (chunks 64KB) |
| big-endian uint32 | big-endian uint64 | độ dài = name_len      | độ dài = file_size      |
+-------------------+-------------------+------------------------+-------------------------+
```

1. **Sender** đóng gói `name_len` và `file_size` bằng `struct.pack("!IQ", ...)` rồi gửi header + tên file + nội dung file theo từng chunk.
2. **Receiver** dùng `recv_exact(12)` đọc đủ 12 byte header, giải mã kích thước tên file & dữ liệu, lọc tên file an toàn (`Path(...).name`), rồi đọc đúng `file_size` byte ghi xuống đĩa.
3. Sau khi ghi xong toàn bộ dữ liệu, **Receiver** gửi lại `OK` (2 byte) để **Sender** xác nhận bên nhận đã nhận đủ file trước khi đóng kết nối.

## Chạy kiểm thử

```bash
python3 -m unittest -v test_file_transfer.py
```

## Lịch sử phát triển

Kế hoạch các tính năng tiếp theo **và** nhật ký những gì đã hoàn thành (kèm ngày +
commit hash) nằm chung trong [PLAN.md](PLAN.md). File đó được cập nhật liên tục,
không bị xoá sau mỗi đợt làm xong.
