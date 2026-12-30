"""Sentence and number parsing shared by the checks."""

from __future__ import annotations

import re
from dataclasses import dataclass

_NUMBER = re.compile(
    r"(?:(?<![\w.])|(?<=USD)|(?<=CAD)|(?<=EUR)|(?<=GBP))"
    r"(?<![a-z]\d,)(?<![a-z]\d\d,)(?<![a-z]\d{3},)"  # never read just the "000" of "XYZ999,000"
    r"(?P<int>\d{1,3}(?:,\d{3})+|\d+|(?=\.\d))(?P<dec>\.\d+)?"
    r"(?:\s?(?:(?P<scale>thousand|million|billion|bn|mm|[kmb])\b|(?P<pct>%|percent\b)))?",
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
    is_percent: bool = False
    is_amount: bool = True


def extract_numbers(text: str) -> list[Number]:
    numbers = []
    for m in _NUMBER.finditer(text):
        dec = m.group("dec") or ""
        scale = _SCALES.get((m.group("scale") or "").lower(), 1.0)
        percent = m.group("pct") is not None
        value = float(m.group("int").replace(",", "") + dec) * scale
        decimals = max(len(dec) - 1, 0)
        implied = 0.5 * 10**-decimals * scale if scale > 1 or percent else 0.0
        precision = implied if percent else min(implied, _MAX_IMPLIED_PRECISION * value)
        # "555", "14.03" or "4521 B" could be a phone number, birth date or address; "$555", "5,550" and "5K" are amounts.
        unit = m.group("scale") or ""
        attached = bool(unit) and (len(unit) > 2 or not m.group(0)[: -len(unit)].endswith(" "))
        amount = percent or attached or "," in m.group("int") or text[: m.start()].rstrip().endswith("$")
        numbers.append(Number(m.group(0), value, precision, m.start(), m.end(), percent, amount))
    return numbers


def split_sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])(?<!\bvs\.)\s+", text.strip()) if s]


def split_clauses(text: str) -> list[str]:
    """Sentences, also split at semicolons."""
    return [c.strip() for s in split_sentences(text) for c in s.split(";") if c.strip()]


def stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word
