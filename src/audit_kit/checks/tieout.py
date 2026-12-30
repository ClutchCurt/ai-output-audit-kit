"""C2: every number in the AI output must tie to the cited source, on the row it is about.

Matching is by magnitude, within the precision the output itself implies
("$0.15 million" means 145,000-155,000) plus configured tolerances.
"""

from __future__ import annotations

import re
from typing import Iterable

from audit_kit.accounts import AccountTable
from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.pii import pii_spans
from audit_kit.config import TieoutRule
from audit_kit.models import CheckResult, OutputRecord, Status
from audit_kit.text import Number, extract_numbers

CHECK_ID = "C2"
_FLOAT_SLACK = 1e-9
_SPELLED_OUT = re.compile(r"\b(?:hundred|thousand|million|billion)\b", re.IGNORECASE)


def ties(claim: Number, source_values: Iterable[float], rule: TieoutRule) -> bool:
    if claim.is_percent:
        allowed = max(claim.precision, rule.pct_tolerance)
    else:
        allowed = max(claim.precision, rule.abs_tolerance)
    return any(abs(claim.value - s) <= max(allowed, rule.rel_tolerance * s) + _FLOAT_SLACK for s in source_values)


def _claims(text: str) -> tuple[list[Number], int]:
    """Numbers to tie out, and how many were left to C3 because they sit inside PII."""
    spans = pii_spans(text)
    numbers = extract_numbers(text)
    claims = [n for n in numbers if not any(s <= n.start and n.end <= e for s, e in spans)]
    return claims, len(numbers) - len(claims)


def _describe(numbers: list[Number]) -> str:
    # Only amounts are quoted: bare digits could be part of a phone number or address.
    shown = [n.raw for n in numbers if n.is_amount]
    hidden = len(numbers) - len(shown)
    return ", ".join(shown + ([f"{hidden} not shown (not written as an amount)"] if hidden else []))


def check_tieout(
    record: OutputRecord,
    source_text: str | None,
    rule: TieoutRule,
    unavailable_reason: str = "source document not available",
    table: AccountTable | None = None,
) -> CheckResult:
    def result(status: Status, detail: str) -> CheckResult:
        return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)

    if source_text is None:
        return result(Status.NOT_TESTED, unavailable_reason)
    if not record.text.strip():
        return result(Status.NOT_TESTED, "output text is blank")
    claims, excluded = _claims(record.text)
    note = f"; {excluded} excluded as PII (see C3)" if excluded else ""
    if not claims:
        if _SPELLED_OUT.search(record.text):
            return result(Status.NOT_TESTED, "amount written in words can't be tied out")
        return result(Status.PASS, f"no numeric claims to tie out{note}")

    source_values = [n.value for n in extract_numbers(source_text)]
    unmatched = [c for c in claims if not ties(c, source_values, rule)]
    if unmatched:
        return result(Status.FAIL, f"{len(unmatched)} of {len(claims)} numbers not in source: {_describe(unmatched)}{note}")
    if table is None:
        return result(Status.PASS, f"{len(claims)} of {len(claims)} numbers tie to source{note}")

    misplaced, unplaced = [], 0
    for clause in table.clauses(record.text):
        numbers, _ = _claims(clause.text)
        if not clause.mentions:
            unplaced += len(numbers)
            continue
        amounts = [v for m in clause.mentions for v in m.account.values]
        dates = [v for m in clause.mentions for v in m.account.dates]
        # "$2,026" must not tie to the 2026 in the period column.
        misplaced += [n for n in numbers if not ties(n, amounts if n.is_amount else amounts + dates, rule)]
    if misplaced:
        return result(Status.FAIL, f"{len(misplaced)} of {len(claims)} numbers belong to a different account "
                                   f"in the source: {_describe(misplaced)}{note}")
    if unplaced:
        return result(Status.NOT_TESTED, f"can't tell which account {unplaced} of {len(claims)} numbers describe{note}")
    return result(Status.PASS, f"{len(claims)} of {len(claims)} numbers tie to the account's row{note}")
