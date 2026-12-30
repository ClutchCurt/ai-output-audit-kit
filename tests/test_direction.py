import pytest

from audit_kit.accounts import build_table
from audit_kit.checks.direction import check_direction
from audit_kit.config import TableRule, TieoutRule
from audit_kit.models import Status

from conftest import make_record

ROWS = [
    {"account": "Revenue", "current": "1250000", "prior": "1100000"},
    {"account": "Cost of goods sold", "current": "610000", "prior": "560000"},
    {"account": "Freight expense", "current": "9500", "prior": "14200"},
    {"account": "Inventory write-down", "current": "33500", "prior": "4200"},
    {"account": "Rent", "current": "42000", "prior": "42000"},
]
TABLE = build_table(ROWS, TableRule(abbreviations={"COGS": "cost of goods sold"}))


def check(text, table=TABLE):
    return check_direction(make_record(text), table, TieoutRule())


@pytest.mark.parametrize(
    "text",
    [
        "Revenue increased $150,000 on new contracts.",
        "Revenue was $150,000 higher as demand fell elsewhere.",
        "COGS up $50K (8.9%) to $610K.",
        "Freight fell $4,700 on higher carrier discounts.",
        "On higher discounts, freight expense dropped to $9,500 from $14,200.",
        "Freight came in at $9,500, down $4,700 (33.1%).",
        "Inventory write-down of $33.5K, up from $4.2K.",
        "Inventory write down of $33,500 versus $4,200 prior.",
        "Rent was flat at $42,000.",
        "Lower freight expense reflects new carrier rates.",
        "Freight went from $14,200 to $9,500.",
        "Freight expense was $9,500.",
    ],
)
def test_correct_directions_pass(text):
    result = check(text)
    assert result.status is Status.PASS, result.detail


@pytest.mark.parametrize(
    "text",
    [
        "Revenue decreased $150,000 on new contracts.",
        "Revenue was $150,000 lower.",
        "COGS down $50K (8.9%) to $610K.",
        "Freight expense came in at $9,500, up $4,700 (33.1%).",
        "Inventory write-down of $33.5K, down from $4.2K.",
        "Freight of $14.2K versus $9.5K prior.",
        "Freight went from $9,500 to $14,200.",
        "Rent rose to $42,000.",
        "Freight was flat this month.",
        "Higher freight expense reflects new carrier rates.",
        "Revenue increased $150,000. Freight rose $4,700.",
    ],
)
def test_reversed_directions_fail(text):
    result = check(text)
    assert result.status is Status.FAIL, result.detail


def test_failure_detail_shows_the_source_figures():
    assert "14,200 to 9,500" in check("Freight rose $4,700.").detail


@pytest.mark.parametrize(
    "text, reason",
    [
        ("Spending increased this month.", "which account"),
        ("Revenue increased while freight expense increased.", "more than one account"),
    ],
)
def test_unclear_subject_goes_to_review(text, reason):
    result = check(text)
    assert result.status is Status.NOT_TESTED and reason in result.detail


def test_account_listed_twice_is_not_tested():
    table = build_table([ROWS[0], {**ROWS[0], "current": "1"}], TableRule())
    assert check("Revenue increased.", table).status is Status.NOT_TESTED


def test_source_without_the_configured_columns_is_not_tested():
    assert build_table([{"item": "Revenue"}], TableRule()) is None
    assert check("Revenue increased.", None).status is Status.NOT_TESTED
