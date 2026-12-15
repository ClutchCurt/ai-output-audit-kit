"""Read the outputs file and the source documents each output cites."""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

from audit_kit.models import OutputRecord


class InputError(ValueError):
    """Raised when the outputs file cannot be audited as given."""


def load_outputs(path: Path) -> tuple[OutputRecord, ...]:
    if not path.is_file():
        raise InputError(f"outputs file not found: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise InputError(f"outputs file has no header row: {path}")
        records = tuple(OutputRecord.from_row(i, row) for i, row in enumerate(reader, start=2))
    if not records:
        raise InputError(f"outputs file has no rows: {path}")
    ids = [r.record_id for r in records]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise InputError(f"duplicate record_id values (population is not unique): {duplicates}")
    return records


def load_source(sources_dir: Path, ref: str) -> tuple[str | None, str]:
    """Return (text, "") or (None, reason the source could not be used)."""
    if not ref:
        return None, "source_ref is blank"
    base = sources_dir.resolve()
    path = (base / ref).resolve()
    if base not in path.parents:
        return None, f"source_ref points outside the sources directory: {ref}"
    if not path.is_file():
        return None, f"source file not found: {ref}"
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".csv":
        # Re-join cells with a separator that cannot be confused with a thousands comma.
        text = "\n".join(" | ".join(row) for row in csv.reader(io.StringIO(text)))
    return text, ""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
