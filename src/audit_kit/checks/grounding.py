"""C1: each sentence of the AI output must be lexically supported by the cited source."""

from __future__ import annotations

import re

from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.pii import redact
from audit_kit.config import GroundingRule
from audit_kit.models import CheckResult, OutputRecord, Status

CHECK_ID = "C1"

_STOPWORDS = frozenset(
    "the and for with from that this was were are has have had into onto over under per not yet "
    "its our their than then also any all but can may will thousand million billion".split()
)


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word


def content_tokens(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 3 and w not in _STOPWORDS}


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def check_grounding(
    record: OutputRecord,
    source_text: str | None,
    rule: GroundingRule,
    unavailable_reason: str = "source document not available",
) -> CheckResult:
    def result(status: Status, detail: str) -> CheckResult:
        return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)

    if source_text is None:
        return result(Status.NOT_TESTED, unavailable_reason)
    if not record.text.strip():
        return result(Status.NOT_TESTED, "output text is blank")
    if not content_tokens(record.text):
        return result(Status.NOT_TESTED, "no recognizable words to ground (tokenizer is ASCII-only)")
    source = content_tokens(source_text)
    neutral = {_stem(t) for t in rule.neutral_terms}
    scored = []
    for sentence in _sentences(record.text):
        words = content_tokens(sentence) - neutral
        if words:
            scored.append((sentence, len(words & source) / len(words)))
    if not scored:
        return result(Status.PASS, "no content words to ground")
    weak = [(s, score) for s, score in scored if score < rule.min_overlap]
    if weak:
        detail = "; ".join(f'"{redact(s)[:90]}" overlap {score:.2f}' for s, score in weak)
        return result(Status.FAIL, f"{len(weak)} of {len(scored)} sentences below {rule.min_overlap:.2f}: {detail}")
    lowest = min(score for _, score in scored)
    return result(Status.PASS, f"{len(scored)} sentences grounded, lowest overlap {lowest:.2f}")
