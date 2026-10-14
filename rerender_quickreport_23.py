"""Перегенерация quick-отчётов по существующим runs (без пересбора данных).

Для 23 КН из reports/hermes-batch/list.txt выполняется только
prepare_quickreport по последнему immutable run каждого кейса:
карта (новое кадрирование) + markdown + PDF + QA-артефакт + service-отчёт
складываются в reports/<КН с дефисами>.*.

Writer/critic (gemma3:12b через scripts/hermes-qa.sh) включаются env:
    TERRALOGIC_WRITER_CMD=.../hermes-qa.sh TERRALOGIC_CRITIC_CMD=.../hermes-qa.sh

Запуск: terralogic-engine/.venv/bin/python rerender_quickreport_23.py
(сеть не нужна: данные из case-store, тайлы из case-store/tile-cache)
"""

from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STORE = ROOT / "terralogic-engine" / "case-store"
REPORTS = ROOT / "reports"
LIST = REPORTS / "hermes-batch" / "list.txt"

import sys

sys.path.insert(0, str(ROOT / "terralogic-engine" / "src"))

from terralogic_engine.mcp import create_reporting_service  # noqa: E402

service = create_reporting_service(store_path=str(STORE))


def _kn_list() -> list[str]:
    return [
        line.split("|")[0].strip()
        for line in LIST.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _copy_artifact(case_id: str, relative: str | None, target: Path) -> bool:
    if not relative:
        return False
    src = STORE / "cases" / case_id / relative
    if not src.is_file():
        return False
    shutil.copyfile(src, target)
    return True


def _process(kn: str, idx: int, total: int) -> dict:
    case_id = f"case-{kn.replace(':', '-')}"
    dashed = kn.replace(":", "-")
    rec: dict = {"kn": kn, "case_id": case_id}
    t0 = time.monotonic()
    try:
        result = service.prepare_quickreport(case_id)
    except Exception as exc:  # noqa: BLE001 — пакет: фиксируем и идём дальше
        rec["error"] = f"report: {exc}"
        rec["total_s"] = round(time.monotonic() - t0, 1)
        print(f"[{idx}/{total}] {kn}: ОШИБКА {exc}", flush=True)
        return rec

    markdown = result.markdown
    if result.map_relative_path:
        map_name = f"{dashed}-map.png"
        if _copy_artifact(case_id, result.map_relative_path, REPORTS / map_name):
            markdown = re.sub(r"\]\(\.\./maps/[^)]+\)", f"]({map_name})", markdown)
    (REPORTS / f"{dashed}.md").write_text(markdown, encoding="utf-8")
    _copy_artifact(case_id, result.pdf_relative_path, REPORTS / f"{dashed}.pdf")
    _copy_artifact(case_id, result.qa_relative_path, REPORTS / f"{dashed}-qa.md")
    _copy_artifact(
        case_id, result.service_relative_path, REPORTS / f"{dashed}-service.md"
    )
    rec["report"] = f"reports/{dashed}.md"
    rec["run_id"] = result.collection_run_id
    m = re.search(r"Оценка участка — (\d+)/100", markdown)
    if m:
        rec["score"] = int(m.group(1))
    rec["total_s"] = round(time.monotonic() - t0, 1)
    print(
        f"[{idx}/{total}] {kn}: {rec['total_s']}c score={rec.get('score')}",
        flush=True,
    )
    return rec


def main() -> None:
    kns = _kn_list()
    print(f"КН в очереди: {len(kns)}", flush=True)
    results = []
    for i, kn in enumerate(kns, 1):
        results.append(_process(kn, i, len(kns)))
        (REPORTS / "rerender-23-summary.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    ok = sum(1 for r in results if "report" in r)
    print(f"Готово: отчётов {ok}/{len(results)}", flush=True)


if __name__ == "__main__":
    main()
