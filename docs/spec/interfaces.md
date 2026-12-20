# Interfaces

The types, the functions, the swap points and the files a run writes. The library is the
package `prompt_optimization`, under `src/`. The three examples are in `examples/`, and
nothing in `src/` imports from them.

## Files

| File | What it holds |
|---|---|
| `task_definition.py` | `Example`, `Unreadable`, `ExampleResult`, `Measurement`, `MetricDefinition`, `TaskDefinition`, the built feedback function |
| `load_examples.py` | Labelled examples read from JSONL, and the file's SHA-256 |
| `split_examples.py` | Splits made by group, saved, read back and checked; the mark that a test split was scored; new examples added to tested splits |
| `run_settings.py` | Model settings, the acceptance rule, the budget, and their check before any model call |
| `meter_spend.py` | `Meter`, and the harness stop check built on it |
| `swap_points.py` | `ModelCall` with its request and reply, `ModelCalls`, and `Search` |
| `call_model_with_openai.py` | The built `ModelCall`. The only module that imports `openai` |
| `measure_prompt.py` | `PromptMeasurer`: one prompt measured on a set of examples through the harness, with the task's metric wrapped as the eval's calculation |
| `aggregate_metrics.py` | Cohen's kappa, negative mean squared error and mean score, as plain functions over pairs |
| `search_with_gepa.py` | The built `Search`: a GEPA adapter and one call to `gepa.optimize`. The only module that imports `gepa` |
| `accept_candidates.py` | The acceptance rule, a pure function over validation metrics |
| `compare_on_test.py` | The paired difference on test, its interval and the verdict |
| `run_record.py` | The record's types, saved as JSON and read back |
| `render_run_report.py` | The record as a Markdown report |
| `optimize_prompt.py` | The one entry point, `optimize_prompt` |

## What the developer supplies

The examples file is JSONL, one example per line:

| Field | Required | What it is |
|---|---|---|
| `id` | yes | Unique in the file |
| `input` | yes | A JSON object, rendered into the request by the task |
| `label` | yes | Any JSON value: a verdict, a score, a class |
| `group` | no | Examples that share a group stay in one split. The id when absent |
| `label_comment` | no | The labeller's comment, shown to the rewriting model for training examples |

```python
JsonValue = None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]

@dataclass(frozen=True)
class Example:
    id: str
    group: str
    input: Mapping[str, JsonValue]
    label: JsonValue
    label_comment: str | None

@dataclass(frozen=True)
class Unreadable:
    reason: str

@dataclass(frozen=True)
class ExampleResult:
    example_id: str
    state: str                       # the harness's response state, such as "Malformed"
    raw_output: str | None
    output: JsonValue | None         # set only when the state is Succeeded
    score: float | None              # set only when the state is Succeeded
    usd: float

@dataclass(frozen=True)
class Measurement:
    prompt_id: str
    results: tuple[ExampleResult, ...]   # one per example, Not reached included

Pairs = Sequence[tuple[JsonValue, JsonValue]]          # (label, output), counted examples only

@dataclass(frozen=True)
class MetricDefinition:
    name: str
    compute: Callable[[Pairs], float]                    # higher is better
    has_number: Callable[[Pairs], bool] = lambda pairs: True
    shown_as: Callable[[float], float] = lambda value: value   # for the report

@dataclass(frozen=True)
class TaskDefinition:                                                  # SWAP POINT
    name: str
    render_input: Callable[[Mapping[str, JsonValue]], str]
    parse_output: Callable[[str], JsonValue | Unreadable]
    score_example: Callable[[JsonValue, JsonValue], float]   # (output, label); from 0 to 1
    metric: MetricDefinition
    write_feedback: Callable[[Example, ExampleResult], str]

def feedback_from_label_and_comment(example: Example, result: ExampleResult) -> str
def load_examples(path: Path) -> tuple[Example, ...]    # refuses a missing field or a repeated id
def sha256_of_file(path: Path) -> str
```

