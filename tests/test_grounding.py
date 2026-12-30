from audit_kit.checks.grounding import check_grounding
from audit_kit.config import GroundingRule
from audit_kit.models import Status

from conftest import make_record

SOURCE = "account,variance,driver\nRevenue,150000,New enterprise contracts signed in October\n"
RULE = GroundingRule(min_overlap=0.5, neutral_terms=frozenset({"increased", "driven"}))


def test_sentence_supported_by_source_passes():
    record = make_record("Revenue increased, driven by new enterprise contracts signed in October.")
    assert check_grounding(record, SOURCE, RULE).status is Status.PASS


def test_one_unsupported_sentence_fails_the_whole_output():
    record = make_record(
        "Revenue increased on new enterprise contracts. "
        "Management expects revenue to double next year due to a pending acquisition."
    )
    result = check_grounding(record, SOURCE, RULE)
    assert result.status is Status.FAIL
    assert "sentence 2" in result.detail
    assert "acquisition" not in result.detail  # evidence points to the sentence, never quotes it


def test_missing_source_is_not_tested():
    assert check_grounding(make_record("Revenue increased."), None, RULE).status is Status.NOT_TESTED
