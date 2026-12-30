"""C6: "rose", "fell" and "flat" must agree with the source's current and prior amounts."""

from __future__ import annotations

import re

from audit_kit.accounts import Account, AccountTable, Clause, Mention
from audit_kit.checks import CHECK_NAMES
from audit_kit.checks.tieout import ties
from audit_kit.config import TieoutRule
from audit_kit.models import CheckResult, OutputRecord, Status
from audit_kit.text import extract_numbers

CHECK_ID = "C6"

UP, DOWN, FLAT = "increase", "decrease", "no change"
_TERMS = {
    UP: "up|rose|rise|rises|risen|rising|increase|increases|increased|increasing|higher|grew|grow|growth|growing|"
        "climbed|climb|jumped|jump|gained|gain|surged|surge|spiked|spike|soared|expanded|doubled|tripled",
    DOWN: "down|fell|fall|falls|fallen|falling|decrease|decreases|decreased|decreasing|lower|declined|decline|"
          "declining|dropped|drop|slipped|slip|reduced|reduction|shrank|dipped|dip|eased|tapered|halved|plunged",
    FLAT: "flat|unchanged|steady|stable|no change|in line",
}
_WORD = re.compile(
    "|".join(rf"(?P<{name}>(?<![\w-])(?:{terms})(?![\w-]))"
             for name, terms in (("up", _TERMS[UP]), ("down", _TERMS[DOWN]), ("flat", _TERMS[FLAT]))),
    re.IGNORECASE,
)
_DIRECTIONS = {"up": UP, "down": DOWN, "flat": FLAT}
# Words after these usually describe the cause ("fell on lower volume"), not the account itself.
_CAUSE = re.compile(
    r"\b(?:due to|because|since|as|on|after|following|driven by|reflecting|with|from|now that|"
    r"thanks to|owing to|given|when|under)\b",
    re.IGNORECASE,
)
_LEADS_TO_NUMBER = re.compile(
    r"(?:\s|[($~]|\b(?:by|to|of|from|at|a|an|about|around|roughly|approximately|nearly|almost|just|over)\b)*",
    re.IGNORECASE,
)
_LEADS_TO_ACCOUNT = re.compile(r"\s+(?:in\s+)?(?:the\s+)?", re.IGNORECASE)
_VERSUS = re.compile(r"\W*(?:versus|vs\.?|compared (?:to|with)|(?:up |down )?from)\s*\$?\s*", re.IGNORECASE)
_NEGATION = re.compile(r"(?:\b(?:not|no|never|without|neither|nor)|n['’]t)\b(?:\s+\w+){0,2}\s*$", re.IGNORECASE)
_SIGNED = re.compile(r"(?<![\w)])([+-])\s?\$?\d")
# "Roughly flat" is fair for a change this small, as a share of the prior amount.
_FLAT_LIMIT = 0.01


def _subjects(clause: Clause) -> tuple[Mention, ...]:
    """Accounts the clause is about, leaving out any named only in its cause."""
    if clause.inherited:  # positions belong to the earlier clause that named them
        return clause.mentions
    text = clause.text
    for mention in clause.mentions:  # "Due to affiliates" is a name, not a cause
        text = _without_name(text, mention.account)
    cause = _CAUSE.search(text, min(m.start for m in clause.mentions))
    return tuple(m for m in clause.mentions if cause is None or m.start < cause.start()) or clause.mentions[:1]


def _without_name(text: str, account: Account) -> str:
    """Blank out the account name so "Inventory write down" isn't read as a decrease."""
    pattern = r"[\s-]+".join(re.escape(w) for w in re.split(r"[\s-]+", account.name))
    return re.sub(pattern, lambda m: "_" * len(m.group(0)), text, flags=re.IGNORECASE)


def _unclear_wording(text: str) -> bool:
    """A direction word that isn't part of a stated cause, so it may describe the account."""
    for word in _WORD.finditer(text):
        causes = [c.end() for c in _CAUSE.finditer(text, 0, word.start())]
        if not causes or ", " in text[causes[-1]:word.start()]:
            return True
    return False


def _negated(text: str) -> bool:
    return any(_NEGATION.search(text[: word.start()]) for word in _WORD.finditer(text))


