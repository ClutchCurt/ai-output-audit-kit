import pytest

from audit_kit.config import ConfigError, load_rules, parse_rules


def test_example_rules_load(examples_dir):
    rules = load_rules(examples_dir / "rules.yaml")
    assert {f.name for f in rules.required_fields} >= {"record_id", "output_text", "source_ref"}
    assert 0 < rules.sampling.rate <= 1


@pytest.mark.parametrize(
    "raw, message",
    [
        ({"samplng": {}}, "unknown top-level keys"),
        ({"sampling": {"rate": 1.5}}, "sampling.rate must be"),
        ({"pii": {"detectors": ["passport"]}}, "unknown pii detectors"),
        ({"required_fields": [{"name": "period", "pattern": "("}]}, "bad pattern"),
        ({"grounding": {"min_overlp": 0.99}}, "unknown keys in grounding"),
        ({"required_fields": [{"name": "period", "patern": "x"}]}, "unknown keys in required field"),
        ({"grounding": {"min_overlap": float("nan")}}, "finite number"),
        ({"table": {"acount_column": "account"}}, "unknown keys in table"),
        ({"table": {"abbreviations": {"FX": 1}}}, "non-empty text"),
        ({"tieout": {"abs_tolerance": float("inf")}}, "finite number"),
        ({"required_fields": [{"name": "entity", "allowed": "US01"}]}, "must be a list"),
    ],
)
def test_bad_config_fails_fast_with_clear_message(raw, message):
    # A typo'd or out-of-range control parameter must stop the run, not silently use a default.
    with pytest.raises(ConfigError, match=message):
        parse_rules(raw)
