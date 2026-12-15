from audit_kit.checks.pii import check_pii
from audit_kit.config import PiiRule
from audit_kit.models import Status

from conftest import make_record

RULE = PiiRule()


def test_ssn_is_flagged_and_masked_in_evidence():
    result = check_pii(make_record("Bonus for employee SSN 987-65-4321 accrued."), RULE)
    assert result.status is Status.FAIL
    assert "ssn" in result.detail
    # The evidence log must not re-leak the PII it found.
    assert "987-65-4321" not in result.detail
    assert "4321" in result.detail


def test_email_and_phone_are_flagged():
    result = check_pii(make_record("Call 415-555-0134 or email jane.doe@example.com."), RULE)
    assert result.status is Status.FAIL
    assert "email" in result.detail and "phone" in result.detail
    assert "phone" in check_pii(make_record("Call (415)555-0134."), RULE).detail


def test_dollar_amounts_and_percentages_are_not_pii():
    result = check_pii(make_record("Revenue rose $1,250,000 (13.6%) on 4,700 units in 2026."), RULE)
    assert result.status is Status.PASS


def test_card_number_requires_valid_luhn_checksum():
    assert check_pii(make_record("Card 4111 1111 1111 1111 on file."), RULE).status is Status.FAIL
    assert check_pii(make_record("Batch 4111 1111 1111 1112 posted."), RULE).status is Status.PASS


def test_known_false_positive_order_number_is_flagged_as_ssn():
    # Deliberate recall-over-precision trade-off: a bare 9-digit order number looks like an SSN.
    # The control flags it and routes it to human review (C5), where the reviewer clears it.
    # If this test starts failing, the detector's precision changed; update docs/README accordingly.
    result = check_pii(make_record("Expedited freight on order 482913057."), RULE)
    assert result.status is Status.FAIL
    assert "ssn" in result.detail
