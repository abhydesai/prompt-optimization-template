# Rules

What the library must hold. Each rule has a test with made-up data and scripted models.
`pytest-socket` fails any test that opens a network connection, and no test needs a key.

## Splits

1. Every example is in exactly one split, and no group is in two.
2. The same examples, fractions and seed give the same splits. `save_splits` refuses to
   overwrite a file.
3. A run refuses to start when the splits file is missing, lists an id the examples file
   lacks, misses one it has, or carries another file's SHA-256.
4. `extend_splits` keeps every earlier example in its split, apart from the scored test
   split's examples, which move to train and validation. Its test split holds only groups
   that were in no earlier split, and its `test_scored_by` is empty. It refuses splits
   whose test split was not scored.
5. A run refuses to start when the test split has fewer groups than `min_test_groups`.

## What the rewriting model sees

6. In a full run, strings placed only in validation and test examples (input, label,
   comment) never appear in any request to the rewriting model. Strings placed only in
   training examples do.
7. `score_on_validation` returns floats only.

## Acceptance

8. The winner is the proposal with the highest validation metric, if its gain over the
   hand-written prompt is at least `min_gain` and greater than zero. Otherwise the
   hand-written prompt is kept. An equal validation metric keeps the hand-written prompt,
   also when `min_gain` is zero. Both bounds have a tolerance of 0.000000001 for rounding
   errors: a gain no larger than that counts as none, and one that falls short of
   `min_gain` by no more than that is enough.
9. Of two proposals with the same validation metric, the earlier is the winner.
10. A proposal longer than `max_prompt_chars` is never accepted, whatever its metric, and
    its reason is `too_long`. A run refuses to start when the hand-written prompt is
    longer.
11. A proposal with no validation metric is never accepted. Its reason is `search_dropped`
    if no validation example was measured, and `not_measured` otherwise. When the
    hand-written prompt has no validation metric, no proposal is accepted, and a proposal
    that has one is `no_baseline` unless it is `too_long`.
12. `run.json` holds the rule and the budget, and exists before the first model call.
13. Decisions depend only on the validation metrics, the proposals' order and lengths, and
    the rule.

## How responses count

14. `score_example` is called only for a Succeeded response. Any other result has a null
    output and a null score.
15. A measurement's metric is the number the harness's read report gives for it, and
    equals the task's `compute` over the (label, output) pairs of the Succeeded examples.
16. Completeness is the share of examples whose response Succeeded. Malformed, Errored,
    Not returned and Not reached count against it. Below `completeness_floor`, or when
    `has_number` is false, the measurement has no metric.
17. Every score the search receives is from 0 to 1, and an example that did not count
    gets 0.
18. For each example task, `score_example` is from 0 to 1 for every readable output and
    label.
19. On its training split, the pass or fail example's mean score equals balanced accuracy
    times twice the rarer label's share.
20. Kappa has no number when the counted pairs hold one label only.

## Budget

21. For several budgets, including ones that end mid-search, the calls and dollars
    recorded for each model never pass its caps.
22. During the search the task model never spends the held-back share.
23. No call is made whose worst-case cost does not fit. A scripted model's bill never
    passes its stated worst case. The built model call's worst case is never below its
    bill at an endpoint that adds at most 100 tokens to each message and keeps to
    `max_completion_tokens`.
24. A call that times out keeps its reservation, and a late reply that settles it never
    takes the meter past its caps.
25. After a meter refuses a call, the search still returns, no further model call is
    made by it, and the outcome is `budget_spent`.
26. The test is either not started, or every test example is sent for both prompts and
    none is Not reached.
27. A winner of exactly `max_prompt_chars`, with every bill at its worst case, is tested
    within the held-back share.

## Final test

28. The test examples are measured at most once per prompt per run, and only after the
    search has returned.
29. When no rewrite is accepted, no test example is sent to the model, the splits file
    stays unmarked, and the verdict is `no_rewrite_accepted`.
30. A run refuses to start on a splits file whose test split is marked as scored. The
    mark is written before the first test call.
31. The verdict is `improved` only if the interval's lower end is above zero, and
    `worse` only if its upper end is below zero. Otherwise it is `inconclusive`. Both
    have the tolerance of rule 8 for rounding errors: an end no further than 0.000000001
    from zero counts as zero.
32. The difference and its interval are over the test examples counted for both prompts.
    The verdict is `inconclusive`, with the reason, when either test measurement has no
    metric, fewer than two groups hold an example counted for both, the metric has no
    number over the examples counted for both, or at least 2.5% of the resamples have
    none. Fewer than that count as the worst case for each end of the interval.
33. Resampling keeps a group whole and keeps each example's two results together. The
    same seed gives the same interval.
34. Two prompts with identical test results that have a metric give a difference of zero
    and `inconclusive`.
35. The proposed prompt is the validation winner whatever the verdict, and the report
    states the verdict before the prompt.

## Record

36. Every prompt text that was measured appears once in `record.json`, with its parent
    (null only for the hand-written prompt), train score, validation metric and
    completeness, cost, decision and reason.
37. The winner is one of the candidates, and `proposed_prompt.txt` holds its text.
38. A record saved and read back is equal to the original.
39. The record lists the model names set and every model version the replies returned.
40. The same inputs, seeds and scripted models give the same record.

## Measurement and structure

41. A prompt and example pair is sent to the model once per run, apart from the
    harness's retries.
42. Every metric and score is higher-is-better. `negative_mean_squared_error` is zero
    for perfect outputs and falls as the error grows.
43. `gepa` is imported only in `search_with_gepa.py`, `openai` only in
    `call_model_with_openai.py`, and `eval_harness` only in `measure_prompt.py`,
    `meter_spend.py` and `run_record.py`. Ruff's banned-import rule enforces this.
44. No module in `src/` imports from `examples/`. Ruff's banned-import rule enforces
    this.
45. The test suite passes with sockets disabled and no provider key set.
46. Every parameter `search_with_gepa` passes exists in the signature of `gepa.optimize`
    at the pinned version.
