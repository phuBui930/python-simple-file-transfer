#!/usr/bin/env python3

import argparse
import os
import socket
import struct
import sys
import hashlib
import tempfile

# Wire header (17 bytes, network / big-endian order '!'):
#   [0..3]   bytes ('4s') : Byte magic định danh giao thức.
#   [4]      uint8  ('B') : Byte chứa các flag (LSB = bit 0, MSB = bit 7):
#                             - bit    [0]   (1b, 0|1)  : Bật mã hoá nội dung file
#                             - bits [3:1] (3b, 0..7) : số phiên bản
#                             - bits [7:4] (4b)       : dự phòng (TX: 0, RX: ignore)
#   [5..8]   uint32 ('I') : Độ dài tên file theo byte (uint32).
#   [9..16]  uint64 ('Q') : Độ dài payload (uint64).
HEADER_FORMAT = "!4sBIQ"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  
CHUNK_SIZE = 64 * 1024  # Doc/gui moi lan 64 KB
ACK_OK = b"OK "
ACK_LEN=len(ACK_OK)
ACK_ERR = b"ERR"
MAGIC=b'PFTP'
ENCRYPTED_MASK= 0b1
VERSION_MASK = 0b111
VERSION = 0
VERSION_BITSHIFT = 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog='Simple file transfer tool',
    )
    subcommand = parser.add_subparsers(dest='cmd', required=True)

    recv = subcommand.add_parser(
        name='recv',
        description='Receive one or more file into a specified path',
        help='Receive file',
        epilog=f'Example: {sys.argv[0]} recv -p 1234 --ip 0.0.0.0 '
    )
    recv.add_argument('-p', '--port', dest='recv_port', help='Port to listen (default 3667)', default=3667, type=int, metavar='PORT')
    recv.add_argument('--host', '--ip', dest='recv_ip', help='IP address to listen (default 0.0.0.0)', default='0.0.0.0', metavar='IP')
    recv.add_argument('-o', '--out', dest='out_file', help='Destination file or folder (default current directory)', default='./', metavar='PATH')
    recv.add_argument('--multiple', help='Receive multiple file (only works if PATH is a directory)', action='store_true', dest='is_multiple')
    recv.add_argument('--timeout', help='Set timeout for connection (default 30s)', type=float, default=30.0)

    send = subcommand.add_parser(
        name='send',
        description='Send a file to a listening client',
        help='Send a file',
        epilog=f'Example: {sys.argv[0]} send 192.168.1.1 1234 file.txt'
    )
    send.add_argument('host', help='IP address of the destination host', metavar='IP')
    send.add_argument('port', type=int, help='Port number of the destination host (default 3667)', default=3667)
    send.add_argument('file', help='File to send')
    send.add_argument('--timeout', required=False, help='Connection timeout (default 30s)', type=float, default=30.0)

    return parser


def print_progress(done, total, action):
    """In tien trinh phan tram tren 1 dong."""
    if total == 0:
        percent = 100
    else:
        percent = int(done * 100 / total)
    print(f"\r{action}: {percent}% ({done}/{total} bytes)", end="", flush=True)


def send_file(host, port, file_path, timeout=30.0):
    filename = os.path.basename(os.fspath(file_path))
    filename_bytes = filename.encode("utf-8")
    file_size = os.path.getsize(file_path)
    isencrypted = False

    header = struct.pack(HEADER_FORMAT, MAGIC, ((VERSION_MASK & VERSION) << VERSION_BITSHIFT ) | 0b0  , len(filename_bytes), file_size) 
    print(f'Connecting to {host}:{port}')
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(header)
        sock.sendall(filename_bytes)
        sent = 0
        h = hashlib.sha256()
        with open(file_path, 'rb') as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk: break
                sock.sendall(chunk)
                h.update(chunk)
                sent += len(chunk)
                print_progress(sent, file_size, 'Sent')
        if file_size == 0:
            print_progress(0, 0, 'Sent')
        print()
        if sent != file_size:
            raise RuntimeError(
                f'File size changed during transfer ({sent} != {file_size})'
            )
        sock.sendall(h.digest())
        ack = recv_exact(sock, ACK_LEN)
        if ack == ACK_OK:
            print(f'Done! ({sent} bytes sent)')
        elif ack == ACK_ERR:
            raise RuntimeError('An error occurred while transferring the file')
        else:
            raise RuntimeError(f'Invalid response from {host}:{port}: {ack!r}')


