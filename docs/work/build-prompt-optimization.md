# Build the prompt optimization template

Status: in progress

## What and why

Build the first version of the template as `docs/SPEC.md` describes it: the library that
tunes one prompt against labelled examples, measured through the evaluation harness,
with GEPA as the search, the acceptance rule outside it, one final test, and three
examples that run with no key.

## Spec

The behaviour is in `docs/SPEC.md` and the two files of `docs/spec/`. The rules in
`docs/spec/rules.md` are what the build has to pass; each step below names the rules its
tests cover. Every test runs with the network blocked, with no key, and with scripted
models.

## Plan

Each step writes its tests first, then the code that passes them. Each step is one pull
request of at most about 700 changed lines, lock files not counted. A stage ends with all
checks passing, each pull request reviewed and merged.

| Step | Pull requests |
|---|---|
| 0.1 | 1 |
| 1.1 | 1 |
| 1.2 | 1 |
| 1.3 | 1 |
| 2.1 | 1 |
| 2.2 | 1 |
| 2.3 | 1 |
| 3.1 | 1 |
| 3.2 | 1 |
| 3.3 | 1 |
| 4.1 | 1 |
| 4.2 | 1 |
| 5.1 | 1 |
| 5.2 | 1 |

### Stage 0: Finish starting the project

- [x] 0.1 The Python project and the checks: `pyproject.toml` with the package
      `prompt_optimization` under `src/`, `tests/`, ruff at 90 characters with `C901`
      at 15 and the banned imports of rule 43, ty, pytest with coverage at 80% and
      sockets blocked, pytest's collection set to pass over `Test...` names that are not
      tests. `package.json` with `check`, `check:quick` and `format`; `.gitleaks.toml`;
      lefthook and the agent hooks; the CI workflow with the job `check`. The remaining
      steps of the template's start instructions, then delete them. Proof: rule 45's test passes, and
      `npm run check` and the CI job pass.

### Stage 1: The pinned packages, the data and the budget

- [x] 1.1 The pinned packages and their contracts: `gepa==0.1.4`, `eval_harness` at tag
      `2026-12-19`, the OpenAI SDK, scikit-learn, numpy. Tests: one harness read with a
      made-up system gives Succeeded, Malformed for a `WrongShape`, a retry of a
      Malformed response, and Not reached after a stop check; `gepa.optimize` with a toy
      adapter and a function as the rewriting model returns candidates and stops at its
      evaluation cap, also when the adapter gives only fallback scores. Rule 46 for the
      parameters of that search; step 3.3 tests it on `search_with_gepa.py`.
- [x] 1.2 `task_definition.py`, `load_examples.py` and `split_examples.py`, with
      `extend_splits`. Tests: a file with a missing label or a repeated id is refused,
      and a missing group becomes the id. Rules 1, 2, 3 and 4, and the mark of rule 30.
- [x] 1.3 `run_settings.py` and `meter_spend.py`: the settings, the meter with its lock
      and held-back share, the stop check, and each refusal of
      `check_settings_before_run`. Rules 5, 21, 22, 23 and 24 on the meter alone, and
      the refusal of a hand-written prompt longer than `max_prompt_chars` in rule 10.

### Stage 2: Measuring a prompt

- [x] 2.1 `call_model_with_openai.py`, and the scripted models of
      the examples. Tests: with a client answered by `httpx2.MockTransport`, the reply's
      text, bill and model version are carried through, and the worst case is not below
      the bill. Rule 23 for the built call.
- [x] 2.2 `aggregate_metrics.py`. Tests: kappa against hand-worked cases, including
      pairs with one label only; negative mean squared error; mean score. Rules 20
      and 42.
- [x] 2.3 `measure_prompt.py`: the eval built per read with `as_harness_calculation`
      and the completeness floor, the reader, the states mapped to results, the cache
      per prompt and example, `measurements.jsonl`, `measure_batch`, `measure_split`
      and `scores_for_search`. Rules 14, 15, 16, 17 and 41.

### Stage 3: The search, the rule and the test

- [x] 3.1 `accept_candidates.py`. Rules 8, 9, 10, 11 and 13.
- [x] 3.2 `compare_on_test.py`. Tests: a made-up case with a large real difference gives
      `improved`, one with a small difference and few groups gives `inconclusive`, and
      one where an example counts for only one prompt leaves it out of the difference.
      Rules 31, 32, 33 and 34.
- [x] 3.3 `Search` and its types in `swap_points.py`, and `search_with_gepa.py`: the
      adapter, the metered rewrite, the parents it observes, every parameter by name,
      merge off. Tests: the parents agree with GEPA's for the candidates it lists.
      Rules 6, 7, 25 and 46.

### Stage 4: One run

- [x] 4.1 `run_record.py` and `render_run_report.py`. Tests: the report holds the
      verdict before the prompt, both test metrics as shown with their completeness,
      the interval and the smallest gain. Rules 36, 37, 38 and 39.
- [ ] 4.2 `optimize_prompt.py`: the six steps of a run and `run.json`. Tests: full runs
      with scripted models end in each verdict, and one ends mid-search for lack of
      budget. Rules 12, 21, 26, 27, 28, 29, 30, 35 and 40.

### Stage 5: The examples and the documents

- [ ] 5.1 The three examples in `examples/`, each with made-up data, a hand-written
      prompt, scripted models and `run_example.py`. Tests: each runs end to end in a
      temporary folder. Rules 18, 19 and 44.
- [ ] 5.2 The README, `.env.example`, `CHANGELOG.md` and the first version's tag. Then
      the run by hand below.

## The run by hand, in step 5.2

It is not part of CI. What was compared is written in the pull request.

1. Run the classification example against a cheap small model through an endpoint in the
   OpenAI format, with a small budget.
2. Check that the spend in `record.json` does not pass the budget, and compare it with
   the endpoint's own bill.
3. Check that the dev and test numbers in `report.md` agree with the lines of
   `measurements.jsonl`.

## Open questions

None.

## Notes for the next session

Step 0.1 set up the project, the checks, the hooks, CI and the community files. Step 1.1
added the pinned packages and the tests of what the library relies on in them.
Step 1.2 reads the examples and makes, checks, marks and extends the splits. Step 1.3
added the settings, the meter and the types of a model call in `swap_points.py`.
Step 2.1 added the built model call and `examples/scripted_models.py`. Step 2.2 added the
metrics, and step 2.3 the measuring of a prompt through the harness.
Step 3.1 added the acceptance rule, step 3.2 the comparison on test, and step 3.3 the
search. Step 4.1 added the record of a run and its report.

- For step 4.2: `score_on_dev` always measures the whole dev split, and then gives the
  scores of the ids it was asked for.
- For step 4.2: `SearchInputs.budget_was_refused` is whether either meter's `has_refused`
  is true. `rewrite` reserves on the rewriting model's meter and gives none when refused.
  An error of the rewriting model is only in GEPA's log, so a run in which every rewrite
  failed looks like one that found nothing. The run should say so.
- For step 4.2: rules 36, 37 and 39 hold for a whole run, so its tests check them. Step
  4.1 tests the record and the report on records written by hand.