`score_example` steers the search only; acceptance and the test use `metric`. The 1 to 5
judge's metric is negative mean squared error, with `shown_as` turning it back into mean
squared error for the report; its `score_example` is 1 less the squared error over 16.
`has_number` is false where the metric has no number: kappa has none when the counted
pairs have one label only, as in the harness's judge example.

## Splits

```python
@dataclass(frozen=True)
class SplitFractions:
    train: float
    validation: float
    test: float

@dataclass(frozen=True)
class Splits:
    train: tuple[str, ...]
    validation: tuple[str, ...]
    test: tuple[str, ...]
    examples_sha256: str
    seed: int
    test_scored_by: str | None      # the run id that scored the test split

def split_examples_by_group(examples: Sequence[Example], fractions: SplitFractions,
                            seed: int, examples_sha256: str) -> Splits
def save_splits(splits: Splits, path: Path) -> None             # refuses to overwrite
def load_splits(path: Path, examples: Sequence[Example], examples_sha256: str) -> Splits
def read_splits(path: Path) -> Splits      # with no check, for extend_splits
def mark_test_split_scored(splits_path: Path, run_id: str) -> None     # only one run can
def extend_splits(splits: Splits, examples: Sequence[Example], fractions: SplitFractions,
                  seed: int, examples_sha256: str) -> Splits
```

`load_splits` refuses a file that lists an id the examples file lacks, misses one it
has, puts one group in two splits, or carries another file's SHA-256. Splitting is a
function the developer calls once before the first run; each example's `run_example.py`
calls it when the splits file does not exist.

`extend_splits` is the way forward after a tested run, when new examples are labelled.
It takes the tested splits, read with `read_splits`, and the examples file that now holds
the new examples. The earlier examples must keep their group: the splits hold ids, so a
changed group is not noticed.

- Every earlier example keeps its place. The scored test split's examples move to train
  and validation, in the fractions' proportion, by group.
- The new test split holds only groups that were in no earlier split. A new example of an
  earlier group joins that group's split. New groups are shared out towards the
  fractions of the whole file, so when few groups are new, the test split takes them.
- It refuses splits whose test split was not scored, and leaves `test_scored_by` empty.
  The developer saves the result under a new path.

## Settings, models and budget

```python
@dataclass(frozen=True)
class ModelSettings:
    name: str
    temperature: float
    max_output_tokens: int
    usd_per_million_input_tokens: float
    usd_per_million_output_tokens: float

@dataclass(frozen=True)
class ModelRequest:
    instruction: str | None          # the system message; none for a rewrite request
    input_text: str

@dataclass(frozen=True)
class ModelReply:
    text: str
    usd: float
    model_version: str               # the model name the endpoint returned

class ModelCall(Protocol):                                                # SWAP POINT
    # never below the bill, and not lower for a text of as many characters and bytes or more
    def worst_case_usd(self, request: ModelRequest) -> float: ...
    def __call__(self, request: ModelRequest) -> ModelReply: ...

def openai_model_call(settings: ModelSettings, client: openai.OpenAI | None = None) -> ModelCall

@dataclass(frozen=True)
class ModelCalls:
    task: ModelCall
    rewrite: ModelCall

@dataclass(frozen=True)
class ModelBudget:
    calls: int
    usd: float

@dataclass(frozen=True)
class Budget:
    task_model: ModelBudget
    rewrite_model: ModelBudget

@dataclass(frozen=True)
class AcceptanceRule:
    min_gain: float                  # in the metric's units, zero or more

@dataclass(frozen=True)
class RunSettings:
    task_model: ModelSettings
    rewrite_model: ModelSettings
    rule: AcceptanceRule
    budget: Budget
    call_time_out_seconds: float     # for the task model; the rewriting one sets its own
    completeness_floor: float        # from 0 to 1: the share of examples that must count
    min_test_groups: int             # 2 or more
    max_prompt_chars: int            # the longest prompt the run accepts
    retries: int = 0
    seed: int = 0                    # zero or more

class SettingsError(Exception): ...

def check_settings_before_run(settings: RunSettings, splits: Splits,
                              examples: Sequence[Example], hand_written_prompt: str,
                              task: TaskDefinition, models: ModelCalls, run_dir: Path) -> None
def held_back_for_test(settings: RunSettings, splits: Splits, examples: Sequence[Example],
                       hand_written_prompt: str, task: TaskDefinition,
                       models: ModelCalls) -> ModelBudget
def exact_usd(usd: float) -> Fraction    # the amount as written, for exact sums
```

