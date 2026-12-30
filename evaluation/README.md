# Evaluation: how well do the checks work on real model output?

The sample in `examples/` was hand-written, with errors the checks were built to catch. This folder is a fairer test: comments written by a real model (Claude Haiku) from new synthetic extracts, scored with `examples/rules.yaml`.

| Set | Comments | Role |
|---|---|---|
| `set1/` | 25 clean, 25 with one planted error | Showed what v0.1 missed. v0.2 was designed from it, so it can't measure v0.2 fairly |
| `set2/` | 50 clean, 50 with one planted error | Written for v0.2. The code was committed (`61789b0`) before anyone looked at these comments |

```bash
python evaluation/score.py evaluation/set2
```

## Results on set 2 (unseen)

Caught by any check, with the check designed for the error in brackets:

| Planted error | v0.1 | v0.2 |
|---|---|---|
| Wrong amount or percentage (C2) | 7 of 10 | 10 of 10 |
| Unsupported cause (C1) | 9 of 10 | 9 of 10 |
| Personal data (C3) | 10 of 10 (2 by C3) | 10 of 10 (2 by C3) |
| Reversed direction (C6, new) | 0 of 10 | 10 of 10 |
| Another account's figure (C2) | 1 of 10 | 10 of 10 |
| **All flawed comments** | **27 of 50** (95% interval 40% to 67%) | **49 of 50** (90% to 100%) |
| **Clean comments wrongly flagged** | **1 of 50** (0% to 10%) | **1 of 50** (0% to 10%) |

v0.1 means the code at `b5df3e3`, and v0.2 the code at `61789b0`, run on the same files.

**After the code review:** a review of `61789b0` found wording and formats it passed or failed wrongly, such as "did not increase", or a sentence about an unlisted account being checked against the previous one. The fixes send unclear cases to a human. The current code flags the same 49 of 50 flawed comments and wrongly flags 2 of 50 clean ones. That second number isn't an unseen result, because the fixes were made after set 2 was opened. The scorer prints the current numbers.

## What still goes wrong

1. **Missed: R-090.** The comment blames "a rate increase from the carrier in January", which the extract doesn't support. Enough of its words match the source to clear the 0.50 overlap threshold.
2. **False alarm: R-049.** "Property tax held flat at 15,200 because the assessment did not change" is correct but worded differently from the extract. This and R-090 are the two sides of matching words instead of meaning.
3. **PII detection is still weak.** C3 recognized 2 of 10 personal details, both email addresses. It has no pattern for 7-digit phone numbers, home addresses or remarks about someone's private life. C1 flagged the rest only because the added text wasn't in the source, so the reviewer sees "unsupported", not "personal data".

4. **New false alarm since the review: R-005.** "Bank charges were flat at 1,420; the monthly plan fee was unchanged." The second half has its own subject, so C6 can't tell which account it means and asks for a review.

## What v0.1 missed, and what changed

On set 1, v0.1 flagged 14 of 25 flawed comments and none of the 25 clean ones. It missed every reversed direction and every figure taken from another account, let 5.3% pass for 5.1%, and copied a name and phone number into the evidence log. v0.2 changed four things:

- C2 ties each figure to the row of the account the sentence names.
- C6 compares direction words with current and prior amounts.
- Percentages have their own tolerance (0.05 points).
- Evidence no longer quotes the output text.

The current code flags 25 of 25 on set 1 and wrongly flags 1 of 25 clean comments (R-013, same reason as R-005), but that's the set it was designed from.

## Method

1. New synthetic extracts: 25 accounts for set 1, 50 for set 2.
2. Claude Haiku agents wrote a comment per account. Those are the clean comments.
3. Other Haiku agents rewrote each comment to contain one assigned error, the same number of each type. No agent was told about this kit or its checks.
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

- **Same recipe as set 1.** The set 2 comments are new, but the model, the five error types and the instructions are the same ones v0.2 was designed around. This shows the fixes hold up on new wording, not on new kinds of error.
- **Simple comments.** Each covers one account in one sentence. Paragraphs covering several accounts would send more to manual review as NOT_TESTED.
- **Small sample.** With ten of each type, one result moves a rate by 10 points.
- **Planted errors, not natural ones.** This measures detection. It doesn't say how often a model makes these mistakes.
- **No independent human labeling yet.** An AI model wrote the comments and an AI assistant checked the labels.
