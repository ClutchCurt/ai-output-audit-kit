from audit_kit.checks.sampling import select_sample
from audit_kit.config import SamplingRule

IDS = [f"R-{i:03d}" for i in range(1, 41)]
EXCEPTIONS = {"R-003", "R-017"}


def test_every_exception_is_selected_for_review():
    sample = select_sample(IDS, EXCEPTIONS, SamplingRule(rate=0.1, min_items=2, seed=1))
    assert EXCEPTIONS <= set(sample)
    assert all("exception" in sample[i] for i in EXCEPTIONS)


def test_same_seed_reproduces_the_same_sample():
    # Re-performance: an auditor must be able to regenerate exactly the same selection.
    rule = SamplingRule(rate=0.1, min_items=2, seed=42)
    assert select_sample(IDS, EXCEPTIONS, rule) == select_sample(list(reversed(IDS)), EXCEPTIONS, rule)


def test_different_seed_changes_the_random_selection():
    a = select_sample(IDS, EXCEPTIONS, SamplingRule(rate=0.1, min_items=2, seed=1))
    b = select_sample(IDS, EXCEPTIONS, SamplingRule(rate=0.1, min_items=2, seed=2))
    assert set(a) != set(b)


def test_sample_size_is_rate_of_passing_items_with_a_floor():
    rule = SamplingRule(rate=0.1, min_items=5, seed=1)
    sample = select_sample(IDS, EXCEPTIONS, rule)
    random_picks = [i for i, reason in sample.items() if "random" in reason]
    assert len(random_picks) == 5  # ceil(0.1 * 38) = 4, floor of 5 wins
