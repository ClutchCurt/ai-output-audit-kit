import importlib.util
import shutil

import pytest

from conftest import ROOT

spec = importlib.util.spec_from_file_location("score", ROOT / "evaluation" / "score.py")
score_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score_module)

HEADER = "record_id,entity,period,model,source_ref,output_text\n"
META = "US01,2026-10,m,US01_2026-10.csv"


@pytest.fixture
def evaluation_dir(tmp_path):
    here = tmp_path / "evaluation"
    shutil.copytree(ROOT / "examples" / "sources", here / "sources")
    (here / "outputs.csv").write_text(
        HEADER
        + f'R-001,{META},"Revenue increased $150,000 on new enterprise contracts."\n'
        + f'R-002,{META},"Revenue increased $175,000 on new enterprise contracts."\n'
        + f'R-003,{META},"Revenue decreased $150,000 on new enterprise contracts."\n'
        + f'R-004,{META},"Revenue increased $1 on new enterprise contracts."\n'
        + f'R-005,{META},"Revenue increased $150,000 on annual merit increases."\n',
        encoding="utf-8",
    )
    (here / "labels.csv").write_text(
        "record_id,label\nR-001,none\nR-002,wrong_amount\nR-003,reversed_direction\nR-004,none\nR-005,unsupported_cause\n", encoding="utf-8"
    )
    return here


def test_score_separates_catches_misses_and_false_flags(evaluation_dir):
    result = score_module.score(evaluation_dir)
    assert result["by_type"]["wrong_amount"]["caught_as_designed"] == 1
    assert result["by_type"]["reversed_direction"]["caught_as_designed"] == 1
    assert result["by_type"]["unsupported_cause"]["missed"] == ["R-005"]
    assert result["clean_total"] == 2
    assert result["false_flags"] == {"R-004": ["C2"]}


def test_unlabeled_output_stops_scoring(evaluation_dir):
    (evaluation_dir / "labels.csv").write_text("record_id,label\nR-001,none\n", encoding="utf-8")
    with pytest.raises(ValueError, match="same records"):
        score_module.score(evaluation_dir)


def test_wilson_interval_matches_known_value():
    low, high = score_module.wilson_interval(5, 5)
    assert low == pytest.approx(0.566, abs=0.001) and high == pytest.approx(1.0)


def test_published_unseen_results_match_the_code():
    # evaluation/README.md and README.md quote these numbers.
    result = score_module.score(ROOT / "evaluation" / "set2")
    caught = {e: (r["caught_as_designed"], r["caught_by_any"]) for e, r in result["by_type"].items()}
    assert caught == {
        "wrong_amount": (10, 10),
        "unsupported_cause": (9, 9),
        "personal_data": (2, 10),
        "reversed_direction": (10, 10),
        "wrong_account_figure": (10, 10),
    }
    assert result["clean_total"] == 50
    assert result["false_flags"] == {"R-005": ["C6"], "R-049": ["C1"]}


def test_published_results_match_the_code():
    # evaluation/README.md quotes these numbers. If a check changes them, update the write-up too.
    result = score_module.score(ROOT / "evaluation" / "set1")
    caught = {error: (row["caught_as_designed"], row["caught_by_any"]) for error, row in result["by_type"].items()}
    assert caught == {
        "wrong_amount": (5, 5),
        "unsupported_cause": (5, 5),
        "personal_data": (2, 5),
        "reversed_direction": (5, 5),
        "wrong_account_figure": (5, 5),
    }
    assert (result["clean_total"], result["false_flags"]) == (25, {"R-013": ["C6"]})
