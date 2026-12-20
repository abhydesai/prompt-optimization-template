# Review

Run this when a change is complete and `npm run check` passes, before the merge. The
review is made by `ai-code-review` (https://github.com/abhydesai/ai-code-review), which
sends the change to several models and reports findings. Its `README.md` says how to set
it up.

When the work is large and built in stages, suggest to the person a review at the end of
each stage, and do not wait for the end of the work. Reviewers given too much to read at
once can make mistakes.

## Read the change first

Before the first paid run on a change, read the change yourself. It costs no model API
calls and finds the plainer defects before the paid reviewers do. Read it in a fresh
context, or in a subagent if your agent supports it, so the read does not follow the
author's reasoning. Give it the diff (`git diff main`) and the part of the plan or the
work's file the change carries out, and have it report each finding with its file and
line:

- What the change does that was not asked, or what was asked and is missing.
- Wrong logic or a missed edge case.
- A likely break that no test covers.
- Code that catches errors, parses text, checks paths or checks the shape of what a
  call returned, without a comment saying it covers the normal ways things go wrong and
  not every possible one. Without that comment, reviewers keep finding new ways it can
  fail.

Fix what you hold to be real defects, run `npm run check` and commit. Do this once per
change, not before each later round.

## Run the review

The review reads committed files only, so ask the person to commit the change first. A
review calls paid model APIs, so ask the person before each run.

Before the first run on a change, delete an `ai-code-review-findings.json` left from an
earlier change. The tool reads it as an earlier round of this change and counts its cost.

From the `ai-code-review` folder:

```
uv run ai-code-review run --checkout <this project's folder> --base main --out <this project's folder>/ai-code-review-findings.json
uv run ai-code-review gate --checkout <this project's folder> --findings <this project's folder>/ai-code-review-findings.json
```

## What the review reports

`run` prints each finding with its file and line as one of three kinds. A `critical` must
be fixed. A `suggestion` and a `pre_existing` defect do not block the merge. `gate` prints
PASS or FAIL with the reasons.

## After the review

Fix every `critical`, run `npm run check` again, and run both commands again with the same
findings file, until `gate` prints PASS. If the review did not complete, or `gate` fails
on the round cap, stop and tell the person. Then follow `docs/agents/IMPROVE.md`.

The person may choose to merge without another round when every `critical` is fixed.
`gate` still prints FAIL in that case, so say in the pull request what was fixed and why
no further round was run.
