"""C3: flag personal data in AI output. Regex-based; tuned for recall over precision."""

from __future__ import annotations

import re

from audit_kit.checks import CHECK_NAMES
from audit_kit.config import PiiRule
from audit_kit.models import CheckResult, OutputRecord, Status

CHECK_ID = "C3"

_DETECTORS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    "phone": re.compile(r"(?<![\d-])(?:\+?1[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?![\d-])"),
    # Dashes optional on purpose: an unformatted SSN is still an SSN. Known cost: bare 9-digit IDs match.
    "ssn": re.compile(r"(?<![\d-])\d{3}-?\d{2}-?\d{4}(?![\d-])"),
    "credit_card": re.compile(r"(?<!\d)(?:\d[ -]?){12,15}\d(?!\d)"),
}


def _luhn_valid(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _mask(kind: str, value: str) -> str:
    if kind == "email":
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    digits = re.sub(r"\D", "", value)
    return f"***{digits[-4:]}"


def find_pii(text: str, detectors: tuple[str, ...]) -> list[tuple[str, str]]:
    hits = []
    for kind in detectors:
        for match in _DETECTORS[kind].finditer(text):
            value = match.group(0)
            if kind == "credit_card" and not _luhn_valid(re.sub(r"\D", "", value)):
                continue
            hits.append((kind, _mask(kind, value)))
    return hits


def pii_spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for pattern in _DETECTORS.values() for m in pattern.finditer(text)]


def redact(text: str) -> str:
    """Mask PII in text quoted elsewhere in the evidence (e.g. a failing sentence)."""
    for kind, pattern in _DETECTORS.items():
        text = pattern.sub(lambda m, k=kind: _mask(k, m.group(0)), text)
    return text


def check_pii(record: OutputRecord, rule: PiiRule) -> CheckResult:
    hits = find_pii(record.text, rule.detectors)
    if hits:
        status, detail = Status.FAIL, "; ".join(f"{kind} {masked}" for kind, masked in hits)
    else:
        status, detail = Status.PASS, "no PII patterns found"
    return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)
