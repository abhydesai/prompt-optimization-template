# Proposed

A dated list of what has been proposed for this repo and not yet agreed: a feature, a
fix or a change that someone raised and that may or may not be done.

## Keeping this list

- Add an entry when something is proposed and put off, so that it is not forgotten.
- Add new entries at the end.
- When the user agrees to a proposal, create its file in `docs/work/` and delete the
  entry here.
- When the user turns a proposal down, add an entry to `docs/DECISIONS.md` and delete
  the entry here.
- Before proposing something, search this file for an earlier entry on it.

## Entry format

```markdown
### YYYY-MM-DD: what is proposed, in one sentence

- Why: the reason, in a sentence or two.
```

## List

### 2026-12-19: turn on private vulnerability reporting for the repo on GitHub

- Why: `SECURITY.md` and the issue forms send reporters to it, and it is off. It is a
  repo setting, so it waits for the maintainer:
  `gh api -X PUT "repos/{owner}/{repo}/private-vulnerability-reporting"`, run in the
  repo's folder. Then check that every file is ticked under Insights, Community standards.
