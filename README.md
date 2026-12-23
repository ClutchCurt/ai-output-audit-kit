# ai-output-audit-kit

[![CI](https://github.com/ClutchCurt/ai-output-audit-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/ClutchCurt/ai-output-audit-kit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Problem:** teams are starting to use AI-drafted text in financial reporting with no evidence that anyone checked it, and "we reviewed it" isn't an audit trail.

`ai-output-audit-kit` is a small Python CLI I built to audit AI-generated outputs the way an accounting controls team audits a reconciliation. Each check follows the chain **risk → control → test → evidence**, and the run ends with a sign-off sheet a human reviewer signs.

> Status: v0.1, a portfolio project. Built and tested on synthetic data only. It isn't production software, and nothing in it comes from any employer.

## 60-second demo

The sample data is 22 AI-drafted month-end variance comments (for example, "Revenue increased $150,000 (13.6%)…"). Each one cites a synthetic trial-balance extract.

```
$ audit run examples/outputs.csv --rules examples/rules.yaml --reviewer "Jane Doe"
Audited 22 records.
  C1 Source grounding   pass  20  fail   1  not tested   1
  C2 Numeric tie-out    pass  20  fail   1  not tested   1
  C3 PII detection      pass  19  fail   3  not tested   0
  C4 Required fields    pass  20  fail   2  not tested   0
  C5 Review sampling     12 selected (8 exceptions + random sample)
Wrote audit_out/evidence_log.csv
Wrote audit_out/evidence_log.json
Wrote audit_out/signoff.html
```

Open `audit_out/signoff.html`. It shows results by control, every exception with its detail, a random sample of passing items, and blank reviewer / review date / conclusion / signature lines.

## Quick start

```bash
git clone https://github.com/ClutchCurt/ai-output-audit-kit.git
cd ai-output-audit-kit
python -m pip install -e ".[dev]"
audit run examples/outputs.csv --rules examples/rules.yaml --reviewer "Your Name"
pytest -q
```

You'll need Python 3.10+. Using a virtual environment is recommended. The runtime depends only on `pyyaml`, and the tests need `pytest`.

## The five checks

| ID | Check | What it does | Failure it catches |
|---|---|---|---|
| C1 | Source grounding | Each sentence's content words must overlap the cited source by at least `min_overlap` | Claims not in the source |
| C2 | Numeric tie-out | Every number must match a source value within the precision it's stated at (`$0.15 million` = ±$5,000) | Wrong amounts and percentages |
| C3 | PII detection | Email, phone, SSN, and Luhn-valid card numbers; detected values are masked in evidence | Personal data in reports |
| C4 | Required fields | Fields present, non-blank, matching a pattern or allowed list | Outputs with no lineage to entity, period, model or source |
| C5 | Review sampling | All exceptions, plus a seeded random sample of passes, go to human review | Automated checks being trusted blindly |

The full risk / control / test / evidence write-up, mapped to the NIST AI RMF, is in [docs/control_matrix.md](docs/control_matrix.md).

## Known failures (planted in the sample data)

The sample data has deliberate errors. The end-to-end test reads [`examples/known_failures.csv`](examples/known_failures.csv) and asserts that each one is caught **and that nothing else is flagged**.

| Record | Planted error | Caught by | Result |
|---|---|---|---|
| R-004 | Revenue variance stated as $175,000; source shows $150,000 | C2 | FAIL |
| R-007 | Employee SSN copied into the commentary | C3 | FAIL |
| R-010 | Personal email address in the commentary | C3 | FAIL |
| R-012 | `model` field blank (no lineage to the generating model) | C4 | FAIL |
| R-013 | Period in the wrong format (`Oct-2026`) | C4 | FAIL |
| R-015 | Forward-looking acquisition claim that isn't in the source | C1 | FAIL |
| R-017 | **False positive:** order number `482913057` matches the SSN pattern | C3 | FAIL, cleared in review |
| R-019 | Cited source file doesn't exist | C1, C2 | NOT_TESTED |

R-017 is on purpose. A missed SSN can't be undone, while a false flag costs a reviewer about a minute. So the PII detector favors recall, and C5 sends every flag to a human. See [the control matrix](docs/control_matrix.md#known-false-positive-c3).

## How well does it work?

I tested the checks on 50 comments written by a real model (Claude Haiku) from new synthetic extracts, half of them with one planted error, without changing the rules.

- **Flagged 14 of 25 flawed outputs**, and wrongly flagged 0 of 25 clean ones.
- **Caught:** 5 of 5 unsupported causes, 4 of 5 wrong amounts, and 5 of 5 personal-data cases (only 2 of those by the PII check itself).
- **Missed all 10** reversed directions ("fell" for "rose") and figures taken from the wrong account.

It's a small sample. The [evaluation write-up](evaluation/README.md) covers the method, each miss and what to fix next.

## Design decisions

- **Evidence first.** Every run writes a run ID, UTC timestamp, tool version, SHA-256 hashes of the outputs file and the rules file, the sampling seed, and one row per record per check. Another person can re-perform the run and get the same answer.
- **Not tested is not passed.** If the cited source is missing or points outside the sources folder, C1 and C2 report `NOT_TESTED`. Those records count as exceptions and go to review.
- **Reproducible sampling.** The sample is drawn with `random.Random(seed)` over sorted record IDs, so the same inputs and seed always give the same selection.
- **Detected PII is masked in the evidence.** PII that C3 doesn't recognize, such as names, can still appear when a check quotes a failing sentence. Numbers inside PII are left out of the tie-out so they aren't echoed back. Evidence CSV cells are guarded against spreadsheet formula injection, and the HTML escapes all output text.
- **Fail fast on config.** Unknown keys (at any level), out-of-range or non-finite thresholds and bad regexes in `rules.yaml` stop the run (exit code 2) instead of quietly falling back to defaults. Unreadable or non-UTF-8 inputs are reported, not crashed on.
- **The review date is blank on purpose.** The tool fills in the date the sheet was *prepared*. The *review* date and the conclusion are left for the reviewer, since dating a review before it happens defeats the control.
- **Minimal dependencies.** Standard library, plus `pyyaml` for config and `pytest` for tests. No ML models, so results are deterministic and explainable line by line.

## Limitations

- **The grounding tokenizer is ASCII-only.** Output with no recognizable English words is reported as NOT_TESTED, not passed.
- **Grounding is lexical, not semantic.** A faithful paraphrase can fail, and a sentence that reuses source words in a false way ("revenue fell" when it rose) can pass. Direction words aren't verified: all 5 reversed directions in the evaluation got through.
- **Tie-out matches magnitudes, not meaning.** It confirms each number exists in the source, not that it's attached to the right account. Signs are ignored, and a common number (like `10`) can match by coincidence.
- **PII detection is regex only.** It doesn't detect names or addresses, phone formats are US-style, and it produces false positives (see R-017).
- **The sampling size is a policy choice,** not a statistically derived attribute-sampling plan.
- **Input formats:** the outputs file is CSV, and sources are CSV or plain-text files in one folder.
- **Tested only on synthetic data** (`examples/` and `evaluation/`), not on real company data.

## Project layout

```
src/audit_kit/
  cli.py          argparse entry point (`audit run ...`)
  config.py       rules.yaml -> validated, frozen dataclasses
  inputs.py       outputs CSV, source loading (with path-traversal guard), hashing
  runner.py       runs C1-C4 per record, then C5 sampling
  checks/         grounding, tieout, pii, required, sampling
  report/         evidence log (CSV/JSON) and HTML sign-off
examples/         synthetic outputs, sources, rules, known_failures answer key
evaluation/       50 labeled model-written outputs, scorer, results
docs/             control matrix with NIST AI RMF mapping
tests/            unit tests per check + end-to-end CLI tests
```

## License

MIT. See [LICENSE](LICENSE).
