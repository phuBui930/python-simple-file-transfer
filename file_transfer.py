#!/usr/bin/env python3

import argparse
import os
import socket
import struct
import sys

HEADER_FORMAT = '!IQ' # header 12 byte, bao gồm: 4 byte chỉ độ dài tên file, 8 byte chỉ kích cỡ file
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 12 byte
CHUNK_SIZE = 64 * 1024  # Doc/gui moi lan 64 KB
ACK_OK = b"OK"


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

    header = struct.pack(HEADER_FORMAT, len(filename_bytes), file_size) # header 12 byte, bao gồm: 4 byte chỉ độ dài tên file, 8 byte chỉ kích cỡ file
    print(f'Connecting to {host}:{port}')
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(header)
        sock.sendall(filename_bytes)
        sent = 0
        with open(file_path, 'rb') as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk: break
                sock.sendall(chunk)
                sent += len(chunk)
                print_progress(sent, file_size, 'Sent')
        if file_size == 0:
            print_progress(0, 0, 'Sent')
        print()
        ack = recv_exact(sock, len(ACK_OK))
        if not ack:
            raise RuntimeError(f'Invalid response from {host}:{port}')
        print(f'Done! ({sent} bytes sent)')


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


def receive_one_file(conn, addr, dest):
    header = recv_exact(conn, HEADER_SIZE)
    name_len, file_size = struct.unpack(HEADER_FORMAT, header)
    if name_len == 0 or name_len > 4096:
        raise ValueError(f'Invalid file name length: {name_len}')
    raw_name = recv_exact(conn, name_len).decode("utf-8")
    safe_name = os.path.basename(raw_name.replace("\\", "/"))
    if not safe_name or safe_name in (".", ".."):
        raise ValueError(f"invalid file name {raw_name}")

    received = 0
    dest_path = get_dest_path(dest, safe_name)
    with open(dest_path, 'wb') as f:
        while received < file_size:
            chunk = recv_exact(conn, min(CHUNK_SIZE, file_size - received))
            f.write(chunk)
            received += len(chunk)
            print_progress(received, file_size, 'Received')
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
    except OSError as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(a=None))
