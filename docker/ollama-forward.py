#!/usr/bin/env python3
"""TCP-форвардер 172.22.0.1:11434 -> 127.0.0.1:11434.

Мост между docker-сетью terralogic (шлюз 172.22.0.1) и Ollama на хосте,
которая слушает только loopback. Позволяет не перенастраивать Ollama
на 0.0.0.0 (без публикации LLM-API в LAN) и не требует sudo.

Запуск: systemd --user сервис ollama-docker-forward.service.
"""

import socket
import threading

LISTEN_HOST = "172.22.0.1"
LISTEN_PORT = 11434
TARGET_HOST = "127.0.0.1"
TARGET_PORT = 11434
BUF = 65536


def pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while True:
            data = src.recv(BUF)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for sock in (src, dst):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client: socket.socket) -> None:
    try:
        upstream = socket.create_connection((TARGET_HOST, TARGET_PORT), timeout=10)
    except OSError:
        client.close()
        return
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    pipe(upstream, client)


def main() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((LISTEN_HOST, LISTEN_PORT))
    server.listen(64)
    print(f"ollama-forward: {LISTEN_HOST}:{LISTEN_PORT} -> {TARGET_HOST}:{TARGET_PORT}")
    while True:
        client, _ = server.accept()
        threading.Thread(target=handle, args=(client,), daemon=True).start()


if __name__ == "__main__":
    main()
