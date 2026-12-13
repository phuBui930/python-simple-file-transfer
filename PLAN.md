# PLAN & JOURNAL — nâng cấp `file_transfer.py`

> **File này không bao giờ bị xoá.** Nó là cuốn sổ của project: phần trên là kế hoạch
> (tương lai), phần dưới là nhật ký (quá khứ, chỉ thêm, không sửa).
>
> **Nghi thức khi một việc xong:**
> 1. Cắt khối chi tiết của việc đó ra khỏi mục *Đang làm / Tiếp theo*.
> 2. Dán **một dòng** xuống mục *Nhật ký hoàn thành*, mở đầu bằng **thời điểm commit**
>    (`HH:MM`, giờ máy). Không ghi hash: hash chỉ biết được *sau* khi commit, còn
>    `git log --follow PLAN.md` đã trỏ về đúng commit rồi.
> 3. Chỉ đánh dấu xong khi code chạy được **và** entry nằm chung commit với code —
>    một việc, một commit.
>
> Cập nhật lần cuối: **2026-12-13**

---

## Trạng thái hiện tại

| Hạng mục | Trạng thái |
| --- | --- |
| Header `!IQ` 12 byte (độ dài tên + kích thước file) | ✅ có |
| Gửi/nhận theo chunk 64 KiB, `recv_exact()` | ✅ có |
| ACK `OK` sau khi ghi xong | ✅ có |
| CLI `send` / `recv` với `--host`, `--port`, `-o`, `--multiple` | ✅ có |
| Xử lý lỗi & timeout phía CLI (exit code, không traceback) | ✅ có |
| Checksum SHA-256 | ❌ chưa |
| Mã hoá payload | ❌ chưa |
| Test tự động (`test_file_transfer.py`) | ❌ chưa có file, dù README đã nhắc |

---

## Đang làm / Tiếp theo

### Giai đoạn 1 — Checksum (Kiểm tra toàn vẹn file)

**Mục tiêu:** file nhận được khớp 100% từng bit với file gốc; phát hiện hỏng dữ liệu
(lỗi ổ đĩa, lỗi RAM, hoặc dữ liệu bị sửa trên đường truyền).

**Thiết kế:**
- Thuật toán: `hashlib.sha256()` — thư viện chuẩn, digest cố định **32 bytes**, không cần cài thêm gói.
- Tính theo luồng (streaming), không đọc file 2 lần, không tốn thêm RAM:
  - Bên gửi: trong vòng lặp chunk `64 KiB`, vừa `sock.sendall(chunk)` vừa `hasher.update(chunk)`.
  - Bên nhận: trong vòng lặp `conn.recv(...)`, vừa `f.write(chunk)` vừa `hasher.update(chunk)`.
- Truyền & đối chiếu:
  - Sau `file_size` byte nội dung, bên gửi gửi tiếp **32 bytes** `hasher.digest()`.
  - Bên nhận đọc đủ 32 bytes bằng `recv_exact(conn, 32)` rồi so với digest tự tính:
    - khớp → `b"OK"`;
    - lệch → xoá file rác vừa ghi và gửi `b"ERR"` (hoặc đóng kết nối kèm thông báo).

**Điều kiện xong:** có test truyền file bình thường + test giả lập sửa 1 byte trên
đường truyền và bên nhận phải phát hiện ra.

### Giai đoạn 2 — Chuẩn hoá Header v2

Nâng `HEADER_FORMAT` để bật/tắt linh hoạt checksum và mã hoá:
- thêm `flags` (1 byte): bit 0 = có checksum, bit 1 = có mã hoá;
- thêm `salt` / `nonce` (16–24 bytes) vào metadata trước `file_data`.

**Lưu ý:** đổi header là **breaking change** với mọi bản đang chạy. Nên thêm magic +
version byte ngay từ đầu để bên nhận từ chối gói tin lạ thay vì đọc rác rồi treo.

### Giai đoạn 3 — Mã hoá Payload

Mã hoá `file_data` trước khi đẩy xuống socket để người nghe lén (Wireshark) không đọc được.

**Hai lựa chọn:**
1. **`cryptography` + AES-256-GCM** (khuyên dùng nếu được `pip install`) — mã hoá và
   xác thực toàn vẹn trong một primitive, không tự chế crypto.
2. **Thuần thư viện chuẩn** (nếu bắt buộc 0 dependency) — `hashlib.pbkdf2_hmac("sha256",
   password, salt, 100_000)` để ra khoá 32 bytes; keystream từ `SHA-256(counter)` XOR với
   dữ liệu từng chunk; kèm `hmac` để kiểm tra toàn vẹn.

**CLI & giao thức:**
```bash
python3 file_transfer.py recv -p 9000 -o ./nhan/ --password mysecret
python3 file_transfer.py send 127.0.0.1 9000 secret.zip --password mysecret
```
- Thêm `--password` (hoặc `--key`) cho cả `send` và `recv`.
- Mỗi lần gửi sinh `salt`/`nonce` mới → cùng mật khẩu vẫn ra bản mã khác nhau.
- Sai mật khẩu **phải** bị phát hiện (qua authentication tag) và không được lưu file rác.

**Điều kiện xong:** test đúng mật khẩu (giải mã khớp file gốc) + test sai mật khẩu
(báo lỗi, không lưu file hỏng).

### Giai đoạn 4 — Hoàn thiện tài liệu

- Cập nhật sơ đồ gói tin mới vào `README.md`.
- Chạy toàn bộ `unittest` và kiểm thử thực tế trên 2 terminal.

---

## Nhật ký hoàn thành

> Mới nhất ở trên. Một dòng một việc, mở đầu bằng thời điểm commit. Chi tiết "tại sao"
> thì để trong commit message, ở đây chỉ cần đủ để sau này tra ngược ra commit.

### 2026-12-13
- 21:46 — 📝 **Journal ghi thời điểm commit thay vì hash** — bỏ hash khỏi mọi entry, thay bằng `HH:MM`.
- 21:45 — 📝 **Chốt quy ước journal** — một entry cho mỗi commit, entry nằm ngay trong commit chứa thay đổi.
- 21:41 — ✅ **Xử lý lỗi & timeout phía CLI** — `main()` bắt `TimeoutError`/`OSError`, in một dòng và trả exit code `1` thay vì traceback; `serve()` có nhánh timeout riêng và trả status khác `0` khi nhận thất bại; `--multiple` với PATH là file bị chặn bằng `SystemExit`; gộp predicate `is_dir_dest()` dùng chung, xoá dead code sau `recv_exact()`.
- 12:06 — ✅ **Khung truyền file cơ bản** — header `!IQ` 12 byte, `recv_exact()`, chunk 64 KiB, ACK `OK`, CLI `send`/`recv`.
- 12:06 — 📝 **Tái cấu trúc `PLAN.md`** thành plan + journal một file, để lịch sử không bị xoá mất mỗi lần xong việc.