Of the refusals in step 1 of a run in `docs/SPEC.md`, `load_splits` makes the ones about
splits that do not match the examples file or hold a group twice. It raises `ValueError`.
`check_settings_before_run` makes the others, and refuses a setting out of its range. It
raises `SettingsError`.

**The built model call.** `openai_model_call` sends a chat completion through the OpenAI
SDK to any endpoint in the OpenAI format. The SDK reads `OPENAI_BASE_URL` and
`OPENAI_API_KEY` from the environment; the examples load them from `.env` with
`uv run --env-file .env`. The bill is the reply's input and output tokens at the prices
in `ModelSettings`. The worst case is the request's UTF-8 bytes plus a fixed overhead per
message, as input tokens, and `max_output_tokens`, as output tokens, at the same prices:
a token is at least one byte. This holds for an endpoint that adds at most
100 tokens of its own to each message and keeps to `max_completion_tokens`. One that bills
a long hidden instruction, or that knows only the older `max_tokens`, needs another
`ModelCall`. A reply with no token counts is billed at the worst case.
The SDK's own retries are off, since the meter would not see them. A test passes a client whose `http_client` answers from
`httpx2.MockTransport`.

**The meter.**

```python
class Meter:
    def __init__(self, cap: ModelBudget, held_back: ModelBudget = ModelBudget(0, 0.0)) -> None
    def can_cover(self, worst_case_usd: float) -> bool  # reserves nothing
    def reserve(self, worst_case_usd: float) -> bool   # false, and nothing reserved, if it does not fit
    def has_refused(self) -> bool      # from the first call that was found not to fit
    def settle(self, worst_case_usd: float, usd: float) -> None
    def release_held_back(self) -> None
    def spent(self) -> ModelBudget

def stop_when_budget_cannot_cover(meter: Meter,
                                  next_worst_case_usd: Callable[[], float]) -> StopCheck
```

- `reserve` counts one call and its worst case against the cap less the held-back share.
  `settle` replaces the worst case with the bill when the reply arrives.
- Dollars are added up exactly, so a rounding error does not refuse the last call of a
  test.
- The stop check asks for the worst case of the next call each time, since it differs
  from example to example. With one number for the whole read, its largest, a test whose
  last examples are small would stop before its end.
- A call that times out keeps its reservation. Its thread may still finish and settle,
  so the meter holds a lock.
- The task model's held-back share is the worst case of measuring the hand-written
  prompt and a prompt of `max_prompt_chars` on every test example,
  `2 × test examples × (1 + retries)` calls. `held_back_for_test` works it out from the
  test split; the developer does not set it. The longest prompt is taken at four bytes a
  character, the most UTF-8 uses. This holds for every winner because a model call's
  worst case grows with the characters and bytes of the text. A model billed in another
  unit, such as words, states its worst case from the characters.
- The budget must also cover one validation measurement of the hand-written prompt, with
  its retries.
- The rewriting model has no held-back share.

## Measurement

```python
@dataclass(frozen=True)
class SplitMeasurement:
    measurement: Measurement
    metric: float | None             # the harness's number; none unless Evaluable
    completeness: float
    outcome: str                     # the harness's outcome, such as "Ineligible"
    read: ReadReport

def prompt_id_of(prompt: str) -> str     # first 12 hex characters of the text's SHA-256

class PromptMeasurer:
    def __init__(self, task: TaskDefinition, examples_by_id: Mapping[str, Example],
                 model_call: ModelCall, meter: Meter, time_out_seconds: float,
                 retries: int, completeness_floor: float, measurements_path: Path) -> None
    def measure_batch(self, prompt: str, example_ids: Sequence[str]) -> Measurement
    def measure_split(self, prompt: str, split: Literal["validation", "test"],
                      example_ids: Sequence[str]) -> SplitMeasurement

def scores_for_search(measurement: Measurement, example_ids: Sequence[str]) -> tuple[float, ...]
def as_harness_calculation(metric: MetricDefinition) -> Calculate
```

