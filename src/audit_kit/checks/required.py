"""C4: required fields are present, non-empty, and well-formed."""

from __future__ import annotations

import re

from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.pii import redact
from audit_kit.config import FieldRule
from audit_kit.models import CheckResult, OutputRecord, Status

CHECK_ID = "C4"


def _field_problem(record: OutputRecord, rule: FieldRule) -> str | None:
    value = record.fields.get(rule.name, "")
    if not value:
        return f"{rule.name}: missing"
    shown = redact(value)[:60]
    if rule.pattern and not re.fullmatch(rule.pattern, value):
        return f"{rule.name}: '{shown}' does not match {rule.pattern}"
    if rule.allowed is not None and value not in rule.allowed:
        return f"{rule.name}: '{shown}' not in {list(rule.allowed)}"
    return None


def check_required(record: OutputRecord, rules: tuple[FieldRule, ...]) -> CheckResult:
    problems = [p for p in (_field_problem(record, r) for r in rules) if p]
    status = Status.FAIL if problems else Status.PASS
    detail = "; ".join(problems) if problems else f"{len(rules)} required fields present and valid"
    return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)
