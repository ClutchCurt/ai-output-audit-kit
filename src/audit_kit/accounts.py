"""Work out which source row a sentence is about, for sources that are account tables."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from audit_kit.config import TableRule
from audit_kit.text import extract_numbers, split_clauses, stem

_GENERIC_WORDS = frozenset({"and", "of", "the", "expense"})
_MIN_PARTIAL_MATCH = 0.5
_DATE = re.compile(r"\d{4}-\d{1,2}(?:-\d{1,2})?|\d{1,2}/\d{1,2}/\d{2,4}")
# Only openings like these continue the previous sentence's account; anything else may be a new subject.
_FOLLOW_UP = re.compile(
    r"(?:and\s+|but\s+)?(?:it|its|this|that|these|those|they|which|up|down|"
    r"(?:the|an?)\s+(?:increase|decrease|change|variance|movement|balance|total|growth|decline|drop|rise|fall|reduction))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Account:
    name: str
    values: tuple[float, ...]
    dates: tuple[float, ...]
    current: float | None
    prior: float | None


@dataclass(frozen=True)
class Mention:
    account: Account
    score: float
    start: int


@dataclass(frozen=True)
class Clause:
    """One clause of the output and the accounts it is about."""

    text: str
    mentions: tuple[Mention, ...]
    inherited: bool = False


@dataclass(frozen=True)
class AccountTable:
    accounts: tuple[Account, ...]
    abbreviations: Mapping[str, str]

    def expand(self, text: str) -> str:
        for short, full in self.abbreviations.items():
            text = re.sub(rf"(?<!\w){re.escape(short)}(?!\w)", lambda _, f=full: f, text, flags=re.IGNORECASE)
        return text

    def mentions(self, text: str) -> tuple[Mention, ...]:
        """Accounts named in full, or else the single best partial match ("freight" for "Freight expense")."""
        words: dict[str, int] = {}
        for m in re.finditer(r"[a-z]+", text, re.IGNORECASE):
            # The article "a" isn't the "A" in "Product A".
            if len(m.group(0)) > 1 or (m.group(0).isupper() and m.start() > 0):
                words.setdefault(stem(m.group(0).lower()), m.start())
        found = []
        for account in self.accounts:
            name = _name_words(account.name)
            hits = [words[w] for w in name if w in words]
            if hits:
                found.append(Mention(account, len(hits) / len(name), min(hits)))
        found.sort(key=lambda m: (-m.score, m.start))
        full = tuple(m for m in found if m.score == 1)
        best = full or tuple(m for m in found[:1] if m.score >= _MIN_PARTIAL_MATCH)
        return () if any(self._shares_name(m.account, words) for m in best) else best

    def _shares_name(self, account: Account, words: Mapping[str, int]) -> bool:
        """True for "Interest" when the table has both Interest income and Interest expense."""
        name = _all_words(account.name)
        named = name & set(words)
        return named != name and any(
            _all_words(other.name) & set(words) == named for other in self.accounts if other.name != account.name
        )

    def clauses(self, text: str) -> tuple[Clause, ...]:
        """Split the output; a follow-up like "It fell..." inherits the previous clause's account."""
        clauses: list[Clause] = []
        previous: tuple[Mention, ...] = ()
        for part in split_clauses(self.expand(text)):
            mentions = self.mentions(part)
            inherited = not mentions and _FOLLOW_UP.match(part) is not None
            clauses.append(Clause(part, previous if inherited else mentions, inherited))
            previous = clauses[-1].mentions
        return tuple(clauses)


def _all_words(name: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z]+", name.lower())}


def _name_words(name: str) -> list[str]:
    words = sorted(_all_words(name))
    return [w for w in words if w not in _GENERIC_WORDS] or words


def _to_number(cell: str) -> float | None:
    cleaned = cell.strip().replace(",", "").replace("$", "")
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = f"-{cleaned[1:-1]}"
    try:
        return float(cleaned)
    except ValueError:
        return None


def build_table(rows: Sequence[Mapping[str, str]], rule: TableRule) -> AccountTable | None:
    """Return None when the source is not a table with the configured columns."""
    columns = {rule.account_column, rule.current_column, rule.prior_column}
    if not rows or not columns <= set(rows[0]):
        return None
    names = [row[rule.account_column] for row in rows]
    accounts = []
    for row, name in zip(rows, names):
        dates = [cell for cell in row.values() if _DATE.fullmatch(cell.strip())]
        amounts = [cell for cell in row.values() if cell not in dates]
        # An account listed twice has no single current/prior pair, so its direction can't be tested.
        unique = names.count(name) == 1
        accounts.append(Account(
            name,
            tuple(n.value for cell in amounts for n in extract_numbers(cell)),
            tuple(n.value for cell in dates for n in extract_numbers(cell)),
            _to_number(row[rule.current_column]) if unique else None,
            _to_number(row[rule.prior_column]) if unique else None,
        ))
    return AccountTable(tuple(accounts), rule.abbreviations)
