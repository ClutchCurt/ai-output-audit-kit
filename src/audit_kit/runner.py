"""Run every check on every record and select the review sample."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from audit_kit.accounts import build_table
from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.direction import check_direction
from audit_kit.checks.grounding import check_grounding
from audit_kit.checks.pii import check_pii
from audit_kit.checks.required import check_required
from audit_kit.checks.sampling import select_sample
from audit_kit.checks.tieout import check_tieout
from audit_kit.config import Rules
from audit_kit.inputs import load_source
from audit_kit.models import CheckResult, OutputRecord, Status

TESTED_CHECKS = ("C1", "C2", "C3", "C4", "C6")


@dataclass(frozen=True)
class AuditRun:
    records: tuple[OutputRecord, ...]
    results: tuple[CheckResult, ...]
    sample: Mapping[str, str]

    @property
    def exception_ids(self) -> set[str]:
        return {r.record_id for r in self.results if r.is_exception}

    def exceptions_for(self, record_id: str) -> list[CheckResult]:
        return [r for r in self.results if r.record_id == record_id and r.is_exception]


def _check_record(record: OutputRecord, rules: Rules, sources_dir: Path) -> list[CheckResult]:
    source, reason = load_source(sources_dir, record.source_ref)
    text = source.text if source else None
    table = build_table(source.rows, rules.table) if source and rules.table else None
    results = [
        check_grounding(record, text, rules.grounding, reason),
        check_tieout(record, text, rules.tieout, reason, table),
        check_pii(record, rules.pii),
        check_required(record, rules.required_fields),
    ]
    if rules.table:
        results.append(check_direction(record, table, rules.tieout, reason))
    return results


def run_audit(records: tuple[OutputRecord, ...], rules: Rules, sources_dir: Path) -> AuditRun:
    results = tuple(r for record in records for r in _check_record(record, rules, sources_dir))
    exceptions = {r.record_id for r in results if r.is_exception}
    sample = select_sample((r.record_id for r in records), exceptions, rules.sampling)
    return AuditRun(records, results, sample)


def summarize(run: AuditRun) -> dict:
    checks = {}
    for check_id in TESTED_CHECKS:
        statuses = [r.status for r in run.results if r.check_id == check_id]
        if not statuses:
            continue
        checks[check_id] = {"name": CHECK_NAMES[check_id], **{s.value: statuses.count(s) for s in Status}}
    return {
        "records": len(run.records),
        "records_with_exceptions": len(run.exception_ids),
        "selected_for_review": len(run.sample),
        "checks": checks,
    }