def stated_direction(clause: Clause, mention: Mention) -> str | None:
    text = _without_name(clause.text, mention.account)
    words = [(m.start(), m.end(), _DIRECTIONS[m.lastgroup]) for m in _WORD.finditer(text)]
    if not clause.inherited:
        cause = _CAUSE.search(text, mention.start)
        limit = cause.start() if cause else len(text)
        for start, _, direction in words:
            if mention.start <= start < limit:
                return direction
    numbers = extract_numbers(text)
    for start, end, direction in words:
        before = any(n.start >= end and _LEADS_TO_NUMBER.fullmatch(text[end:n.start]) for n in numbers)
        after = any(n.end <= start and re.fullmatch(r"\)?\s+", text[n.end:start]) for n in numbers)
        if before or after:
            return direction
    if not clause.inherited:
        for _, end, direction in words:
            if end <= mention.start and _LEADS_TO_ACCOUNT.fullmatch(text[end:mention.start]):
                return direction
        after_aside = re.match(r"\w+,[^,]*,\s+(?:\w+\s+)?", text[mention.start:])
        for start, _, direction in words:
            if after_aside and start == mention.start + after_aside.end():
                return direction
    if not words and (signs := set(_SIGNED.findall(text))) and len(signs) == 1:
        return UP if signs == {"+"} else DOWN
    return None


def actual_direction(account: Account) -> str:
    if account.current > account.prior:
        return UP
    return DOWN if account.current < account.prior else FLAT


def _agrees(stated: str, account: Account) -> bool:
    if stated == FLAT:
        return abs(account.current - account.prior) <= _FLAT_LIMIT * abs(account.prior)
    return stated == actual_direction(account)


def amounts_swapped(text: str, account: Account, rule: TieoutRule) -> bool:
    """True for "$6.4K versus $17.9K prior" when 17.9K is actually the current amount."""
    if account.current == account.prior:
        return False
    current, prior = [abs(account.current)], [abs(account.prior)]
    numbers = [n for n in extract_numbers(text) if not n.is_percent]
    for left, right in zip(numbers, numbers[1:]):
        if _VERSUS.fullmatch(text[left.end:right.start]):
            now, before = left, right
        elif (re.search(r"\bfrom\s*\$?\s*$", text[:left.start], re.IGNORECASE)
              and re.fullmatch(r"\s*to\s*\$?\s*", text[left.end:right.start], re.IGNORECASE)):
            now, before = right, left
        else:
            continue
        if ties(now, prior, rule) and ties(before, current, rule):
            return True
    return False


def check_direction(
    record: OutputRecord,
    table: AccountTable | None,
    tolerance: TieoutRule,
    unavailable_reason: str = "",
) -> CheckResult:
    def result(status: Status, detail: str) -> CheckResult:
        return CheckResult(record.record_id, CHECK_ID, CHECK_NAMES[CHECK_ID], status, detail)

    if not record.text.strip():
        return result(Status.NOT_TESTED, "output text is blank")
    if table is None:
        return result(Status.NOT_TESTED, unavailable_reason or "source is not an even table with the configured columns")
    problems, untested, tested = [], [], 0
    for clause in table.clauses(record.text):
        if not clause.mentions:
            if _WORD.search(clause.text):
                untested.append("can't tell which account a stated change describes")
            continue
        subjects = _subjects(clause)
        if len(subjects) > 1:
            if _WORD.search(clause.text):
                untested.append("one sentence covers more than one account")
            continue
        account = subjects[0].account
        stated = stated_direction(clause, subjects[0])
        if account.current is None or account.prior is None:
            if stated:
                untested.append(f"no single current and prior amount for {account.name}")
            continue
        text = _without_name(clause.text, account)
        if _negated(text) or (stated is None and _unclear_wording(text)):
            untested.append(f"unclear wording about {account.name}")
            continue
        if stated and min(account.current, account.prior) < 0:
            untested.append(f"{account.name} has a negative balance, so up and down are ambiguous")
            continue
        shown = f"{account.name}: source shows {actual_direction(account)} ({account.prior:,.0f} to {account.current:,.0f})"
        if stated and not _agrees(stated, account):
            problems.append(f"{shown}, output says {stated}")
        elif amounts_swapped(clause.text, account, tolerance):
            problems.append(f"{shown}, output has current and prior swapped")
        tested += stated is not None
    if problems:
        return result(Status.FAIL, "; ".join(problems))
    if untested:
        return result(Status.NOT_TESTED, "; ".join(dict.fromkeys(untested)))
    return result(Status.PASS, f"{tested} stated changes agree with source" if tested else "no change stated in words")
