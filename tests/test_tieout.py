import pytest

from audit_kit.accounts import build_table
from audit_kit.checks.tieout import check_tieout
from audit_kit.config import TableRule, TieoutRule
from audit_kit.models import Status
from audit_kit.text import extract_numbers

from conftest import make_record

SOURCE = "account,current,prior,variance,variance_pct\nRevenue,1250000,1100000,150000,13.6\nT&E,9500,14200,-4700,-33.1\n"
RULE = TieoutRule(abs_tolerance=0.5)


@pytest.mark.parametrize(
    "text, value",
    [
        ("$1,250,000", 1_250_000),
        ("(4,700)", 4_700),
        ("13.6%", 13.6),
        ("$0.15 million", 150_000),
        ("$150K", 150_000),
        ("$3.4B", 3_400_000_000),
        ("$1.2mm", 1_200_000),
        ("$1.2 Million", 1_200_000),
    ],
)
def test_number_formats_parse_to_magnitudes(text, value):
    assert [n.value for n in extract_numbers(text)] == [pytest.approx(value)]


def test_identifiers_like_quarter_labels_are_not_numbers():
    assert extract_numbers("Q3 results for R2D2") == []


def test_supported_numbers_pass():
    record = make_record("Revenue rose $150,000 (13.6%); T&E fell $4,700.")
    assert check_tieout(record, SOURCE, RULE).status is Status.PASS


def test_hallucinated_amount_fails_and_names_the_number():
    result = check_tieout(make_record("Revenue rose $175,000."), SOURCE, RULE)
    assert result.status is Status.FAIL
    assert "175,000" in result.detail


def test_rounded_amount_ties_within_its_stated_precision():
    # "$0.15 million" is only precise to +/- $5,000, so it ties to 150,000 but "$0.16 million" does not.
    assert check_tieout(make_record("Revenue rose $0.15 million."), SOURCE, RULE).status is Status.PASS
    assert check_tieout(make_record("Revenue rose $0.16 million."), SOURCE, RULE).status is Status.FAIL


def test_whole_number_scaled_claim_cannot_tie_loosely():
    # "$2 million" must not tie to 1,250,000 just because it's written without decimals.
    assert check_tieout(make_record("Revenue was $2 million."), SOURCE, RULE).status is Status.FAIL


def test_missing_source_is_not_tested_rather_than_passed():
    result = check_tieout(make_record("Revenue rose $150,000."), None, RULE)
    assert result.status is Status.NOT_TESTED


ROWS = [
    {"account": "Revenue", "current": "1250000", "prior": "1100000", "variance": "150000", "variance_pct": "13.6"},
    {"account": "Freight expense", "current": "9500", "prior": "14200", "variance": "-4700", "variance_pct": "-33.1"},
]
TABLE = build_table(ROWS, TableRule())
TABLE_TEXT = "\n".join(" | ".join(row.values()) for row in ROWS)


def tie_to_row(text):
    return check_tieout(make_record(text), TABLE_TEXT, RULE, table=TABLE)


def test_real_figure_from_another_account_fails():
    result = tie_to_row("Revenue rose $4,700 (13.6%).")
    assert result.status is Status.FAIL
    assert "different account" in result.detail and "4,700" in result.detail


def test_figures_on_their_own_rows_pass_across_sentences():
    assert tie_to_row("Revenue rose $150,000. Freight fell $4,700; it is now $9,500.").status is Status.PASS


def test_figure_with_no_identifiable_account_is_not_tested():
    assert tie_to_row("Spending came to $9,500.").status is Status.NOT_TESTED


def test_percentages_do_not_get_the_dollar_tolerance():
    assert tie_to_row("Revenue rose 13.8%.").status is Status.FAIL
    assert tie_to_row("Revenue rose 13.6 percent.").status is Status.PASS
    assert tie_to_row("Revenue rose 14%.").status is Status.PASS  # correctly rounded


def test_bare_digits_are_not_echoed_in_evidence():
    detail = tie_to_row("Revenue rose $150,000, per ext 5550142.").detail
    assert "5550142" not in detail and "1 not shown" in detail
