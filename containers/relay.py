#!/usr/bin/env python3
"""Tiny TCP relay for reviewing a session's app: listen on 0.0.0.0:<listen>, forward to localhost:<target>.

The apps agents build bind 127.0.0.1 inside their container, which Docker's port publishing can't reach.
Run inside the review container: `python3 /opt/relay.py 18050 8050` makes the app's port 8050 reachable from the
Mac at http://127.0.0.1:<published port>, without changing the app's own bind address. Standard library only.
"""
import socket
import sys
import threading


def pipe(src, dst):
    try:
        while data := src.recv(65536):
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client, target):
    try:
        upstream = socket.create_connection(("localhost", target), timeout=5)   # tries 127.0.0.1 and ::1
    except OSError:
        client.close()   # the app isn't up (yet)
        return
    upstream.settimeout(None)
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    pipe(upstream, client)
    client.close()
    upstream.close()


def main():
    listen, target = int(sys.argv[1]), int(sys.argv[2])
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", listen))
    server.listen(64)
    while True:
        client, _ = server.accept()
        threading.Thread(target=handle, args=(client, target), daemon=True).start()


if __name__ == "__main__":
    main()
