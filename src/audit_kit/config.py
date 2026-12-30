"""Load and validate rules.yaml into immutable rule objects. Fail fast on bad config."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import yaml

KNOWN_PII_DETECTORS = ("email", "phone", "ssn", "credit_card")
_TOP_LEVEL_KEYS = {"required_fields", "grounding", "tieout", "pii", "sampling", "table"}


class ConfigError(ValueError):
    """Raised when rules.yaml is missing, malformed, or out of range."""


@dataclass(frozen=True)
class FieldRule:
    name: str
    pattern: str | None = None
    allowed: tuple[str, ...] | None = None


@dataclass(frozen=True)
class GroundingRule:
    min_overlap: float = 0.5
    neutral_terms: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class TieoutRule:
    abs_tolerance: float = 0.5
    rel_tolerance: float = 0.0
    pct_tolerance: float = 0.05


@dataclass(frozen=True)
class PiiRule:
    detectors: tuple[str, ...] = KNOWN_PII_DETECTORS


@dataclass(frozen=True)
class SamplingRule:
    rate: float = 0.1
    min_items: int = 1
    seed: int = 0


@dataclass(frozen=True)
class TableRule:
    """Column names for sources that are account tables. Turns on row-level tie-out and C6."""

    account_column: str = "account"
    current_column: str = "current"
    prior_column: str = "prior"
    abbreviations: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Rules:
    required_fields: tuple[FieldRule, ...]
    grounding: GroundingRule
    tieout: TieoutRule
    pii: PiiRule
    sampling: SamplingRule
    table: TableRule | None = None


def load_rules(path: str | Path) -> Rules:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"rules file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"rules file is not valid YAML: {exc}") from exc
    return parse_rules(raw)


def parse_rules(raw: Any) -> Rules:
    if not isinstance(raw, dict):
        raise ConfigError("rules file must be a YAML mapping")
    unknown = set(raw) - _TOP_LEVEL_KEYS
    if unknown:
        raise ConfigError(f"unknown top-level keys: {sorted(unknown)}")
    return Rules(
        required_fields=_parse_fields(raw.get("required_fields", [])),
        grounding=_parse_grounding(_section(raw, "grounding")),
        tieout=_parse_tieout(_section(raw, "tieout")),
        pii=_parse_pii(_section(raw, "pii")),
        sampling=_parse_sampling(_section(raw, "sampling")),
        table=_parse_table(_section(raw, "table")) if "table" in raw else None,
    )


_SECTION_KEYS = {
    "grounding": {"min_overlap", "neutral_terms"},
    "tieout": {"abs_tolerance", "rel_tolerance", "pct_tolerance"},
    "pii": {"detectors"},
    "sampling": {"rate", "min_items", "seed"},
    "table": {"account_column", "current_column", "prior_column", "abbreviations"},
}
_FIELD_KEYS = {"name", "pattern", "allowed"}


def _reject_unknown(keys: Any, allowed: set[str], where: str) -> None:
    unknown = set(keys) - allowed
    if unknown:
        raise ConfigError(f"unknown keys in {where}: {sorted(unknown)}; allowed: {sorted(allowed)}")


def _section(raw: dict, key: str) -> dict:
    value = raw.get(key) or {}
    if not isinstance(value, dict):
        raise ConfigError(f"'{key}' must be a mapping")
    _reject_unknown(value, _SECTION_KEYS[key], key)
    return value


def _number(section: dict, key: str, default: float, low: float, high: float | None, name: str) -> float:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{name}.{key} must be a finite number")
    if value < low or (high is not None and value > high):
        bound = f"[{low}, {high}]" if high is not None else f">= {low}"
        raise ConfigError(f"{name}.{key} must be {bound}, got {value}")
    return float(value)


def _parse_fields(items: Any) -> tuple[FieldRule, ...]:
    if not isinstance(items, list):
        raise ConfigError("'required_fields' must be a list")
    rules = []
    for item in items:
        spec = {"name": item} if isinstance(item, str) else item
        if not isinstance(spec, dict) or not spec.get("name"):
            raise ConfigError(f"each required field needs a 'name': {item!r}")
        _reject_unknown(spec, _FIELD_KEYS, f"required field '{spec['name']}'")
        pattern = spec.get("pattern")
        if pattern is not None:
            if not isinstance(pattern, str):
                raise ConfigError(f"pattern for field '{spec['name']}' must be a string")
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ConfigError(f"bad pattern for field '{spec['name']}': {exc}") from exc
        allowed = spec.get("allowed")
        if allowed is not None and not isinstance(allowed, list):
            raise ConfigError(f"allowed for field '{spec['name']}' must be a list")
        rules.append(
            FieldRule(
                name=str(spec["name"]),
                pattern=pattern,
                allowed=tuple(str(a) for a in allowed) if allowed is not None else None,
            )
        )
    return tuple(rules)


def _parse_grounding(section: dict) -> GroundingRule:
    terms = section.get("neutral_terms", [])
    if not isinstance(terms, list):
        raise ConfigError("grounding.neutral_terms must be a list")
    multiword = [t for t in terms if len(str(t).split()) != 1]
    if multiword:
        raise ConfigError(f"grounding.neutral_terms must be single words, got {multiword}")
    return GroundingRule(
        min_overlap=_number(section, "min_overlap", 0.5, 0.0, 1.0, "grounding"),
        neutral_terms=frozenset(str(t).lower() for t in terms),
    )


def _parse_tieout(section: dict) -> TieoutRule:
    return TieoutRule(
        abs_tolerance=_number(section, "abs_tolerance", 0.5, 0.0, None, "tieout"),
        rel_tolerance=_number(section, "rel_tolerance", 0.0, 0.0, 1.0, "tieout"),
        pct_tolerance=_number(section, "pct_tolerance", 0.05, 0.0, 100.0, "tieout"),
    )


def _parse_table(section: dict) -> TableRule:
    columns = {k: section[k] for k in ("account_column", "current_column", "prior_column") if k in section}
    abbreviations = section.get("abbreviations") or {}
    if not isinstance(abbreviations, dict):
        raise ConfigError("table.abbreviations must be a mapping")
    for value in [*columns.values(), *abbreviations, *abbreviations.values()]:
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"table settings must be non-empty text, got {value!r}")
    return TableRule(**columns, abbreviations=MappingProxyType(dict(abbreviations)))


def _parse_pii(section: dict) -> PiiRule:
    detectors = section.get("detectors", list(KNOWN_PII_DETECTORS))
    if not isinstance(detectors, list):
        raise ConfigError("pii.detectors must be a list")
    unknown = set(detectors) - set(KNOWN_PII_DETECTORS)
    if unknown:
        raise ConfigError(f"unknown pii detectors: {sorted(unknown)}; known: {list(KNOWN_PII_DETECTORS)}")
    return PiiRule(detectors=tuple(detectors))


def _parse_sampling(section: dict) -> SamplingRule:
    seed = section.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ConfigError("sampling.seed must be an integer")
    return SamplingRule(
        rate=_number(section, "rate", 0.1, 0.0, 1.0, "sampling"),
        min_items=int(_number(section, "min_items", 1, 0, None, "sampling")),
        seed=seed,
    )