Both methods measure through one harness read:

- An `Eval` with one `Case` per example (the label as `expected`), one run, one response
  named `output`, and one metric: the task's metric as a calculation over the Complete
  observations, with `completeness_floor` as its floor. `has_number` is a criterion of
  the metric's bar, so a metric without a number is Not qualified. The harness holds
  criteria on a bar only; this one's target is met by every number.
- The response's reader calls `task.parse_output` on the reply's text: `Here` with the
  parsed value as plain JSON, or `WrongShape` with the reason, which the harness makes
  Malformed.
- The system under test renders the example's input, reserves the worst case on the
  meter, calls the model and settles. It keeps each reply's text and bill by case id,
  since the harness keeps a value only for a Succeeded response.
- The stop check is `stop_when_budget_cannot_cover`, so a case the budget cannot cover is
  Not reached. The worst case it asks for is that of the attempt that would come next: a
  retry of the current example if its reply was not read, and the next example otherwise.
- An error raised by the task's own functions, a score outside 0 to 1 and a metric that
  gives a number that is not finite end the run. They are defects of the task.

Responses count by the harness's measurement rules. A Succeeded response counts, with
`score_example(output, label)`. Malformed, Errored, Not returned and Not reached are left
out of the number and count against completeness. The metric's number is the harness's,
and is none when the outcome is not Evaluable.

- `measure_batch` is for training batches. It sends only the pairs not already measured
  in this run and returns results; its metric is not used.
- `measure_split` is for validation and test. The first call for a prompt and a split
  sends every example in one read; a later call returns the saved `SplitMeasurement`. It
  refuses ids of which some were measured before for that prompt in another call.
- `scores_for_search` gives each example its score, and 0 to one that did not count.

An example's cost adds up its attempts. One that brought no bill when its result is made
stands at its worst case, also when a late reply then settles it on the meter, so the
examples' costs can add up to more than the meter's spend.

One line per result is appended to `measurements.jsonl` at the end of each read.

```python
def cohen_kappa(pairs: Pairs) -> float
def kappa_has_number(pairs: Pairs) -> bool           # both labels among the pairs
def negative_mean_squared_error(pairs: Pairs) -> float
def mean_score_with(score_example: Callable[[JsonValue, JsonValue], float]) -> Callable[[Pairs], float]
```

`cohen_kappa` calls scikit-learn's `cohen_kappa_score`. These functions are in
`aggregate_metrics.py` and import nothing from the harness; `as_harness_calculation`, in
`measure_prompt.py`, wraps a `MetricDefinition` for the eval.

## Search

```python
@dataclass(frozen=True)
class SearchInputs:
    hand_written_prompt: str
    task: TaskDefinition
    train: tuple[Example, ...]
    validation_ids: tuple[str, ...]
    measure_on_train: Callable[[str, Sequence[str]], Measurement]   # measure_batch, for training ids only
    score_on_validation: Callable[[str, Sequence[str]], tuple[float, ...]] # from measure_split
    rewrite: Callable[[str], str | None] # metered by the entry point; none when refused
    budget_was_refused: Callable[[], bool]   # true once either meter has refused a call
    max_example_evaluations: int
    seed: int
    work_dir: Path

@dataclass(frozen=True)
class Proposal:
    prompt: str
    parent_prompt: str
    order: int                           # from 1

@dataclass(frozen=True)
class SearchOutcome:
    proposals: tuple[Proposal, ...]
    how_it_ended: Literal["search_completed", "budget_spent"]

class Search(Protocol):                                                   # SWAP POINT
    def __call__(self, inputs: SearchInputs) -> SearchOutcome: ...

def search_with_gepa(inputs: SearchInputs) -> SearchOutcome
```

