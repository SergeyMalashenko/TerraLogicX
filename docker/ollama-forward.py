#!/usr/bin/env python3
"""TCP-форвардер на Ollama, которая слушает только loopback.

Мосты между Ollama 127.0.0.1:11434 и внешними интерфейсами без перенастройки
Ollama на 0.0.0.0 и без sudo. Запускается systemd --user сервисами:

- ollama-docker-forward.service — 172.22.0.1:11434 (шлюз docker-сети
  terralogic) для контейнеров рабочей станции;
- ollama-lan-forward.service — 192.168.55.100:11434 (USB-линк) для Jetson
  (promo-сервис userbot).

Адреса можно переопределить переменными окружения (unit-сервисы задают
Environment=): FORWARD_LISTEN_HOST/PORT, FORWARD_TARGET_HOST/PORT.
Без переменных поведение прежнее: 172.22.0.1:11434 -> 127.0.0.1:11434.
"""

import os
import socket
import threading

LISTEN_HOST = os.environ.get("FORWARD_LISTEN_HOST", "172.22.0.1")
LISTEN_PORT = int(os.environ.get("FORWARD_LISTEN_PORT", "11434"))
TARGET_HOST = os.environ.get("FORWARD_TARGET_HOST", "127.0.0.1")
TARGET_PORT = int(os.environ.get("FORWARD_TARGET_PORT", "11434"))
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
