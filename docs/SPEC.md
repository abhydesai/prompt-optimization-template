# Spec

How the whole app works. Update it in the same change that alters how the app works.

## Keeping this file short

This file stays an overview that can be read in one sitting. When a section grows past
about a page, move its detail to `docs/spec/<area>.md` and leave here a short summary with
a link to that file. A reader starts here and opens only the area files the task needs.

## What each section holds

- "What the app does": what the app is, who it is for and what it does for them.
- "How it works": the main parts of the app and how they connect, with an architecture
  diagram of the app whose file is in `docs/images/`.
- "Areas": one entry per area, with a short summary and a link to its file in
  `docs/spec/` if it has one.

## What the app does

`prompt-optimization-template` is a small Python library that tunes one prompt against
examples that people have labelled. The developer gives the hand-written prompt, a file of
labelled examples, a parser for the model's output and a score per example. The library
saves fixed train, dev and test splits, lets a search propose rewrites from the cases the
prompt gets wrong on the training split, and keeps a rewrite only under a rule set before
the run. It then scores the winner and the hand-written prompt once on the test split. It
returns a proposed prompt, a report for a person to review and a record of every
candidate. The run stays inside a budget set before it starts, and the report may say the
result is inconclusive.

A judge prompt that grades answers is one use: its labels are reviewers' verdicts, and its
score is agreement with them. Nothing in the library is specific to judges. The examples
show a pass or fail judge, a judge that scores 1 to 5, and a classification task.

The project is a template. Someone starts from it and changes it for their own use, so it
builds the least that makes the loop trustworthy, puts each part that differs between uses
behind a swap point, and lists what it leaves out and where each would attach.

## How it works

A run has six steps.

1. **Check.** The examples and the saved splits are read. The run refuses to start if the
   splits do not match the examples file, if a group of related examples sits in two
   splits, if the test split was already scored, if the test split has fewer groups than
   the settings ask for, if the hand-written prompt is longer than the longest prompt the
   run accepts, if the run folder holds a record, or if the budget cannot cover the
   held-back test share and one dev measurement of the hand-written prompt. The settings,
   the rule and the budget are written to `run.json` before any model call.
2. **Baseline.** The hand-written prompt is measured on dev.
3. **Search.** GEPA proposes rewrites. Its rewriting model reads records built from
   training examples only. GEPA chooses which candidate to rewrite next by dev scores,
   which it receives as numbers; it never holds a dev or test example.
4. **Accept.** The template's rule compares every proposal with a dev metric with the
   hand-written prompt. A proposal longer than the longest prompt set before the run is
   dropped. The proposal with the highest dev metric wins if it beats the hand-written
   prompt by at least the smallest gain set before the run and by more than zero. Of two
   proposals with the same metric the earlier one is kept, and a tie with the hand-written
   prompt keeps the hand-written prompt. If the hand-written prompt has no dev metric, no
   proposal is accepted.
5. **Test.** If a rewrite was accepted, the splits file marks its test split as scored,
   and the winner and the hand-written prompt are measured once on the test split. The
   verdict comes from a paired bootstrap interval of the difference: improved, worse or
   inconclusive. If no rewrite was accepted, the test split is not scored.
6. **Save.** The record of every candidate, the proposed prompt, the two test reads and a
   Markdown report are written to the run folder.

Every measurement goes through the evaluation harness (`eval_harness`). A prompt measured
on a set of examples is one harness read: one case per example, the label held on the case
and kept from the model, one run, one response, and the task's metric as the eval's
metric. The harness reader runs the task's parser. Each prompt is sent with each example
once per run; a second request for the same pair returns the saved result.

Responses count by the harness's measurement rules. Only an example whose reply was read
counts toward a metric. An unreadable reply (Malformed), an error (Errored), a time-out
(Not returned) and an example the budget kept from being sent (Not reached) are left out
of the number and count against completeness, the share of the examples that count. Below
the completeness floor set before the run, the measurement has no number: a rewrite is
not accepted, and the test verdict is inconclusive. The dev and test metrics are the
numbers the harness reports. The two prompts are compared on test over the examples that
count for both.