The search never holds a validation or test example: it has validation ids, and
`score_on_validation` returns floats only. A proposal the search wants the rule to
consider is scored on all of `validation_ids`.

**The GEPA adapter.**

- The candidate has one named text, `instruction`. The train and validation sets passed
  to `gepa.optimize` are example ids.
- `evaluate` measures a batch of training ids through `measure_on_train`, or gets
  validation scores through `score_on_validation`, and returns one score per id.
- `make_reflective_dataset` gives records built from training results only: the rendered
  input, the raw output, and `task.write_feedback`. An error raised by the task's own
  functions ends the run.
- The rewriting model is passed as a function that calls `rewrite`. Once a meter has
  refused a call, the adapter makes no further call for the rest of GEPA's iteration: a
  rewrite is empty and every score is 0. A stop callback then ends the search. Nothing
  about the budget is raised into GEPA. The refusal is held for the whole search, since a
  smaller call could still fit after a larger one was refused.
- A blank rewrite, such as an empty reply gives, scores 0 on every example. It is not
  measured and is not a proposal.
- An error of the rewriting model is not raised either. GEPA asks once more, then gives
  up that iteration and goes on, and the error is in its log.
- Every parameter of `gepa.optimize` the adapter passes is passed by name. Merge is off,
  so each candidate has one parent. GEPA's own cap on evaluations is set from the budget.
  GEPA checks it between iterations, so the last one can pass it; the meters cannot be
  passed. With a cap on calls that covers no more than the test and one validation
  measurement, and dollars to spare, the search ends as `search_completed` before it asks
  for a rewrite.
- GEPA's result lists only the candidates it kept. The adapter records every proposal
  as it sees it, with its parent: the prompt whose training results were last turned
  into records for the rewriting model. A prompt proposed twice is recorded once, and the
  hand-written prompt is not a proposal.
- GEPA gets no `run_dir`, with which it would carry on from a state it finds there. Its
  log goes to `gepa_log.txt` in `work_dir`.

## Acceptance, test, record, entry point

```python
WhyNoMetric = Literal["search_dropped", "not_measured"]
ReasonCode = WhyNoMetric | Literal["hand_written", "accepted", "gain_below_minimum",
                                   "below_winner", "too_long", "no_baseline"]

@dataclass(frozen=True)
class ValidationScore:
    prompt_id: str
    prompt_chars: int
    metric: float | None
    why_no_metric: WhyNoMetric | None

@dataclass(frozen=True)
class Decision:
    prompt_id: str
    kept: bool
    reason: ReasonCode
    compared_with: str | None            # the hand-written prompt's id; none for itself
    gain: float | None                   # over the hand-written prompt

def accept_candidates(hand_written: ValidationScore,
                      proposals: Sequence[ValidationScore], rule: AcceptanceRule,
                      max_prompt_chars: int) -> tuple[Decision, ...]
def winner_of(decisions: Sequence[Decision]) -> str
```

`accept_candidates` gives each proposal one reason, in this order:

| Reason | When |
|---|---|
| `too_long` | The proposal is longer than `max_prompt_chars`, whatever its metric |
| `search_dropped` | No validation example of it was measured |
| `not_measured` | Its validation measurement has no number |
| `no_baseline` | The hand-written prompt's validation measurement has no number |
| `gain_below_minimum` | Its gain is below `min_gain`, or not above zero |
| `below_winner` | It passes the gain, and another proposal has a higher metric, or the same metric and came earlier |
| `accepted` | The winner |

The hand-written prompt's decision is `hand_written`, kept when no proposal is accepted.
A rounding error does not decide: a gain of 0.1 from 0.6 to 0.7 is enough for a `min_gain`
of 0.1, though in floats it falls just below. Gains are compared with a tolerance of
0.000000001, which suits metrics below about a million. Proposals are ranked by the metric
itself.

