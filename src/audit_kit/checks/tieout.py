"""C2: every number in the AI output must tie to a number in the cited source.

Matching is by magnitude, within the precision the output itself implies
("$0.15 million" means 145,000-155,000) plus configured tolerances.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.pii import pii_spans
from audit_kit.config import TieoutRule
from audit_kit.models import CheckResult, OutputRecord, Status

CHECK_ID = "C2"

_NUMBER = re.compile(
    r"(?<![\w.])(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?:\s?(?P<scale>thousand|million|billion|bn|mm|[kmb])\b)?",
    re.IGNORECASE,
)
_SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}
# "$1 million" literally means +/- $0.5M; cap implied rounding so loose wording can't tie to anything.
_MAX_IMPLIED_PRECISION = 0.05


@dataclass(frozen=True)
class Number:
    raw: str
    value: float
    precision: float
    start: int = 0
    end: int = 0


def extract_numbers(text: str) -> list[Number]:
    numbers = []
    for m in _NUMBER.finditer(text):
        dec = m.group("dec") or ""
        scale = _SCALES.get((m.group("scale") or "").lower(), 1.0)
        value = float(m.group("int").replace(",", "") + dec) * scale
        decimals = max(len(dec) - 1, 0)
        implied = 0.5 * 10 ** -decimals * scale if scale > 1 else 0.0
        precision = min(implied, _MAX_IMPLIED_PRECISION * value)
        numbers.append(Number(m.group(0), value, precision, m.start(), m.end()))
    return numbers


def _inside_pii(number: Number, spans: list[tuple[int, int]]) -> bool:
    return any(start <= number.start and number.end <= end for start, end in spans)


def _ties(claim: Number, source_values: list[float], rule: TieoutRule) -> bool:
    return any(
        abs(claim.value - s) <= max(claim.precision, rule.abs_tolerance, rule.rel_tolerance * s)
        for s in source_values
    )


def check_tieout(
    record: OutputRecord,
    source_text: str | None,
    rule: TieoutRule,
    unavailable_reason: str = "source document not available",
) -> CheckResult:
    def result(status: Status, detail: str) -> CheckResult:
        return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)

    if source_text is None:
        return result(Status.NOT_TESTED, unavailable_reason)
    # Digits inside PII (SSNs, phones) are C3's job, and echoing them here would leak them.
    spans = pii_spans(record.text)
    numbers = extract_numbers(record.text)
    claims = [n for n in numbers if not _inside_pii(n, spans)]
    note = f"; {len(numbers) - len(claims)} excluded as PII (see C3)" if len(claims) < len(numbers) else ""
    if not claims:
        return result(Status.PASS, f"no numeric claims to tie out{note}")
    source_values = [n.value for n in extract_numbers(source_text)]
    unmatched = [c.raw for c in claims if not _ties(c, source_values, rule)]
    if unmatched:
        detail = f"{len(unmatched)} of {len(claims)} numbers not in source: {', '.join(unmatched)}{note}"
        return result(Status.FAIL, detail)
    return result(Status.PASS, f"{len(claims)} of {len(claims)} numbers tie to source{note}")
