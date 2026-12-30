"""Score the checks against labeled model outputs: what was caught, missed, and wrongly flagged.

Usage: python evaluation/score.py evaluation/set2
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

from audit_kit.config import load_rules
from audit_kit.inputs import load_outputs
from audit_kit.runner import run_audit

RULES = Path(__file__).resolve().parent.parent / "examples" / "rules.yaml"
CLEAN = "none"
# Which check is designed to catch each error.
INTENDED_CHECK = {
    "wrong_amount": "C2",
    "unsupported_cause": "C1",
    "personal_data": "C3",
    "reversed_direction": "C6",
    "wrong_account_figure": "C2",
}


def wilson_interval(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a proportion; behaves sensibly for small samples."""
    if total == 0:
        return 0.0, 1.0
    p = hits / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - margin) / scale), min(1.0, (centre + margin) / scale)


def load_labels(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as handle:
        labels = {row["record_id"]: row["label"] for row in csv.DictReader(handle)}
    unknown = set(labels.values()) - set(INTENDED_CHECK) - {CLEAN}
    if unknown:
        raise ValueError(f"unknown labels: {sorted(unknown)}")
    return labels


def score(folder: Path) -> dict:
    records = load_outputs(folder / "outputs.csv")
    labels = load_labels(folder / "labels.csv")
    if {r.record_id for r in records} != set(labels):
        raise ValueError("outputs.csv and labels.csv do not cover the same records")
    run = run_audit(records, load_rules(RULES), folder / "sources")
    flags = {r.record_id: {e.check_id for e in run.exceptions_for(r.record_id)} for r in records}

    by_type = {}
    for error, check in INTENDED_CHECK.items():
        ids = [i for i, label in labels.items() if label == error]
        by_type[error] = {
            "check": check,
            "total": len(ids),
            "caught_as_designed": sum(check in flags[i] for i in ids),
            "caught_by_any": sum(bool(flags[i]) for i in ids),
            "missed": [i for i in ids if not flags[i]],
        }
    clean = [i for i, label in labels.items() if label == CLEAN]
    return {
        "by_type": by_type,
        "clean_total": len(clean),
        "false_flags": {i: sorted(flags[i]) for i in clean if flags[i]},
    }


def _rate(label: str, hits: int, total: int) -> str:
    low, high = wilson_interval(hits, total)
    return f"{label}: {hits} of {total} (95% interval {low:.0%} to {high:.0%})"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    result = score(Path(sys.argv[1]))
    print(f"{'Error type':<22}{'Check':<7}{'Total':>5}{'By design':>11}{'By any':>8}  Missed")
    for error, row in result["by_type"].items():
        print(f"{error:<22}{row['check']:<7}{row['total']:>5}{row['caught_as_designed']:>11}"
              f"{row['caught_by_any']:>8}  {', '.join(row['missed'])}")
    rows = result["by_type"].values()
    print(_rate("Flawed outputs flagged", sum(r["caught_by_any"] for r in rows), sum(r["total"] for r in rows)))
    print(_rate("Clean outputs wrongly flagged", len(result["false_flags"]), result["clean_total"]))
    for record_id, checks in result["false_flags"].items():
        print(f"  {record_id}: {', '.join(checks)}")


if __name__ == "__main__":
    main()
