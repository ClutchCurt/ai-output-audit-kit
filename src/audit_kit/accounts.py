"""Work out which source row a sentence is about, for sources that are account tables."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from audit_kit.config import TableRule
from audit_kit.text import extract_numbers, split_clauses, stem

_GENERIC_WORDS = frozenset({"and", "of", "the", "expense"})
_MIN_PARTIAL_MATCH = 0.5


@dataclass(frozen=True)
class Account:
    name: str
    values: tuple[float, ...]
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
        for m in re.finditer(r"[a-z]+", text.lower()):
            words.setdefault(stem(m.group(0)), m.start())
        found = []
        for account in self.accounts:
            name = _name_words(account.name)
            hits = [words[w] for w in name if w in words]
            if hits:
                found.append(Mention(account, len(hits) / len(name), min(hits)))
        found.sort(key=lambda m: (-m.score, m.start))
        full = tuple(m for m in found if m.score == 1)
        return full or tuple(m for m in found[:1] if m.score >= _MIN_PARTIAL_MATCH)

    def clauses(self, text: str) -> tuple[Clause, ...]:
        """Split the output; a clause that names no account inherits the previous clause's."""
        clauses: list[Clause] = []
        previous: tuple[Mention, ...] = ()
        for part in split_clauses(self.expand(text)):
            mentions = self.mentions(part)
            clauses.append(Clause(part, mentions or previous, inherited=not mentions))
            previous = mentions or previous
        return tuple(clauses)


def _name_words(name: str) -> list[str]:
    words = [stem(w) for w in re.findall(r"[a-z]+", name.lower())]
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
        values = tuple(n.value for cell in row.values() for n in extract_numbers(cell))
        # An account listed twice has no single current/prior pair, so its direction can't be tested.
        unique = names.count(name) == 1
        accounts.append(Account(
            name, values,
            _to_number(row[rule.current_column]) if unique else None,
            _to_number(row[rule.prior_column]) if unique else None,
        ))
    return AccountTable(tuple(accounts), rule.abbreviations)
