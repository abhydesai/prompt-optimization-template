# Decisions

A dated log of decisions about this repo: what was chosen, and what was turned down or not
built.

## Keeping this log

- Add an entry when the user decides for or against something that someone might later
  question or redo, for example a feature that was considered and not built. Leave out
  routine implementation detail.
- Add new entries at the end. Don't edit old entries. To reverse a decision, add a new
  entry that names the one it replaces.
- Before proposing a new approach or feature, search this file for an earlier decision on
  it.
- When this file gets long, move the older entries to `docs/decisions/` and link to them
  from here.

## Entry format

```markdown
### YYYY-MM-DD: the decision in one sentence

- Why: the reason, in a sentence or two.
- Rejected or not built: what was turned down, and why.
```

## Log

### 2026-12-19: the template is its own repo and installs the evaluation harness by its tag

- Why: the harness is about measurement. A tuning run is a workflow made of many
  measurements, with its own dependencies.
- Rejected or not built: the tuning loop as a part of `eval-harness-template`.

### 2026-12-19: the repo is named `prompt-optimization-template`

- Why: "prompt optimization" is the term DSPy, MLflow and GEPA use.
- Rejected or not built: `prompt-tuning-template`, since prompt tuning also names a
  method that trains soft prompt weights; `judge-optimization-template`, which fits
  judges only.

### 2026-12-19: the template tunes any prompt scored against labels, with three examples

- Why: the loop is the same for a judge and for a classifier; only the parser and the
  score differ, and both are swap points. Three examples show it: a pass or fail judge
  with reviewers' comments on kappa, a 1 to 5 judge on mean squared error, and a
  classification task.
- Rejected or not built: a core that assumes a judge; judge examples only.

### 2026-12-19: GEPA, pinned to one version, proposes the rewrites, behind a swap point

- Why: it is a maintained search, built into DSPy and MLflow, and needs no other package
  when models are passed as functions. It is pinned because it broke a parameter between
  patch releases.
- Rejected or not built: a rewrite loop of the template's own, and both searches. A
  simple loop can replace GEPA behind the swap point.

### 2026-12-19: the comparison of two prompts on kappa or mean squared error is built here

- Why: the harness's comparison is for pass or fail scores. A difference in kappa or
  mean squared error, with groups of related examples, is this template's need.
- Rejected or not built: adding that comparison to the harness.

### 2026-12-19: GEPA chooses candidates on dev scores and never holds a dev example

- Why: the rewriting model then never sees dev under any search, each prompt is measured
  once on each example, and the test split guards the final claim.
- Rejected or not built: dev examples held in GEPA's adapter with a check on what reaches
  the rewriting model; GEPA choosing on training scores, with every proposal measured on
  dev again for the rule.

### 2026-12-19: a failure counts in a dev or test metric as the worst readable answer for its label

- Why: a prompt that fails on hard cases is counted down for it, and the failed output is
  still never parsed or scored; its score in the record is null.
- Rejected or not built: withholding the metric on any failure, which lets one bad reply
  stop a run; computing the metric over readable replies above a floor, which rewards a
  prompt for failing.

### 2026-12-19: a run on a splits file whose test split was scored is refused

- Why: testing the winner of several runs on one test split is choosing on the test, and
  the final claim then overstates the gain. Trying again means new test examples or new
  splits from a larger file.
- Rejected or not built: allowing it and showing in the report how often the test split
  was scored.

### 2026-12-19: the rule accepts a rewrite after the search, in the order found, against the current prompt

- Why: the rule is set before the run and sits outside the search, so it holds for any
  search. A tie keeps the current prompt, also when the smallest gain is zero.
- Rejected or not built: GEPA's own acceptance criterion as the rule; taking the best dev
  candidate over the hand-written prompt, which picks the largest of many noisy numbers.

### 2026-12-19: models are called through the OpenAI SDK, with prices in the settings

- Why: the other templates of the set call models this way, to any endpoint in the OpenAI
  format.
- Rejected or not built: litellm and its price table, a larger dependency than one call
  needs.

### 2026-12-19: the template's meter is the authority on spend, and reserves the worst case before each call

- Why: GEPA caps no spend of the task model, and a cap checked after a call can be passed
  by that call. The test's share is held back before the search.
- Rejected or not built: relying on GEPA's caps alone; raising into GEPA when the budget
  ends, whose handling is undocumented.

### 2026-12-19: the test split is not scored when no rewrite is accepted

- Why: a test that compares nothing spends the held-back budget and uses up the test
  split.
- Rejected or not built: scoring the hand-written prompt alone on test.

### 2026-12-19: the dev winner is proposed whatever the test verdict, with the verdict first in the report

- Why: the result is a proposal for a person to review.
- Rejected or not built: falling back to the hand-written prompt unless the test says
  improved.

### 2026-12-19: the test verdict compares a group bootstrap interval of the difference with zero

- Why: the smallest gain is a rule for dev; the test asks whether the difference is real.
  One method covers kappa, mean squared error and accuracy, and keeps related examples
  together. The report shows the point difference beside the smallest gain.
