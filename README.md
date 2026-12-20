# Prompt optimization template

A template for prompt optimization: it tunes one prompt against examples that people
have labelled, and proposes a rewrite only when it holds up under rules fixed before the
run.

A model can run the loop a person runs by hand: score the prompt, read the cases it got
wrong, rewrite it, and score it again. Run carelessly, the loop gives a prompt that
looks better and is not. The rewrite learns the examples it was shown, the choice among
many rewrites fits the examples used to choose, small gains are taken as wins, and the
cost is known only at the end. The template holds the loop to these rules:

- The train, dev and test splits are saved before the first run, and the model that
  writes the rewrites sees training examples only.
- A rewrite wins only if it beats the hand-written prompt on dev by the smallest gain
  set before the run.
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
| `AGENTS.md` | The instructions a coding agent follows in this repo |
| `CHANGELOG.md` | What changed in each version |

## License

MIT. See `LICENSE`.
