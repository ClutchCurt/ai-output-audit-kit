"""C5: choose items for human review. All exceptions, plus a seeded random sample of passes."""

from __future__ import annotations

import math
import random
from typing import Iterable

from audit_kit.config import SamplingRule

CHECK_ID = "C5"


def select_sample(record_ids: Iterable[str], exception_ids: set[str], rule: SamplingRule) -> dict[str, str]:
    passing = sorted(set(record_ids) - exception_ids)
    size = min(len(passing), max(rule.min_items, math.ceil(round(rule.rate * len(passing), 9))))
    picks = random.Random(rule.seed).sample(passing, size)
    sample = {rid: "exception: every exception is reviewed" for rid in exception_ids}
    sample.update({rid: f"random selection from passing items (seed {rule.seed})" for rid in picks})
    return dict(sorted(sample.items()))
