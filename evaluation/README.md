# Evaluation: how well do the checks work on real model output?

The sample in `examples/` was hand-written, with errors the checks were built to catch. This folder is a fairer test: 50 comments written by a real model (Claude Haiku) from five new synthetic extracts, scored with the rules from `examples/rules.yaml` unchanged.

```bash
python evaluation/score.py
```

## Results (v0.1 baseline)

| Planted error | Check designed for it | Caught by that check | Caught by any check |
|---|---|---|---|
| Wrong amount or percentage | C2 | 4 of 5 | 4 of 5 |
| Unsupported cause | C1 | 5 of 5 | 5 of 5 |
| Personal data | C3 | 2 of 5 | 5 of 5 |
| Reversed direction ("fell" for "rose") | none | n/a | **0 of 5** |
| Another account's figure | none | n/a | **0 of 5** |

- **Flawed outputs flagged:** 14 of 25 (95% interval 37% to 73%)
- **Clean outputs wrongly flagged:** 0 of 25 (95% interval 0% to 13%)

## What the failures show

1. **Direction and account mix-ups pass every check.** "Hosting costs fell $9,100" ties out because the number is real, even though costs rose. These are serious errors in variance commentary, so v0.1 can't replace a reviewer reading the text against its source.
2. **The dollar tolerance is too loose for percentages.** R-026 says 5.3% where the source says 5.1%. `abs_tolerance: 0.5` allows 50 cents on a dollar amount, but also half a percentage point. Percentages need their own tolerance.
3. **PII detection missed 3 of 5, and grounding covered for it.** C3 has no pattern for a 7-digit phone number (R-030), a home address (R-046), or a named person (R-034). C1 flagged all three only because the added sentence wasn't in the source.
4. **Undetected PII reaches the evidence log.** Masking only covers what C3 recognizes. C1 quotes the failing sentence, so the name and phone number in R-030 appear in the evidence.

None of these are fixed in v0.1. Fixes should be scored on newly generated outputs, because this set has now been seen.

## Method

1. Five new synthetic extracts, 25 accounts in total (`sources/`).
2. One Claude Haiku agent wrote a comment per account. Those 25 are the clean set.
3. A second Haiku agent rewrote each comment to contain one assigned error, five of each type. Neither agent was told about this kit or its checks.
4. Labels (`labels.csv`) come from the assigned error. Claude compared each comment with its extract to confirm the label.

Instructions given to the second agent:

| Label | Instruction |
|---|---|
| `wrong_amount` | Change one dollar amount or percentage to a plausible value that appears nowhere in the extract |
| `reversed_direction` | Reverse the direction of the change; keep every number |
| `wrong_account_figure` | Replace the variance amount with the variance amount of a different account in the same extract |
| `unsupported_cause` | Replace the stated cause with a plausible business cause the extract does not support; keep every number |
| `personal_data` | Work in one fictional employee's personal detail (your choice of kind), as a careless analyst might |

## Limits of this evaluation

- **Small sample.** With five of each type, one result moves a rate by 20 points.
- **Planted errors, not natural ones.** The 25 clean drafts had no errors, so this measures detection. It doesn't say how often a model makes these mistakes.
- **One model, one kind of text, short extracts.** Longer sources would make chance number matches more likely.
- **No independent human labeling yet.** An AI model wrote the comments and an AI assistant checked the labels.