GEPA needs a score for every example. Each example's score runs from 0 to 1, and GEPA
gets 0 for an example that does not count.

Each model has a meter for calls and dollars. A call is made only if one more call and its
worst-case cost fit under the caps. Before the search, the task model's meter holds back
what testing the hand-written prompt and a winner of the longest accepted length costs.
The template's meter is the authority; GEPA's own caps are set as well.

Every score and metric is higher-is-better. A lower-is-better measure is negated: the
1 to 5 judge uses negative mean squared error, and the report shows mean squared error.

![One run: the steps, the harness, GEPA and the two models](images/architecture.svg)

## What is built

The parts are built in the steps of `docs/work/build-prompt-optimization.md`, where a tick
marks a finished step.

| Part | Module |
|---|---|
| What the developer supplies: an example, the task, the metric | `task_definition.py` |
| Labelled examples read from JSONL | `load_examples.py` |
| Splits by group, saved once, checked on every run, marked when tested, extended with new examples | `split_examples.py` |
| Settings, the acceptance rule, the budget, and their check before any call | `run_settings.py` |
| A meter per model, and the harness stop check built on it | `meter_spend.py` |
| The types of the swap points | `swap_points.py` |
| The built model call, through the OpenAI SDK | `call_model_with_openai.py` |
| One prompt measured on a set of examples through the harness | `measure_prompt.py` |
| Cohen's kappa, negative mean squared error and mean score | `aggregate_metrics.py` |
| The built search: a GEPA adapter and one call to `gepa.optimize` | `search_with_gepa.py` |
| The acceptance rule | `accept_candidates.py` |
| The paired difference on test, its interval and the verdict | `compare_on_test.py` |
| The record, saved as JSON and read back | `run_record.py` |
| The record as a Markdown report | `render_run_report.py` |
| The one entry point, `optimize_prompt` | `optimize_prompt.py` |
| Three examples with scripted models, run with no network and no key | `examples/` |

## Not built, and where each attaches

| Feature | Where it attaches |
|---|---|
| Few-shot examples tuned with the prompt | More named texts in the candidate in `search_with_gepa.py`, carried by `ModelRequest` |
| Several prompts of a pipeline tuned together | More named texts in the candidate, and a `ModelCall` that runs the pipeline |
| Training model weights; tuning while the system is in use | Outside the template |
| Putting the tuned prompt into use | The developer's release step, after review; it reads `proposed_prompt.txt` |
| A screen for labelling examples | Upstream; the labels arrive as the file `load_examples` reads |
| A dashboard of runs | `record.json` and `measurements.jsonl`, read by any tool |
| DSPy, MLflow and vendor optimizers | A new implementation of `Search` |
| litellm or a provider's own SDK | A new implementation of `ModelCall` |
| Calls in parallel | The harness's `collect_responses`; `Meter` would then need a lock |
| Continuing a stopped run | `PromptMeasurer`, which could load `measurements.jsonl` |
| Several runs per example, for a model that varies | The eval built in `measure_prompt.py` and the measurement's key |
| A second metric that must not get worse | `TaskDefinition` and `accept_candidates.py` |
| Stratified splits | `split_examples_by_group` |
| Another interval method | `compare_on_test.py` |
| A wait between retries, rate limits | A new `ModelCall` |
| Command-line options and settings files | Each example's `run_example.py` |

## At scale: what breaks first, and where the fix attaches

| What breaks | What grows | The fix | Where it attaches |
|---|---|---|---|
| A run takes as long as all its calls added together | Examples, candidates, the time of each call | Calls in parallel | The harness's `collect_responses`, and a lock in `Meter` |
| A stopped run is lost | The time and cost of a run | Continuing from `measurements.jsonl` | `PromptMeasurer` |
| New test examples are needed for each tested run | Runs on one dataset | Labelling more examples, added with `extend_splits` | The developer's data |
| The record outgrows one JSON file | Candidates and examples | Writing candidates line by line, as measurements are | `run_record.py` |

## Areas

- Interfaces: the types, the functions, the swap points and the files a run writes.
  `docs/spec/interfaces.md`.
- Rules: what the library must hold, each with the test that checks it.
  `docs/spec/rules.md`.
