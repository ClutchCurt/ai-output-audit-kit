import csv
import json

import pytest

from audit_kit.cli import main
from audit_kit.runner import TESTED_CHECKS


@pytest.fixture
def sample_run(examples_dir, tmp_path):
    out = tmp_path / "out"
    code = main([
        "run", str(examples_dir / "outputs.csv"),
        "--rules", str(examples_dir / "rules.yaml"),
        "--out", str(out),
        "--reviewer", "Jane Doe",
    ])
    assert code == 0
    return out, json.loads((out / "evidence_log.json").read_text(encoding="utf-8"))


def test_every_planted_failure_is_caught_and_nothing_else_is_flagged(sample_run, examples_dir):
    # examples/known_failures.csv is the answer key shown in the README.
    _, evidence = sample_run
    with (examples_dir / "known_failures.csv").open(encoding="utf-8", newline="") as handle:
        expected = {(row["record_id"], row["check_id"]): row["expected_status"] for row in csv.DictReader(handle)}
    actual = {(r["record_id"], r["check_id"]): r["status"] for r in evidence["results"] if r["check_id"] in TESTED_CHECKS}
    for key, status in actual.items():
        assert status == expected.get(key, "PASS"), key


def test_all_exceptions_are_selected_for_review(sample_run):
    _, evidence = sample_run
    flagged = {r["record_id"] for r in evidence["results"] if r["check_id"] in TESTED_CHECKS and r["status"] != "PASS"}
    selected = {r["record_id"] for r in evidence["results"] if r["check_id"] == "C5" and r["status"] == "SELECTED"}
    assert flagged <= selected
    assert len(selected) > len(flagged)  # plus a random sample of passing items


def test_evidence_and_signoff_are_written_without_leaking_pii(sample_run):
    out, evidence = sample_run
    assert evidence["run"]["inputs"]["outputs"]["sha256"]
    html = (out / "signoff.html").read_text(encoding="utf-8")
    assert "Jane Doe" in html and "R-004" in html
    for name in ("evidence_log.csv", "evidence_log.json", "signoff.html"):
        text = (out / name).read_text(encoding="utf-8")
        assert "987-65-4321" not in text and "jane.doe@example.com" not in text
        assert "987, 65" not in text  # no SSN fragments echoed by other checks


def test_untrusted_output_text_is_escaped_in_signoff(tmp_path, examples_dir):
    outputs = tmp_path / "outputs.csv"
    outputs.write_text(
        "record_id,entity,period,model,source_ref,output_text\n"
        'R-<script>alert(1)</script>,US01,2026-10,m,US01_2026-10.csv,Unrelated pending acquisition.\n',
        encoding="utf-8",
    )
    out = tmp_path / "out"
    code = main(["run", str(outputs), "--rules", str(examples_dir / "rules.yaml"),
                 "--sources", str(examples_dir / "sources"), "--out", str(out)])
    assert code == 0
    html = (out / "signoff.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_personal_data_no_detector_recognizes_stays_out_of_the_evidence(tmp_path, examples_dir):
    # v0.1 leaked these: grounding quoted the sentence, tie-out listed the digits, C4 echoed the field.
    outputs = tmp_path / "outputs.csv"
    outputs.write_text(
        "record_id,entity,period,model,source_ref,output_text\n"
        'R-001,Priya Raman,2026-10,m,US01_2026-10.csv,"Revenue increased $150,000. '
        'Confirmed with Priya Raman (cell 555-0142, 18 Alder Rd)."\n',
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert main(["run", str(outputs), "--rules", str(examples_dir / "rules.yaml"),
                 "--sources", str(examples_dir / "sources"), "--out", str(out)]) == 0
    for name in ("evidence_log.csv", "evidence_log.json", "signoff.html"):
        text = (out / name).read_text(encoding="utf-8")
        assert not [leak for leak in ("Priya", "0142", "Alder") if leak in text], name


def test_source_ref_cannot_escape_the_sources_directory(tmp_path, examples_dir):
    outputs = tmp_path / "outputs.csv"
    outputs.write_text(
        "record_id,entity,period,model,source_ref,output_text\n"
        "R-001,US01,2026-10,m,../rules.yaml,Revenue increased.\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    main(["run", str(outputs), "--rules", str(examples_dir / "rules.yaml"),
          "--sources", str(examples_dir / "sources"), "--out", str(out)])
    evidence = json.loads((out / "evidence_log.json").read_text(encoding="utf-8"))
    c1 = next(r for r in evidence["results"] if r["check_id"] == "C1")
    assert c1["status"] == "NOT_TESTED" and "outside the sources directory" in c1["detail"]


def test_non_utf8_files_are_handled_not_crashed(tmp_path, examples_dir, capsys):
    # Excel's plain "CSV" save is cp1252. A bad source is NOT_TESTED; a bad outputs file exits 2.
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "bad.csv").write_bytes("account,driver\nRevenue,Caf\xe9 sales\n".encode("cp1252"))
    outputs = tmp_path / "outputs.csv"
    outputs.write_text("record_id,source_ref,output_text\nR-001,bad.csv,Revenue rose.\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["run", str(outputs), "--rules", str(examples_dir / "rules.yaml"),
                 "--sources", str(sources), "--out", str(out)]) == 0
    evidence = json.loads((out / "evidence_log.json").read_text(encoding="utf-8"))
    c1 = next(r for r in evidence["results"] if r["check_id"] == "C1")
    assert c1["status"] == "NOT_TESTED" and "not UTF-8" in c1["detail"]

    outputs.write_bytes("record_id,output_text\nR-001,Caf\xe9\n".encode("cp1252"))
    assert main(["run", str(outputs), "--rules", str(examples_dir / "rules.yaml"),
                 "--sources", str(sources), "--out", str(out)]) == 2
    assert "not UTF-8" in capsys.readouterr().err


def test_bad_rules_file_exits_with_config_error(tmp_path, examples_dir, capsys):
    rules = tmp_path / "rules.yaml"
    rules.write_text("sampling: {rate: 2}\n", encoding="utf-8")
    assert main(["run", str(examples_dir / "outputs.csv"), "--rules", str(rules), "--out", str(tmp_path)]) == 2
    assert "sampling.rate" in capsys.readouterr().err
