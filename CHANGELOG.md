# Changelog

What changed in each version of the template, for someone who started from an earlier
one. Add an entry when a change is one a user of the template would notice.

A version is named by its date and is a git tag of the same name. A second version on
the same day adds a number, as in `2026-12-20.1`.

## Unreleased

Nothing yet.

## 2026-12-20.2

- The dev split is renamed validation everywhere: `SplitFractions.validation`,
  `Splits.validation`, the `validation` key of `splits.json`, `ValidationScore`, the
  `validation_metric` and `validation_completeness` fields of `record.json`, and the
  report. Files saved by an earlier version are not read until renamed: the `dev` key of
  `splits.json` to `validation`, and in each candidate of `record.json`, `dev_metric` to
  `validation_metric` and `dev_completeness` to `validation_completeness`.

## 2026-12-20.1

- The test's interval counts a resample with no metric, such as kappa's when it drew
  one label only, as the worst case for each end, in place of leaving it out. A verdict
  of `improved` or `worse` can now become `inconclusive`. With 2.5% or more of the
  resamples like this there is no interval, where before it took more than 2.5%.

## 2026-12-20

The first version.

- The Python package `prompt_optimization` and the checks it is built under: ruff, ty,
  gitleaks and pytest, in a commit hook and in CI.
- The packages the library is built on: `gepa` at 0.1.4, the evaluation harness at its
  tag `2026-12-19`, the OpenAI SDK, scikit-learn and numpy.
- Labelled examples are read from JSONL and split by group into train, dev and test. The
  splits are saved once, checked against the examples file, marked when the test split is
  scored, and extended with new examples after that.
- The settings of a run, with the acceptance rule and a budget of calls and dollars for
  each model, and their check before any model call. A meter refuses a call whose worst
  case does not fit, and holds back what the final test can cost.
- The built model call, through the OpenAI SDK to any endpoint in the OpenAI format, with
  its bill and worst case from the prices in the settings.
- Three metrics over labels and outputs: Cohen's kappa, negative mean squared error and
  the mean of a task's own score.
- The measuring of a prompt on a set of examples through the evaluation harness, with
  each prompt and example pair sent once per run.
- The acceptance rule: a rewrite is kept only for a gain on dev set before the run, and
  every other proposal gets its reason.
- The search for rewrites with GEPA, which stops when the budget refuses a call and lists
  every prompt proposed, also those it dropped.
- The comparison of two prompts on the test split: the paired difference, its interval from
  a bootstrap over groups, and the verdict.
- The record of a run, saved as JSON, and a Markdown report of it that gives the verdict
  and the test before the proposed prompt.
- `optimize_prompt`, the one entry point: it checks the settings, measures the
  hand-written prompt, searches, accepts or refuses, tests the winner once and saves the
  run to its folder.
- Three examples with made-up data that run with no network and no key: a pass or fail
  judge, a judge that scores 1 to 5, and a classification task. With
  `--env-file .env` they use the models named there.
- A code of conduct, a contributing guide, a security policy, issue forms and a pull
  request template.
