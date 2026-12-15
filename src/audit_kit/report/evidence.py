"""Evidence log: one row per record per check, as CSV and JSON, with run metadata."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from audit_kit.checks import CHECK_NAMES
from audit_kit.runner import AuditRun, summarize

FIELDS = ["run_id", "record_id", "check_id", "check_name", "status", "detail"]
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: str) -> str:
    # Prevent spreadsheet formula injection when the evidence CSV is opened in Excel.
    return f"'{value}" if value.startswith(_FORMULA_PREFIXES) else value


def evidence_rows(run: AuditRun, run_id: str) -> list[dict[str, str]]:
    rows = [
        {"run_id": run_id, "record_id": r.record_id, "check_id": r.check_id,
         "check_name": r.check_name, "status": r.status.value, "detail": r.detail}
        for r in run.results
    ]
    for record in run.records:
        reason = run.sample.get(record.record_id)
        rows.append({
            "run_id": run_id, "record_id": record.record_id, "check_id": "C5",
            "check_name": CHECK_NAMES["C5"], "status": "SELECTED" if reason else "NOT_SELECTED",
            "detail": reason or "not selected",
        })
    return rows


def write_evidence(run: AuditRun, metadata: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = evidence_rows(run, metadata["run_id"])

    csv_path = out_dir / "evidence_log.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({k: _safe_cell(v) for k, v in row.items()} for row in rows)

    json_path = out_dir / "evidence_log.json"
    payload = {"run": metadata, "summary": summarize(run), "results": rows}
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return csv_path, json_path