def recv_exact(conn, lnt):
    data = bytearray()
    while len(data) < lnt:
        chunk = conn.recv(lnt-len(data))
        if not chunk:
            raise ConnectionError('Connection lost')
        data.extend(chunk)
    return bytes(data)


def is_dir_dest(path):
    return path.endswith("/") or path.endswith("\\") or os.path.isdir(path)


def get_dest_path(dest, filename):
    if is_dir_dest(dest):
        os.makedirs(dest, exist_ok=True)
        return os.path.join(dest, filename)

    parent = os.path.dirname(dest)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return dest


def sha256_file(path):
    """Hash of the file as it exists on disk (read back from byte 0)."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b''):
            h.update(chunk)
    return h.digest()


def receive_one_file(conn, addr, dest):
    header = recv_exact(conn, HEADER_SIZE)
    magic, flags, name_len, file_size = struct.unpack(HEADER_FORMAT, header)
    if magic != MAGIC:
        raise ConnectionError('Invalid protocol')
    isencrypted = (flags & ENCRYPTED_MASK) != 0

    if name_len == 0 or name_len > 4096:
        raise ValueError(f'Invalid file name length: {name_len}')
    raw_name = recv_exact(conn, name_len).decode("utf-8")
    safe_name = os.path.basename(raw_name.replace("\\", "/"))
    if not safe_name or safe_name in (".", ".."):
        raise ValueError(f"invalid file name {raw_name}")

    received = 0
    dest_path = get_dest_path(dest, safe_name)
    fd, temp_path = tempfile.mkstemp(suffix='.part', dir=os.path.dirname(dest_path))
    stream_hasher = hashlib.sha256()  # hash while receiving: separates network from disk faults
    verified = False
    try:
        with os.fdopen(fd, 'w+b') as f:
            while received < file_size:
                chunk = recv_exact(conn, min(CHUNK_SIZE, file_size - received))
                f.write(chunk)
                stream_hasher.update(chunk)
                received += len(chunk)
                print_progress(received, file_size, 'Received')
            f.flush()
            os.fsync(fd)  # push to the device before reading it back

        digest = recv_exact(conn, 32)  # sender's SHA-256 of the plaintext
        disk_digest = sha256_file(temp_path)  # SHA-256 of what actually landed on disk
        if disk_digest != digest:
            stage = 'network/framing' if stream_hasher.digest() != digest else 'disk write'
            raise ValueError(f'File hash mismatch (suspected {stage} corruption)')

        verified = True
        os.replace(temp_path, dest_path)
    except Exception:
        if not verified:  # keep a fully received file if only the rename failed
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
        try:
            conn.sendall(ACK_ERR)
        except OSError:
            pass
        raise

    print()
    conn.sendall(ACK_OK)
    print(f'Complete! File {raw_name} saved ({received} bytes)')


def serve(host, port, dest, multiple=False, timeout=30.0):
    if multiple and not is_dir_dest(dest):
        raise SystemExit(
            '--multiple requires PATH to be an existing directory '
            'or to end with "/"'
        )

    status = 0
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sv_sock:
        sv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sv_sock.bind((host, port))
        sv_sock.listen(5)
        if multiple:
            print('Press Ctrl-C to exit')
        while True:
            conn, addr = sv_sock.accept()
            conn.settimeout(timeout)
            with conn:
                try:
                    receive_one_file(conn, addr, dest)
                except TimeoutError:
                    print(f'Timeout receiving file from {addr[0]}:{addr[1]}',
                          file=sys.stderr)
                    status = 1
                except (OSError, ValueError) as exc:
                    print(f'Error receiving file from {addr[0]}:{addr[1]}: {exc}',
                          file=sys.stderr)
                    status = 1

            if not multiple:
                break
    return status


def main(a=None):
    argparser = build_parser()
    args = argparser.parse_args(a)
    try:
        if args.cmd == 'send':
            send_file(args.host, args.port, args.file, args.timeout)
            return 0
        return serve(args.recv_ip, args.recv_port, args.out_file,
                     args.is_multiple, args.timeout)
    except TimeoutError:
        print('Error: connection timed out', file=sys.stderr)
        return 1
    except (OSError, RuntimeError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(a=None))
