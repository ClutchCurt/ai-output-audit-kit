from audit_kit.checks.required import check_required
from audit_kit.config import FieldRule
from audit_kit.models import Status

from conftest import make_record

RULES = (
    FieldRule("record_id"),
    FieldRule("model"),
    FieldRule("entity", allowed=("US01", "US02")),
    FieldRule("period", pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
)


def test_complete_record_passes():
    assert check_required(make_record("text"), RULES).status is Status.PASS


def test_blank_model_fails_lineage_requirement():
    result = check_required(make_record("text", model=""), RULES)
    assert result.status is Status.FAIL
    assert "model: missing" in result.detail


def test_pattern_and_allowed_values_are_enforced():
    result = check_required(make_record("text", period="Oct-2026", entity="UK01"), RULES)
    assert result.status is Status.FAIL
    assert "period" in result.detail and "entity" in result.detail


def test_invalid_field_value_is_redacted_in_evidence():
    result = check_required(make_record("text", entity="jane@x.com 987-65-4321"), RULES)
    assert result.status is Status.FAIL
    assert "987-65-4321" not in result.detail and "jane@x.com" not in result.detail


def test_column_absent_from_file_fails():
    record = make_record("text")
    rules = (FieldRule("approver"),)
    assert check_required(record, rules).status is Status.FAIL