- Rejected or not built: comparing the interval or the point difference with the
  smallest gain; McNemar's test, which is for pass or fail scores and gives no interval.

### 2026-12-19: retries default to 0

- Why: the harness retries a Malformed response, so a retry can turn an unreadable
  output into a readable one and hide a prompt that fails often.
- Rejected or not built: a default of one or more retries.

### 2026-12-19: splitting is a function run before the first run, with no command-line interface

- Why: the splits are made once and saved, and `save_splits` refuses to overwrite them.
  Each example's script calls it when the file is absent.
- Rejected or not built: separate `split` and `tune` commands with settings files.

### 2026-12-19: responses count by the evaluation harness's measurement rules

- Replaces "a failure counts in a dev or test metric as the worst readable answer for its
  label".
- Why: the template measures through the harness, so its numbers should be the ones a
  harness read gives. Only an example whose reply was read counts; an unreadable reply, an
  error, a time-out and an unsent example are left out and count against completeness,
  held against a floor set before the run. Below the floor, or where kappa has no number
  because the counted labels are all one, the measurement has no number.
- Rejected or not built: the worst readable answer per label, which every task had to
  define and which made the template's numbers differ from a harness read.

### 2026-12-19: after a tested run, new examples extend the splits

- Replaces the way forward in "a run on a splits file whose test split was scored is
  refused"; the refusal stands.
- Why: splitting a larger file again can put examples the prompt was tuned on into the
  new test split. `extend_splits` keeps every earlier example in its place, moves the old
  test examples to train and dev, and makes the new test split from new groups only.
- Rejected or not built: splitting a larger file again; dropping the refusal and showing
  how often the test split was scored.

### 2026-12-19: the best dev rewrite wins if it beats the hand-written prompt by the smallest gain

- Replaces "the rule accepts a rewrite after the search, in the order found, against the
  current prompt".
- Why: the change a team takes is replacing the hand-written prompt, so the smallest gain
  is charged against it. The order in which the search finds rewrites says nothing about
  them. The one test on held-out examples checks a gain that the highest of many dev
  numbers overstates.
- Rejected or not built: replaying the rewrites in the order found, each against the last
  one accepted.

### 2026-12-19: the longest prompt the run accepts is set before the run

- Why: the test's share of the budget is held back before the search, when the winner's
  length is not known. Holding back enough for a winner of the longest accepted length
  keeps the promise of a final test. A longer proposal is dropped as too long.
- Rejected or not built: no cap, with a run that may end untested.

### 2026-12-19: a run refuses to start when the test split has fewer groups than the settings ask for

- Why: as in the harness, a comparison sets a minimum count, and with fewer than two
  groups there is no interval. Refusing before the run keeps the test split from being
  used up on a verdict that cannot be given.
- Rejected or not built: running and reporting inconclusive.

### 2026-12-19: each example's score for the search is from 0 to 1, and 0 when it does not count

- Why: GEPA needs one score for every example, and a fixed range gives that fallback the
  same meaning in every task. The score steers the search only; acceptance and the test
  use the metric.
- Rejected or not built: a fallback score defined by each task.

### 2026-12-19: the pass or fail example weights its score per example by label

- Why: with one label much more common, a plain score lets the search favour rewrites
  that give the common label to everything, whose kappa is low. Weighted by label, the
  mean score follows balanced accuracy. The core is unchanged; each task chooses its own
  score.
- Rejected or not built: a plain score of 1 for each right answer.

### 2026-12-19: add the community files from agent-repo-template 2026-12-13

- Why: the repo is public, and GitHub's Community standards checklist looks for a code of
  conduct, a contributing guide, a security policy, issue templates and a pull request
  template. All five were added, as in the other templates of the set, with the limit of
  about 700 changed lines per pull request.
- Rejected or not built: none was declined.

### 2026-12-19: a module that may import a banned package marks the import line

- Why: ruff lifts its banned-import rule for a whole file at once, so a file allowed to
  import the harness could then import GEPA too. A `# noqa: TID251` on the line allows
  one import only.
- Rejected or not built: ruff's `per-file-ignores` for the modules in `src/`. It is used
  for `tests/`, where the pinned packages are tested directly.


### 2026-12-20: a resample with no metric counts as the worst case for each end

- Why: leaving such resamples out takes the interval's ends from the others, which moves
  both ends towards the middle. With 200 resamples of 10,000 that have no number, 100
  with a difference of zero and 9,700 with a positive one, the lower end was positive
  and the verdict `improved`, though the 200 could hold differences of zero or below.
  Counted as below every difference for the lower end and above every one for the upper
  end, they put the lower end at zero, and the verdict is `inconclusive`. Once they fill
  a tail, 2.5% of the resamples, that end is not known and there is no interval.
- Rejected or not built: leaving them out below a threshold, as built in version
  2026-12-20.


### 2026-12-20: the split for choosing a rewrite is called validation, not dev

- Why: "validation" is the name most machine learning writing and libraries use for this
  split, GEPA's included, so a reader recognizes it without a definition.
- Rejected or not built: "valid", which reads as the adjective; reading a `splits.json`
  saved with the old key `dev`.
