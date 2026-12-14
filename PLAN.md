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
> Cập nhật lần cuối: **2026-12-14**

---

## Trạng thái hiện tại

| Hạng mục | Trạng thái |
| --- | --- |
| Header `!4sBIQ` 17 byte: magic `PFTP`, flags (version + cờ mã hoá), `name_len`, `file_size` | ✅ có |
| Gửi/nhận theo chunk 64 KiB, `recv_exact()` | ✅ có |
| SHA-256 cho cả file, digest 32 byte gửi sau payload, tính trên plaintext | ✅ có |
| Ghi ra `<đích>.part`, `flush` + `fsync`, rồi `os.replace` (không đụng file cũ khi lỗi) | ✅ có |
| Hash lại file từ đĩa trước khi ACK; phân biệt hỏng `network/framing` vs `disk write` | ✅ có |
| ACK `OK ` / `ERR`; sender kiểm tra nội dung ACK chứ không chỉ độ dài | ✅ có |
| CLI `send` / `recv` với `--ip`, `--port`, `-o`, `--multiple`, `--timeout`, exit code | ✅ có |
| Kiểm tra `version` trong flags và từ chối gói có bit mã hoá khi chưa hỗ trợ | ❌ chưa |
| Mã hoá payload (bit 0 của `flags` đã dành chỗ) | ❌ chưa |
| `tempfile.mkstemp` thay cho `<đích>.part` cố định (chống symlink/race) | ❌ chưa |
| Test tự động trong repo | ❌ chưa có file |

---

## Đang làm / Tiếp theo

> Giai đoạn 1 (checksum SHA-256) đã xong — xem nhật ký ngày 2026-12-14 bên dưới.

### Giai đoạn 2 — Header v2: phần còn lại

- **Đã xong:** header 17 byte `!4sBIQ` gồm magic `PFTP`, `flags` (bit 0 = mã hoá,
  bits [3:1] = version, bits [7:4] dự phòng), `name_len`, `file_size`. Bên nhận đã
  kiểm tra magic để từ chối gói lạ.
- **Còn lại:** thêm trường `nonce` (và `salt` nếu chọn phương án thuần stdlib) ngay
  sau `flags`, chỉ làm khi bắt tay vào Giai đoạn 3.
- **Còn lại:** bên nhận phải tách `version = (flags >> 1) & 0b111` và từ chối gói có
  version lạ, cũng như từ chối `isencrypted = 1` khi chưa hỗ trợ — hiện tại gói tin
  v1 sẽ bị hiểu sai thay vì bị từ chối dứt khoát.

### Giai đoạn 3 — Mã hoá Payload

Mã hoá `file_data` trước khi đẩy xuống socket để người nghe lén (Wireshark) không đọc được.

**Hai lựa chọn:**
1. **`cryptography` + AES-256-GCM** (khuyên dùng nếu được `pip install`) — mã hoá và
   xác thực toàn vẹn trong một primitive, không tự chế crypto.
2. **Thuần thư viện chuẩn** (nếu bắt buộc 0 dependency) — `hashlib.pbkdf2_hmac("sha256",
   password, salt, 100_000)` để ra khoá 32 bytes; keystream từ `SHA-256(counter)` XOR với
   dữ liệu từng chunk; kèm `hmac` để kiểm tra toàn vẹn.

**Quyết định đã chốt (chưa code):**
- Mã hoá **cả file như một luồng**, không đóng khung từng chunk: `payload_size` là
  kích thước ciphertext (plaintext + 16 với GCM, + 32 với keystream + HMAC), nên không
  cần `len(4B) | ciphertext` mỗi record và không cần file tạm chứa ciphertext.
- `nonce` ngẫu nhiên **mỗi file**, gửi trong header, tuyệt đối không tái sử dụng;
  GCM giới hạn ~64 GiB cho một cặp (key, nonce).
- Đưa `header + filename` vào **AAD**, nếu không kẻ tấn công sửa được `payload_size`
  hoặc tên file mà authentication tag vẫn hợp lệ.
- Trailer vẫn là SHA-256 của **plaintext** để so được với `sha256sum`; khi bật AEAD thì
  checksum trở nên dư thừa, nên dự kiến có `--checksum auto|on|off` (auto = tắt khi mã hoá).
- Đổi tên field `file_size` → `payload_size` khi bật mã hoá, để không ai đem nó so với
  `os.path.getsize()`.
- Bên nhận chỉ được `os.replace()` **sau** khi `decryptor.finalize()` xác thực tag:
  streaming decrypt trả plaintext trước khi biết dữ liệu có bị sửa hay không.

