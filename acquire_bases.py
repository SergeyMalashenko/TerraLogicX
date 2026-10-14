"""Агентная добыча базовых редакций ПЗЗ, которых нет в общей базе.

Запуск: GEODOCS_HOME=~/.geodocs geodocs-store/.venv/bin/python acquire_bases.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from geodocs.api import acquire_documents

TARGETS = [
    ("Сергиево-Посадский городской округ", "pzz", "885-ПГ"),
    ("Муниципальный округ Шатура", "pzz", "2087"),
]

results = []
for municipality, doc_type, number in TARGETS:
    t0 = time.monotonic()
    print(f"=== acquire {municipality} {doc_type} № {number}", flush=True)
    try:
        result = acquire_documents(
            municipality,
            doc_type,
            number=number,
            home=str(Path.home() / ".geodocs"),
        )
        rec = {
            "municipality": municipality,
            "number": number,
            "status": result.status.value,
            "refs": [r.version_id for r in result.refs],
            "warnings": result.warnings,
            "seconds": round(time.monotonic() - t0, 1),
        }
    except Exception as exc:  # noqa: BLE001
        rec = {
            "municipality": municipality,
            "number": number,
            "status": "exception",
            "error": str(exc),
            "seconds": round(time.monotonic() - t0, 1),
        }
    print(json.dumps(rec, ensure_ascii=False), flush=True)
    results.append(rec)

out = Path("reports/acquire-bases-result.json")
out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"записано: {out}", flush=True)