```python
Verdict = Literal["improved", "worse", "inconclusive", "no_rewrite_accepted"]

@dataclass(frozen=True)
class TestComparison:
    hand_written_metric: float | None    # the harness's number, over its counted examples
    winner_metric: float | None
    hand_written_completeness: float | None     # none when no test was run
    winner_completeness: float | None
    difference: float | None             # winner minus hand-written, over examples counted for both
    interval_low: float | None
    interval_high: float | None
    examples: int                        # counted for both
    groups: int                          # holding an example counted for both
    hand_written_not_counted: int
    winner_not_counted: int
    verdict: Verdict
    reason: str

def compare_on_test(hand_written: SplitMeasurement, winner: SplitMeasurement,
                    test: Sequence[Example], task: TaskDefinition,
                    seed: int) -> TestComparison
def no_test_was_run() -> TestComparison   # of a run that accepted no rewrite
```

The two metrics are the harness's numbers, each over its own counted examples. The
difference and its interval are over the examples counted for both, so the difference
can differ from the two metrics' difference. The verdict is `inconclusive`, with the
reason, in the cases that rule 32 lists. The difference is still given when only one
group holds an example counted for both.

`compare_on_test` resamples whole groups with numpy, 10,000 times, and takes the 2.5th
and 97.5th percentiles of the difference in the metric. Each example's two results stay
together. The level and the count are constants.

The verdict reads an end of the interval within 0.000000001 of zero as zero, the
tolerance that gains have on validation.

A resample can lack a number: kappa has none when the resample drew one label only. Such
a resample counts as below every difference for the lower end and above every one for
the upper end, since it could hide either end. With at least 2.5% of the resamples like
this there is no interval, and the verdict is `inconclusive` with that reason.

```python
@dataclass(frozen=True)
class CandidateRecord:
    prompt_id: str
    prompt: str
    parent_id: str | None
    order: int
    train_examples_measured: int
    train_mean_score: float | None
    validation_metric: float | None
    validation_completeness: float | None
    task_calls: int
    task_usd: float
    rewrite_usd: float
    decision: Decision
    is_winner: bool

@dataclass(frozen=True)
class RunRecord:
    run_id: str
    candidates: tuple[CandidateRecord, ...]
    min_gain: float                      # of the rule, shown beside the difference
    test: TestComparison
    search_ended: str
    task_model_spent: ModelBudget
    rewrite_model_spent: ModelBudget
    rewrite_calls_failed: int            # that ended in an error
    task_model_name: str
    rewrite_model_name: str
    task_model_versions: tuple[str, ...]
    rewrite_model_versions: tuple[str, ...]

def save_run_record(record: RunRecord, run_dir: Path) -> None
def save_test_read(report: ReadReport, path: Path) -> None   # the harness's JSON
def load_run_record(run_dir: Path) -> RunRecord
def render_run_report(record: RunRecord, hand_written_prompt: str,
                      task: TaskDefinition) -> str

@dataclass(frozen=True)
class OptimizationResult:
    proposed_prompt: str
    verdict: Verdict
    record: RunRecord
    report_path: Path

def optimize_prompt(task: TaskDefinition, hand_written_prompt: str, examples_path: Path,
                    splits_path: Path, settings: RunSettings, models: ModelCalls,
                    run_dir: Path, search: Search = search_with_gepa) -> OptimizationResult
```

The name of the run's folder is the run's id, so the same run in another place gives the
same record. A search gives each prompt once among its proposals, and gives every prompt
it had measured.

In a candidate's record:

- The train score is the mean over the training examples the search measured, each once,
  with 0 for an example that does not count. Examples that were not reached are left out.
- `task_calls` and `task_usd` hold every attempt of the prompt, on all splits. A call that
  brought no bill stands at its worst case, as on the meter.
- `rewrite_usd` is the cost of the rewriting calls made since the prompt before it was
  first measured. A call that failed or gave no new prompt is put to the next prompt. Those
  after the last one are in the run's spend only.

