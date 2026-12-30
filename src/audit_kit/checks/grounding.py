"""C1: each sentence of the AI output must be lexically supported by the cited source."""

from __future__ import annotations

import re

from audit_kit.checks import CHECK_NAMES
from audit_kit.config import GroundingRule
from audit_kit.models import CheckResult, OutputRecord, Status
from audit_kit.text import split_sentences, stem

CHECK_ID = "C1"

_STOPWORDS = frozenset(
    "the and for with from that this was were are has have had into onto over under per not yet "
    "its our their than then also any all but can may will thousand million billion".split()
)


def content_tokens(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 3 and w not in _STOPWORDS}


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
    neutral = {stem(t) for t in rule.neutral_terms}
    scored = []
    for number, sentence in enumerate(split_sentences(record.text), 1):
        words = content_tokens(sentence) - neutral
        if words:
            scored.append((number, len(words & source) / len(words)))
    if not scored:
        return result(Status.PASS, "no content words to ground")
    weak = [(n, score) for n, score in scored if score < rule.min_overlap]
    if weak:
        # Point to the sentence instead of quoting it: it may hold personal data no detector recognizes.
        detail = ", ".join(f"sentence {n} overlap {score:.2f}" for n, score in weak)
        return result(Status.FAIL, f"{len(weak)} of {len(scored)} sentences below {rule.min_overlap:.2f}: {detail}")
    lowest = min(score for _, score in scored)
    return result(Status.PASS, f"{len(scored)} sentences grounded, lowest overlap {lowest:.2f}")
