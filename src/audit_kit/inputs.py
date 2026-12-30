"""Read the outputs file and the source documents each output cites."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from audit_kit.models import OutputRecord


class InputError(ValueError):
    """Raised when the outputs file cannot be audited as given."""


def load_outputs(path: Path) -> tuple[OutputRecord, ...]:
    if not path.is_file():
        raise InputError(f"outputs file not found: {path}")
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise InputError(f"outputs file has no header row: {path}")
            rows = list(reader)
    except UnicodeDecodeError as exc:
        raise InputError(f"outputs file is not UTF-8 (re-save as 'CSV UTF-8'): {path}: {exc.reason}") from exc
    except (OSError, csv.Error) as exc:
        raise InputError(f"cannot read outputs file {path}: {exc}") from exc
    for number, row in enumerate(rows, start=2):
        if None in row:
            raise InputError(f"row {number} of {path} has more cells than the header (quote text containing commas)")
    records = tuple(OutputRecord.from_row(i, row) for i, row in enumerate(rows, start=2))
    if not records:
        raise InputError(f"outputs file has no rows: {path}")
    ids = [r.record_id for r in records]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise InputError(f"duplicate record_id values (population is not unique): {duplicates}")
    return records


@dataclass(frozen=True)
class Source:
    text: str
    rows: tuple[Mapping[str, str], ...] = ()


def load_source(sources_dir: Path, ref: str) -> tuple[Source | None, str]:
    """Return (source, "") or (None, reason the source could not be used)."""
    if not ref:
        return None, "source_ref is blank"
    try:
        base = sources_dir.resolve()
        path = (base / ref).resolve()
    except (OSError, ValueError):
        return None, "source_ref is not a valid path"
    if base not in path.parents:
        return None, f"source_ref points outside the sources directory: {ref}"
    if not path.is_file():
        return None, f"source file not found: {ref}"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return None, f"source file is not UTF-8: {ref}"
    except OSError as exc:
        return None, f"cannot read source file {ref}: {exc.strerror}"
    if path.suffix.lower() == ".csv":
        # Re-join cells with a separator that cannot be confused with a thousands comma.
        lines = [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text)) if row]
        header, body = (lines[0], lines[1:]) if lines else ([], [])
        # One uneven row means cells may be under the wrong heading, so don't trust any of them.
        even = all(len(row) == len(header) for row in body)
        rows = tuple(dict(zip(header, row)) for row in body) if even else ()
        return Source("\n".join(" | ".join(row) for row in lines), rows), ""
    return Source(text), ""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