**CLI & giao thức:**
```bash
python3 file_transfer.py recv -p 3667 -o ./nhan/ --password mysecret
python3 file_transfer.py send 127.0.0.1 3667 secret.zip --password mysecret
```
- Thêm `--password` (hoặc `--key`) cho cả `send` và `recv`.
- Capability nằm trong `flags` của header, không nằm trên CLI: bên nhận đọc `flags` rồi
  tự chọn đường giải mã, thứ duy nhất phải khớp giữa hai bên là `--password`.
- Sai mật khẩu **phải** bị phát hiện (qua authentication tag) và không được lưu file rác.

**Điều kiện xong:** test đúng mật khẩu (giải mã khớp file gốc) + test sai mật khẩu
(báo lỗi, `.part` bị xoá, file đích cũ không bị đụng).

### Giai đoạn 4 — Test tự động & hoàn thiện tài liệu

- `tests/test_transfer.py` dùng `pytest`, dựng sender/receiver bằng subprocess. Server
  chưa in gì khi bắt đầu listen, nên thêm một dòng `Listening on <ip>:<port>` ra stdout
  rồi cho test chờ đọc đúng dòng đó — tránh `sleep` và tránh cảnh test `connect()` thử
  làm mất slot kết nối duy nhất khi không có `--multiple`.
- Các case đã kiểm tay và cần chuyển thành test: file bình thường, file 0 byte, sửa 1
  byte trên đường truyền (TCP proxy ở giữa), ACK sai (`b"XYZ"`), file đổi kích thước
  giữa `getsize` và lúc đọc (FIFO), port đóng, hai chiều timeout, sai mật khẩu.
- Cập nhật lại sơ đồ gói tin trong `README.md` sau khi thêm `nonce`/`salt`.
- Dọn nốt các điểm hardening còn treo: ghi file theo symlink, giới hạn `file_size`
  (chống disk-fill), `tempfile.mkstemp` thay `.part` cố định, `fsync` thư mục sau
  `os.replace`, Ctrl-C ở `--multiple` in traceback, tên file do bên gửi đặt bị in
  thẳng ra terminal (log injection).

---

## Nhật ký hoàn thành

> Mới nhất ở trên. Một dòng một việc, mở đầu bằng thời điểm commit. Chi tiết "tại sao"
> thì để trong commit message, ở đây chỉ cần đủ để sau này tra ngược ra commit.

### 2026-12-14
- 15:16 — ✅ **Checksum SHA-256, verify từ đĩa, header v2** — đổi header sang `!4sBIQ` (magic `PFTP` + `flags` chứa version và cờ mã hoá); sender gửi 32 byte digest plaintext sau payload; receiver ghi `<đích>.part`, `flush` + `fsync`, đóng file rồi hash lại từ đĩa và chỉ `os.replace` khi khớp, nhờ vậy phân biệt được hỏng `network/framing` hay `disk write`; ACK đổi thành `OK ` / `ERR`. Sửa hai lỗi major: sender kiểm tra nội dung ACK (`RuntimeError` thay cho exit 0 im lặng, `main()` bắt thêm `RuntimeError`) và guard `sent != file_size` chặn file đổi kích thước giữa chừng trước khi gửi digest; `.part` luôn bị xoá khi lỗi, file đích cũ không bị đụng.

### 2026-12-13
- 21:46 — 📝 **Journal ghi thời điểm commit thay vì hash** — bỏ hash khỏi mọi entry, thay bằng `HH:MM`.
- 21:45 — 📝 **Chốt quy ước journal** — một entry cho mỗi commit, entry nằm ngay trong commit chứa thay đổi.
- 21:41 — ✅ **Xử lý lỗi & timeout phía CLI** — `main()` bắt `TimeoutError`/`OSError`, in một dòng và trả exit code `1` thay vì traceback; `serve()` có nhánh timeout riêng và trả status khác `0` khi nhận thất bại; `--multiple` với PATH là file bị chặn bằng `SystemExit`; gộp predicate `is_dir_dest()` dùng chung, xoá dead code sau `recv_exact()`.
- 12:06 — ✅ **Khung truyền file cơ bản** — header `!IQ` 12 byte, `recv_exact()`, chunk 64 KiB, ACK `OK`, CLI `send`/`recv`.
- 12:06 — 📝 **Tái cấu trúc `PLAN.md`** thành plan + journal một file, để lịch sử không bị xoá mất mỗi lần xong việc.
