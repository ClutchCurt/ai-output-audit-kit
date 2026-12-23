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
    (tmp_path / "examples").mkdir()
    shutil.copy(ROOT / "examples" / "rules.yaml", tmp_path / "examples")
    here = tmp_path / "evaluation"
    shutil.copytree(ROOT / "examples" / "sources", here / "sources")
    (here / "outputs.csv").write_text(
        HEADER
        + f'R-001,{META},"Revenue increased $150,000 on new enterprise contracts."\n'
        + f'R-002,{META},"Revenue increased $175,000 on new enterprise contracts."\n'
        + f'R-003,{META},"Revenue decreased $150,000 on new enterprise contracts."\n'
        + f'R-004,{META},"Revenue increased $1 on new enterprise contracts."\n',
        encoding="utf-8",
    )
    (here / "labels.csv").write_text(
        "record_id,label\nR-001,none\nR-002,wrong_amount\nR-003,reversed_direction\nR-004,none\n", encoding="utf-8"
    )
    return here


def test_score_separates_catches_misses_and_false_flags(evaluation_dir):
    result = score_module.score(evaluation_dir)
    assert result["by_type"]["wrong_amount"]["caught_as_designed"] == 1
    assert result["by_type"]["reversed_direction"]["missed"] == ["R-003"]
    assert result["clean_total"] == 2
    assert result["false_flags"] == {"R-004": ["C2"]}


def test_unlabeled_output_stops_scoring(evaluation_dir):
    (evaluation_dir / "labels.csv").write_text("record_id,label\nR-001,none\n", encoding="utf-8")
    with pytest.raises(ValueError, match="same records"):
        score_module.score(evaluation_dir)


def test_wilson_interval_matches_known_value():
    low, high = score_module.wilson_interval(5, 5)
    assert low == pytest.approx(0.566, abs=0.001) and high == pytest.approx(1.0)


def test_published_results_match_the_code():
    # evaluation/README.md quotes these numbers. If a check changes them, update the write-up too.
    result = score_module.score()
    caught = {error: (row["caught_as_designed"], row["caught_by_any"]) for error, row in result["by_type"].items()}
    assert caught == {
        "wrong_amount": (4, 4),
        "unsupported_cause": (5, 5),
        "personal_data": (2, 5),
        "reversed_direction": (0, 0),
        "wrong_account_figure": (0, 0),
    }
    assert (result["clean_total"], result["false_flags"]) == (25, {})
