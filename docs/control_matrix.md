# Control Matrix

Each automated check is written the way a controls team documents a key control: the risk it addresses, the control objective, how it is tested, what evidence it leaves, and what happens to exceptions.

**Scope:** AI-drafted month-end variance commentary (synthetic sample data). Each output cites a source document (a trial-balance extract).
**Population:** every row in the outputs file. C1–C4 and C6 test 100% of the population. C5 then selects items for human review.
**Frequency:** once per batch of AI outputs, before the commentary is used.

## Matrix

| ID | Risk | Control objective | Control type | Test procedure (automated) | Evidence | Exception handling |
|---|---|---|---|---|---|---|
| C1 | The model states drivers or facts that aren't in the source (confabulation). | Every sentence of the output is supported by the cited source document. | Detective, automated | Split the output into sentences. Compare each sentence's content words to the source's words, excluding configured neutral commentary terms. Fail if any sentence's overlap is below `grounding.min_overlap`. If the source can't be loaded, the result is NOT_TESTED. | Per-record result with the failing sentence's number and overlap score. The text isn't quoted | Routed to review (C5). The reviewer confirms the claim against support or sends it back for rework |
| C2 | Amounts or percentages in the output don't agree to the books. | Every number in the output ties to the cited source, on the row of the account it describes, within the precision stated. | Detective, automated | Extract numbers (`$1,250,000`, `(4,700)`, `13.6%`, `$0.15 million`, `$150K`). Match each one by magnitude to a source value within max(implied rounding, `abs_tolerance`, `rel_tolerance` × value). Percentages use `pct_tolerance` instead of `abs_tolerance`. If the source is an account table, the value must be on the row of the account the sentence names. If no account can be identified, the result is NOT_TESTED. Implied rounding is capped at 5% of the stated value, so "$2 million" can't tie to 1.6M. Digits inside PII are excluded (C3 covers them). | Count of numbers tied, plus the amounts that didn't tie or belong to another account. Unmatched numbers not written as amounts are counted, not shown | Same as C1. A mis-stated number is a rework item |
| C3 | Personal data (SSN, email, phone, card number) is exposed in downstream reports. | Outputs contain no personal data. | Detective, automated | Regex detectors for email, phone, SSN (dashes optional) and card number (13–16 digits, Luhn-validated). | The type of each hit and a masked value (last 4 digits only). PII the detectors don't recognize (names, addresses) isn't reported, and no check quotes the output text | Routed to review. The reviewer clears it as a false positive or removes the PII. A known false positive is documented below |
| C4 | Outputs can't be traced to an entity, period, generating model or source (lineage gap). | Required metadata is present and well-formed. | Detective, automated | Each configured field exists and isn't blank, matches its `pattern`, and is in its `allowed` list. | The list of field problems | Routed to review. The record isn't used until its metadata is corrected |
| C5 | Automated checks miss errors, or exceptions are cleared without a human look. | Every exception, plus a random sample of passing items, gets documented human review. | Manual review, with a seeded automated selection | Select all records with any C1–C4 or C6 exception. Add a random sample of passing records: max(`min_items`, ⌈`rate` × passing⌉), drawn with `random.Random(seed)` over sorted IDs. | Selection reason per record, the seed, input SHA-256 hashes, and the sign-off sheet with reviewer, date, conclusion and signature | The sign-off conclusion is Accept, Accept with exceptions noted, or Reject (rework required) |
| C6 | The output says an account rose when it fell, or swaps current and prior. The numbers still tie, so C2 can't see it. | The stated direction of change agrees with the source. | Detective, automated | For each sentence, identify the account, then compare its direction words ("rose", "fell", "flat") and any "X versus Y" amounts to the source's current and prior columns. "Flat" allows a 1% change. Unclear account or wording, negation, a negative balance, or several accounts in one sentence: NOT_TESTED. | The account, the source's prior and current amounts, and the direction the output stated | Same as C1. A reversed direction is a rework item |

## Mapping to NIST AI RMF 1.0

Subcategories are from NIST AI 100-1 (AI Risk Management Framework 1.0). Risk names in the last column are from the Generative AI Profile (NIST AI 600-1).

| ID | AI RMF subcategory | Why it applies | GenAI Profile risk |
|---|---|---|---|
| C1 | **MEASURE 2.5**: the system is demonstrated to be valid and reliable, and limits of generalizability are documented. **MEASURE 2.3**: performance criteria are measured and demonstrated for deployment-like conditions. | Grounding is a per-output validity test run on real deployment inputs, not a one-time benchmark. | Confabulation; Information Integrity |
| C2 | **MEASURE 2.5**; **MEASURE 2.3** | Tie-out is the accounting-native validity test: a number either agrees to support or it doesn't. | Confabulation; Information Integrity |
| C3 | **MEASURE 2.10**: privacy risk of the AI system is examined and documented. | Each output is screened for personal data, and the evidence log masks what the detectors find. | Data Privacy |
| C4 | **MEASURE 2.8**: risks associated with transparency and accountability are examined and documented. **GOVERN 1.6**: mechanisms are in place to inventory AI systems. | The required `model` and `source_ref` fields tie each output to an inventoried model and its support. | Information Integrity |
| C5 | **MAP 3.5**: processes for human oversight are defined, assessed, and documented. **GOVERN 2.1**: roles, responsibilities and lines of communication are documented. **MEASURE 1.3**: assessors who aren't front-line developers take part in regular assessments. | Human review is required for every exception, with a named reviewer and a signed conclusion. | Human-AI Configuration |
| C6 | **MEASURE 2.5**; **MEASURE 2.3** | Direction is a validity test for errors that keep every number correct. | Confabulation; Information Integrity |
| Evidence log (all checks) | **MEASURE 2.1**: test sets, metrics, and tool details used during TEVV are documented. **GOVERN 1.4**: the risk management process and its outcomes are established through transparent policies, procedures and controls. | Each run records input hashes, rules hash, tool version, seed and per-record results, so another person can re-perform the run and get the same answer. | (n/a) |

**Note on this mapping:** it's the author's interpretation, written to show how each check supports an AI RMF outcome. The AI RMF is voluntary guidance, not a certification standard. Passing these checks doesn't mean a system "complies with" the AI RMF.

## Known false positive (C3)

Record R-017 quotes freight order number `482913057`. Because the SSN detector accepts unformatted nine-digit numbers, the order number is flagged. That's a deliberate trade-off:

- **Missing a real SSN** (false negative) means personal data leaks into a management report, and that can't be undone.
- **Flagging an order number** (false positive) costs a reviewer about a minute to clear.

So the detector favors recall, and C5 sends every flag to a human. If false positives get too frequent, the next step is a context rule (for example, skip numbers preceded by "order"). It should be added and tested as its own control change.
