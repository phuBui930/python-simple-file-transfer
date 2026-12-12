#!/usr/bin/env python3

import os, struct, socket, argparse, sys

HEADER_FORMAT = '!IQ' # header 12 byte, bao gồm: 4 byte chỉ độ dài tên file, 8 byte chỉ kích cỡ file



def build_parser():
    parser = argparse.ArgumentParser(
        prog = 'Simple file transfer tool',
    )
    subcommand = parser.add_subparsers(dest='cmds', required=True)

    recv = subcommand.add_parser(
        name='recv',
        aliases=['r', 'receive'],
        description='Receive one or more file into a specified path',
        help='Receive file',
        epilog=f'Example: {sys.argv[0]} receive -p 1234 --ip 0.0.0.0 '
    )
    recv.add_argument('-p', '--port', dest='recv-port', help='Port to listen (default 3667)', default=3667, type=int, metavar='PORT')
    recv.add_argument('--host', '--ip', dest='recv-ip', help='IP address to listen (default 0.0.0.0)', default='0.0.0.0', metavar='IP')
    recv.add_argument('-o', '--out', dest='output', help='Destination file or folder (default current directory)', default='./', metavar='PATH')
    recv.add_argument('--multiple', help='Receive multiple file (only works if PATH is a directory)', action='store_true', dest='is_multiple')

    
    send = subcommand.add_parser(
        name='send',
        aliases=['s', 'transfer', 't'],
        description='Send a file to a listening client',
        help='Send a file',
        epilog=f'Example: {sys.argv[0]} send 192.168.1.1 1234 file.txt'
    )
    send.add_argument('host',  help='IP address of the destination host', metavar='IP')
    send.add_argument('port', type=int, help='Port number of the destination host (default 3667)', default=3667)
    send.add_argument('file', help='File to send')


    return parser
    

def main(a):
    argparser = build_parser()
    args = argparser.parse_args(a)

if __name__ == "__main__":
    raise SystemExit(main(a=None))

