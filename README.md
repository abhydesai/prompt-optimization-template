# Prompt optimization template

A template for prompt optimization: it tunes one prompt against examples that people
have labelled, and proposes a rewrite only when it holds up under rules fixed before the
run.

A model can run the loop a person runs by hand: score the prompt, read the cases it got
wrong, rewrite it, and score it again. Run carelessly, the loop gives a prompt that
looks better and is not. The rewrite learns the examples it was shown, the choice among
many rewrites fits the examples used to choose, small gains are taken as wins, and the
cost is known only at the end. The template holds the loop to these rules:

- The train, validation and test splits are saved before the first run, and the model that
  writes the rewrites sees training examples only.
- A rewrite wins only if it beats the hand-written prompt on validation by the smallest
  gain set before the run.
- The winner and the hand-written prompt are compared once on the test split, and the
  verdict may be inconclusive. A test split is scored once; new examples extend the
  splits for the next try.
- Responses count by the measurement rules of the
  [evaluation harness](https://github.com/abhydesai/eval-harness-template), which
  measures every prompt.
- The run stays within a budget of calls and dollars set before it starts, with the
  final test's share held back.

A run returns a proposed prompt, a report for a person to review and a record of every
candidate. It puts nothing into use.

A judge prompt that grades answers is one use: its labels are reviewers' verdicts, and
its score is agreement with them. The examples show a pass or fail judge, a judge that
scores 1 to 5, and a classification task, with scripted models that need no network and
no key.

As a template, it builds the least that makes the loop trustworthy, puts each part that
differs between uses behind a swap point, and lists what it leaves out and where each
would attach. `docs/SPEC.md` says how it works.

![One run: the steps, the harness, GEPA and the two models](docs/images/architecture.svg)

## Run an example

The examples need Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Each one
holds 60 made-up examples with labels, and a hand-written prompt to improve:

| Example | What the prompt does | Metric |
|---|---|---|
| `pass_fail_judge` | Decides whether a support answer can be sent to a customer | Cohen's kappa with the reviewers |
| `score_judge` | Scores a product description from 1 to 5 | Mean squared error against the reviewers' scores |
| `topic_classification` | Names the topic of a customer's message | Accuracy |

```
uv run python -m examples.pass_fail_judge.run_example
```

Scripted models answer while `OPENAI_BASE_URL` is not set in your shell, so this needs no
network once the packages are installed, and no key. The command prints the verdict and
the path of the report. From the top of the report:

```text
**Improved**: the whole interval of the difference is above zero.

| On the test split | Hand-written prompt | Proposed prompt |
| --- | --- | --- |
| kappa | 0.5714 | 1 |
| Completeness | 100.0% | 100.0% |
| Examples that do not count | 0 | 0 |
```

On the test split the proposed prompt agrees with the reviewers on every answer: its kappa
is 1, against 0.5714 for the hand-written prompt. The scripted models are written so that
one rewrite does better. The numbers show the form of a report, and say nothing about a
real model.

A run writes to `runs/<example>/`. Once a run has tested a rewrite, a second run of the
same example is refused, because its test split was scored. To start the example anew,
delete that folder.

To run an example with real models, copy `.env.example` to `.env` and fill it in. Delete
`runs/pass_fail_judge/` if the scripted models ran first, and run:

```
uv run --env-file .env python -m examples.pass_fail_judge.run_example
```

The examples use real models whenever `OPENAI_BASE_URL` is set, also in the shell. The
command prints which model answered. The calls are paid. The budget in `run_example.py`
is at most 0.50 dollars for each of the two models, at the prices you give.

## Tune your own prompt

Start a repo from this one, and copy the folder of the example nearest to your use to a
new folder in `examples/`, here `my_prompt`. Then, in the copy:

1. Write your labelled examples to `examples.jsonl`, one per line, with an `id`, an
   `input` and a `label`. The `input` is a JSON object, such as `{"message": "..."}`. Give
   examples that are related, such as several answers to one question, the same `group`,
   so that they stay in one split. A `label_comment` says why the label is what it is, and
   the rewriting model reads it for the training examples.
2. Put the prompt you use today in `hand_written_prompt.txt`.
3. In `task.py`, say how an example becomes a request, how a reply is read, how one reply
   is scored from 0 to 1, and which metric decides. The metric has to be higher for a
   better prompt: an error is given as its negative, as in `score_judge`.
4. In `run_example.py`, set the smallest gain that is worth a change of prompt, and the
   budget. A run that could not pay for its final test is refused before any call.
5. Run it with the models in `.env`. The scripted models know only the made-up examples.

   ```
   uv run --env-file .env python -m examples.my_prompt.run_example
   ```

6. Read `report.md` in the run's folder, and decide. `proposed_prompt.txt` beside it holds
   the prompt.

For another run after a tested one, label new examples and add them to `examples.jsonl`,
in new groups: the next test split takes new groups only, and needs at least the
`min_test_groups` of `run_example.py`. Leave the groups of the earlier examples as they
are. Make the next splits from the old ones with `read_splits` and `extend_splits` in
`split_examples.py`, move the old `splits.json` away, and save the new splits in its place
with `save_splits`.

A small test split often ends as inconclusive. `topic_classification` shows one: accuracy
rises on 18 test examples in 6 groups, and the interval of the difference still holds
zero.

## Swap points

A swap point is a part with one built choice that someone starting from the template is
likely to replace.

| Swap point | What is built |
|---|---|
| The task: how an example becomes a request, the parser, the score and the metric | Three tasks, in the examples |
| The model call | One call through the OpenAI SDK, to any endpoint in the OpenAI format |
| The search that proposes rewrites | [GEPA](https://github.com/gepa-ai/gepa), pinned to one version |
| The metric | Cohen's kappa, mean squared error and accuracy |

The measurement through the harness, the acceptance rule, the budget and the final test
are fixed. What the template leaves out, such as tuning several prompts together and
calls in parallel, is listed with where each would attach in the
["Not built" table of `docs/SPEC.md`](docs/SPEC.md#not-built-and-where-each-attaches).

## Run the checks

The checks need [uv](https://docs.astral.sh/uv/), Node and
[gitleaks](https://github.com/gitleaks/gitleaks). The hooks for a coding agent in
`.claude/settings.json` also need [jq](https://jqlang.org/).

```
uv sync
uv run lefthook install
npm run check
```

`npm run check` runs the linter, the type checker, the secrets scan and the tests. The
tests open no network connection and need no key. `lefthook install` sets up the hook
that formats and checks each commit.

## Documents

| File | What it holds |
|---|---|
| `docs/SPEC.md` | How a run works, what is built and what is not |
| `docs/spec/interfaces.md` | The files, the types, the functions and the files a run writes |
| `docs/spec/rules.md` | The rules the tests check |
| `docs/TECH_STACK.md` | The main technology choices |
| `docs/DECISIONS.md` | What was decided, and what was not built |
| `docs/work/` | The work in progress |
| `examples/` | The three examples |
| `AGENTS.md` | The instructions a coding agent follows in this repo |
| `CHANGELOG.md` | What changed in each version |

## License

MIT. See `LICENSE`.
