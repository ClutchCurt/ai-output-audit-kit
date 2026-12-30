"""Regression tests for defects found in the v0.2 code review."""

import pytest

from audit_kit.accounts import build_table
from audit_kit.checks.direction import check_direction
from audit_kit.checks.tieout import check_tieout
from audit_kit.config import TableRule, TieoutRule
from audit_kit.inputs import InputError, load_outputs, load_source
from audit_kit.models import Status

from conftest import make_record

RULE = TieoutRule()


def row(account, current, prior, **extra):
    return {"period": "2026-10", "account": account, "current": current, "prior": prior, **extra}


ROWS = [
    row("Revenue", "845000", "910000", variance="-65000"),
    row("Freight expense", "38400", "27900", variance="10500"),
    row("Rent expense", "42000", "42000", variance="0"),
]


def run(text, rows=ROWS):
    table = build_table(rows, TableRule())
    source = "\n".join(" | ".join(r.values()) for r in rows)
    record = make_record(text)
    return (check_tieout(record, source, RULE, table=table).status, check_direction(record, table, RULE).status)


@pytest.mark.parametrize(
    "text",
    [
        "October saw an increase in total revenue.",
        "Revenue, after returns, increased.",
        "Revenue was not lower than last month.",
        "Revenue changed +$65,000.",
        "Rent expense did not increase.",
        "Revenue was $845,000. Insurance increased.",
        "Revenue was $845,000. Headcount costs of $42,000 rose.",
    ],
)
def test_direction_never_passes_or_guesses_when_wording_is_unclear(text):
    _, direction = run(text)
    assert direction is (Status.FAIL if text in {
        "Revenue, after returns, increased.", "Revenue changed +$65,000.",
    } else Status.NOT_TESTED)


def test_follow_up_sentence_still_inherits_its_account():
    assert run("Revenue was $845,000. It fell $65,000.") == (Status.PASS, Status.PASS)
    assert run("Revenue was $845,000. This rose $65,000.")[1] is Status.FAIL


def test_unknown_subject_does_not_borrow_the_previous_account():
    assert run("Revenue was $845,000. Insurance came to $845,000.")[0] is Status.NOT_TESTED


@pytest.mark.parametrize("text", ["Rent expense was USD999,000.", "Revenue was $.7M.", "Revenue was $2,026."])
def test_wrong_amounts_in_unusual_formats_fail(text):
    assert run(text)[0] is Status.FAIL


def test_balance_that_looks_like_a_year_is_still_an_amount():
    assert run("Snow removal was $1,900.", [row("Snow removal", "1900", "6700")])[0] is Status.PASS


def test_currency_code_and_year_still_tie():
    assert run("Revenue was USD845,000 in October 2026.")[0] is Status.PASS


@pytest.mark.parametrize("text", ["Revenue was nine hundred thousand dollars.", "  "])
def test_untestable_amounts_are_not_passed(text):
    assert run(text)[0] is Status.NOT_TESTED


def test_account_name_containing_a_cause_phrase_does_not_crash():
    rows = [row("Due to affiliates", "5000", "4000")]
    assert run("Due to affiliates was $5,000.", rows) == (Status.PASS, Status.PASS)
    assert run("Due to affiliates fell to $5,000.", rows)[1] is Status.FAIL


def test_similar_account_names_are_told_apart():
    rows = [row("Sales - Product A", "100000", "90000"), row("Sales - Product B", "50000", "40000")]
    assert run("Product B had a strong month with sales of $100,000.", rows)[0] is Status.FAIL


def test_name_shared_by_two_accounts_is_not_guessed():
    rows = [row("Interest income", "900", "800"), row("Interest expense", "500", "600")]
    assert run("Interest fell to $500.", rows) == (Status.NOT_TESTED, Status.NOT_TESTED)
    assert run("Interest expense fell to $500.", rows) == (Status.PASS, Status.PASS)


def test_negative_balances_are_left_to_a_reviewer():
    assert run("Net loss decreased.", [row("Net loss", "(5,000)", "(8,000)")])[1] is Status.NOT_TESTED


@pytest.mark.parametrize("text, private", [
    ("Revenue rose, ship to 4521 B Oak Street.", "4521"),
    ("Revenue rose, DOB 14.03.1985.", "14.03"),
    ("Revenue rose, patient 58 m.", "58"),
])
def test_numbers_that_may_be_personal_are_not_echoed(text, private):
    table = build_table(ROWS, TableRule())
    result = check_tieout(make_record(text), "nothing", RULE, table=table)
    assert result.status is Status.FAIL and private not in result.detail


def test_unquoted_comma_in_output_text_stops_the_run(tmp_path):
    path = tmp_path / "outputs.csv"
    path.write_text("record_id,output_text\nR-001,Revenue was $845,000\n", encoding="utf-8")
    with pytest.raises(InputError, match="row 2"):
        load_outputs(path)


def test_uneven_source_rows_disable_the_account_table(tmp_path):
    (tmp_path / "s.csv").write_text("account,current,prior\nRevenue,1,2\nFreight,1,2,3\n", encoding="utf-8")
    source, _ = load_source(tmp_path, "s.csv")
    assert source.rows == ()
