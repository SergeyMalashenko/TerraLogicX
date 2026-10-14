"""Пакетный прогон 23 КН из reports/hermes-batch/list.txt через полный контур.

collect (профиль 3.1, refresh always) -> analyze -> prepare_quickreport,
отчёты складываются в reports/<КН с дефисами>.md + <КН>-map.png,
сводка — reports/quickreport-23-summary.json.

Запуск: terralogic-engine/.venv/bin/python run_quickreport_23.py
(стек должен быть поднят: scripts/run-local-stack.sh --engine)
"""

from __future__ import annotations

import asyncio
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

from terralogic_engine.analytics.pipeline import AnalysisPipeline  # noqa: E402
from terralogic_engine.domain.models import CollectionRequest  # noqa: E402
from terralogic_engine.mcp import create_reporting_service  # noqa: E402

RGIS_URL = "http://127.0.0.1:8005/mcp"
GEODOCS_URL = "http://127.0.0.1:8006/mcp"

service = create_reporting_service(
    store_path=str(STORE),
    rgis_url=RGIS_URL,
    geodocs_url=GEODOCS_URL,
)
store = service.store


def _kn_list() -> list[str]:
    return [
        line.split("|")[0].strip()
        for line in LIST.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


async def _process(kn: str, idx: int, total: int) -> dict:
    case_id = f"case-{kn.replace(':', '-')}"
    rec: dict = {"kn": kn, "case_id": case_id}
    t0 = time.monotonic()
    try:
        receipt = await service.acquisition.collect(
            CollectionRequest(
                case_id=case_id,
                cadastral_number=kn,
                profile_version="3.1",
                refresh_policy="always",
                allow_partial=True,
            )
        )
        rec["collect_s"] = round(time.monotonic() - t0, 1)
        rec["collect_status"] = receipt.status
        rec["run_id"] = receipt.run_id
        rec["collect_warnings"] = len(receipt.warnings)
        rec["collect_errors"] = list(receipt.errors)
    except Exception as exc:  # noqa: BLE001 — пакет: фиксируем и идём дальше
        rec["collect_s"] = round(time.monotonic() - t0, 1)
        rec["error"] = f"collect: {exc}"
        return rec

    t1 = time.monotonic()
    try:
        AnalysisPipeline(store=store).analyze(case_id, run_id=receipt.run_id)
        rec["analyze_s"] = round(time.monotonic() - t1, 1)
    except Exception as exc:  # noqa: BLE001
        rec["analyze_s"] = round(time.monotonic() - t1, 1)
        rec["error"] = f"analyze: {exc}"
        return rec

    t2 = time.monotonic()
    try:
        result = service.prepare_quickreport(case_id, collection_run_id=receipt.run_id)
        rec["report_s"] = round(time.monotonic() - t2, 1)
        dashed = kn.replace(":", "-")
        md_name = f"{dashed}.md"
        markdown = result.markdown
        if result.map_relative_path:
            map_name = f"{dashed}-map.png"
            src = STORE / "cases" / case_id / result.map_relative_path
            if src.is_file():
                shutil.copyfile(src, REPORTS / map_name)
                markdown = re.sub(
                    r"\]\(\.\./maps/[^)]+\)", f"]({map_name})", markdown
                )
        (REPORTS / md_name).write_text(markdown, encoding="utf-8")
        if result.pdf_relative_path:
            src_pdf = STORE / "cases" / case_id / result.pdf_relative_path
            if src_pdf.is_file():
                shutil.copyfile(src_pdf, REPORTS / f"{dashed}.pdf")
        rec["report"] = f"reports/{md_name}"
        m = re.search(r"Оценка участка — (\d+)/100", markdown)
        if m:
            rec["score"] = int(m.group(1))
        m = re.search(r"по данным ПЗЗ № ([^,]+), редакция от ([\d-]+)", markdown)
        if m:
            rec["pzz"] = f"№ {m.group(1)} ред. {m.group(2)}"
    except Exception as exc:  # noqa: BLE001
        rec["report_s"] = round(time.monotonic() - t2, 1)
        rec["error"] = f"report: {exc}"
        return rec

    rec["total_s"] = round(time.monotonic() - t0, 1)
    print(
        f"[{idx}/{total}] {kn}: {rec['total_s']}c "
        f"status={rec['collect_status']} score={rec.get('score')} ",
        flush=True,
    )
    return rec


async def main() -> None:
    kns = _kn_list()
    print(f"КН в очереди: {len(kns)}", flush=True)
    results = []
    for i, kn in enumerate(kns, 1):
        results.append(await _process(kn, i, len(kns)))
        (REPORTS / "quickreport-23-summary.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    ok = sum(1 for r in results if "report" in r)
    print(f"Готово: отчётов {ok}/{len(results)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
