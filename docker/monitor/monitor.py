#!/usr/bin/env python3
"""Watchdog инфраструктуры TerraLogicX.

Проверяет компоненты системы по HTTP и при изменении состояния шлёт
алерты в группу поддержки через endpoint /system-alert Telegram-бота
(прямой доступ в Telegram с рабочей станции заблокирован провайдером,
поэтому доставка — через бота на Jetson).

Проверки: 6 MCP-сервисов docker-сети, Ollama на хосте, webhook бота на
Jetson, свободное место на диске case-store. Анти-флап: алерт после
MIN_STREAK подряд идущих падений, восстановление — сразу по успеху.

Конфигурация — env:
  BOT_ALERT_URL      (default http://192.168.55.1:8088/system-alert)
  SYSTEM_ALERT_TOKEN (обязателен для доставки; без него — только логи)
  CHECK_INTERVAL_S   (default 60)
  DISK_FREE_MIN_PCT  (default 15)
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import sys
import time
import urllib.parse

BOT_ALERT_URL = os.environ.get(
    "BOT_ALERT_URL", "http://192.168.55.1:8088/system-alert"
)
ALERT_TOKEN = os.environ.get("SYSTEM_ALERT_TOKEN", "").strip()
INTERVAL_S = int(os.environ.get("CHECK_INTERVAL_S", "60"))
DISK_FREE_MIN_PCT = int(os.environ.get("DISK_FREE_MIN_PCT", "15"))
DISK_PATH = "/data/case-store"

OK_CODES = (200, 400, 405, 406)
MIN_STREAK = 2
TIMEOUT_S = 6

# (имя, метод, url, тело)
CHECKS: list[tuple[str, str, str, bytes | None]] = [
    ("pynspd", "GET", "http://pynspd:8001/mcp", None),
    ("pyosm", "GET", "http://pyosm:8002/mcp", None),
    ("py2gis", "GET", "http://py2gis:8003/mcp", None),
    ("pyrgis", "GET", "http://pyrgis:8005/mcp", None),
    ("geodocs", "GET", "http://geodocs:8006/mcp", None),
    ("engine", "GET", "http://engine:8004/mcp", None),
    ("ollama", "GET", "http://host.docker.internal:11434/api/version", None),
    ("bot-webhook", "POST", "http://192.168.55.1:8088/robokassa/result", b""),
]


def http_status(method: str, url: str, body: bytes | None) -> int:
    """HTTP-статус ответа (только заголовки); исключение — при сбое."""
    parsed = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=TIMEOUT_S)
    path = parsed.path or "/"
    conn.request(method, path, body=body)
    try:
        return conn.getresponse().status
    finally:
        conn.close()


def probe(name: str, method: str, url: str, body: bytes | None) -> str | None:
    """None если компонент жив, иначе текст причины."""
    try:
        status = http_status(method, url, body)
    except (OSError, http.client.HTTPException) as exc:
        return f"{type(exc).__name__}: {exc}"
    if status in OK_CODES:
        return None
    return f"HTTP {status}"


def probe_disk() -> str | None:
    try:
        usage = shutil.disk_usage(DISK_PATH)
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    free_pct = usage.free * 100 // usage.total
    if free_pct < DISK_FREE_MIN_PCT:
        return f"свободно {free_pct}% (< {DISK_FREE_MIN_PCT}%)"
    return None


def deliver(text: str) -> bool:
    """Отправка алерта через бота; False если доставка не удалась."""
    if not ALERT_TOKEN:
        print("[monitor] ALERT (no token, не доставлен):", text, flush=True)
        return False
    payload = json.dumps({"token": ALERT_TOKEN, "text": text}).encode()
    parsed = urllib.parse.urlsplit(BOT_ALERT_URL)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=TIMEOUT_S)
    try:
        conn.request(
            "POST",
            parsed.path,
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        status = conn.getresponse().status
    except (OSError, http.client.HTTPException) as exc:
        print(f"[monitor] доставка алерта не удалась: {exc}", flush=True)
        return False
    finally:
        conn.close()
    if status != 200:
        print(f"[monitor] бот ответил {status} на алерт", flush=True)
        return False
    return True


def fmt_down(name: str, reason: str) -> str:
    return f"🔴 СБОЙ: {name}\n{reason}"


def fmt_up(name: str) -> str:
    return f"🟢 ВОССТАНОВЛЕНИЕ: {name}"


def main() -> int:
    # состояние: имя -> ("ok" | "down"), streak: имя -> число падений подряд
    state: dict[str, str] = {}
    streak: dict[str, int] = {}
    print(
        f"[monitor] запуск: {len(CHECKS)} HTTP-проверок + диск, "
        f"интервал {INTERVAL_S}с, алерты -> {BOT_ALERT_URL}",
        flush=True,
    )
    deliver("🛰 Монитор TerraLogicX запущен (docker-стек, ollama, бот, диск)")

    while True:
        results: list[tuple[str, str | None]] = [
            (name, probe(name, method, url, body))
            for name, method, url, body in CHECKS
        ]
        results.append(("disk-case-store", probe_disk()))

        for name, reason in results:
            if reason is None:
                streak[name] = 0
                if state.get(name) == "down":
                    state[name] = "ok"
                    deliver(fmt_up(name))
                    print(f"[monitor] {name}: восстановлен", flush=True)
                else:
                    state[name] = "ok"
            else:
                streak[name] = streak.get(name, 0) + 1
                print(
                    f"[monitor] {name}: сбой ({reason}) streak={streak[name]}",
                    flush=True,
                )
                if state.get(name) != "down" and streak[name] >= MIN_STREAK:
                    state[name] = "down"
                    deliver(fmt_down(name, reason))

        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    sys.exit(main())