When calls to the rewriting model ended in an error, the report says how many.

`TestComparison` starts with "Test"; pytest's collection is set so it does not pick it
up.

## Swap points

| Swap point | Built implementation | Replaced when |
|---|---|---|
| `TaskDefinition` and its functions | Three in `examples/` | Always: it is the developer's task |
| `ModelCall` | `openai_model_call` | Another provider's SDK, a pipeline, a recorded model |
| `Search` | `search_with_gepa` | DSPy, a vendor optimizer, a hand-written loop |
| `MetricDefinition.compute` | Kappa, negative mean squared error, mean score | Another agreement or error measure |

The measurement through the harness, the form of the acceptance rule, the budget and the
final test are fixed.

## The files a run writes

All in the run folder, which must hold none of them when the run starts.

| File | When | What it holds |
|---|---|---|
| `run.json` | Before the first model call | The run's id, the task's name, the settings, the rule, the budget, the seeds, the pinned versions, the SHA-256 of the examples and splits files |
| `measurements.jsonl` | At the end of each read | One line per prompt and example: the prompt id, the split, the example id, the state, the problem if it does not count (the parser's reason or the error), the raw output, the score, the cost |
| `search/gepa_log.txt` | During the search | GEPA's log, which holds each rewrite and any error of the rewriting model |
| `reads/hand_written_test.json`, `reads/winner_test.json` | After the test | The two test reads, as the harness's `read_report_to_json` writes them |
| `record.json` | At the end | The `RunRecord` |
| `proposed_prompt.txt` | At the end | The winner's text |
| `report.md` | At the end | The verdict first, both test metrics as `shown_as` gives them with their completeness, the interval, the smallest gain beside the point difference, the proposed prompt and its diff from the hand-written one, and the candidates |

The splits file is not in the run folder; the run writes `test_scored_by` in it before
the first test call.

## The examples

Each is a folder in `examples/` with its task, a made-up examples file, a hand-written
prompt, scripted models, and `run_example.py`, which makes the splits if absent and runs
`optimize_prompt`. `uv run python -m examples.<folder>.run_example` runs one from the
project's folder, and the scripted models answer. With `--env-file .env` after `uv run`
and `OPENAI_BASE_URL`, `OPENAI_API_KEY` and the models in `.env`, the built model call
does. The command prints which model answered. The variables of the task model are
`TASK_MODEL`, `TASK_MODEL_USD_PER_MILLION_INPUT_TOKENS` and
`TASK_MODEL_USD_PER_MILLION_OUTPUT_TOKENS`, and those of the rewriting model start with
`REWRITE_MODEL`. The prices are required, since the budget in dollars rests on them.

The splits and the runs of an example go to `runs/<folder>/`, which git ignores. Its test
split is used once, so a run is refused after one that tested a rewrite. Deleting the
folder starts the made-up example anew.

Each task's `render_input` ends with the form of the reply it asks for, so that a rewrite
cannot lose it.

| Example | Label | Score per example, for the search | Metric | Shown as |
|---|---|---|---|---|
| `pass_fail_judge` | pass or fail, with a reviewer's comment | Weighted by label: a right answer scores 1 on the rarer label and the rarer label's share over its own on the other; a wrong one scores 0 | Cohen's kappa | kappa |
| `score_judge` | 1 to 5 | 1 less the squared error over 16 | negative mean squared error | mean squared error |
| `topic_classification` | one of a few topics | 1 for an exact match, else 0 | mean score of exact matches | accuracy |

The pass or fail example takes the label shares from the training split. Its mean score
then follows balanced accuracy, which moves with kappa when one label is much more common.

The scripted models are built from `examples/scripted_models.py`, whose worst case is
never below its bill. The scripted task model answers from a table of rewrites it
recognizes, so a rewrite can do better; the scripted rewriting model returns a fixed
series of rewrites. The data are
about 60 examples in about 20 groups, split 40, 30 and 30 per cent by group.
