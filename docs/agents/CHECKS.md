# Checks

The checks, the hooks and the CI workflow this repo runs, and how to set one up if it
is missing.

These are the default tools for a TypeScript and React frontend with a Python backend. A
repo with only a frontend or only a backend sets up only that half. For another stack, set
up the equivalent checks and confirm the tools with the user.

## Commands

`npm run check` runs all of these and fails if any of them fails:

- Prettier and ESLint for the frontend, using the recommended TypeScript, React Hooks and
  accessibility rules.
- `ruff format` and `ruff check` for the backend.
- A maximum cyclomatic complexity of 15 per function, using ESLint's `complexity` rule and
  ruff's `C901` rule.
- `tsc` for the frontend and `ty` for the backend.
- Gitleaks across the files in the working folder (`gitleaks dir`), to find a secret
  before it is committed.
- `npm test`, with unit test coverage of at least 80%. Unit tests use Vitest for the
  frontend and pytest for the backend; e2e tests use Playwright.

`npm run check:quick` runs the same checks without the e2e tests.

`npm run format` fixes the formatting.

## Configuration

- Set the line length to 90 characters in Prettier and in ruff, to match
  `docs/agents/STANDARDS.md`.
- Add `.gitleaks.toml` with gitleaks' default rules and the rule below. It flags a path
  inside a person's home folder, on macOS, Linux and Windows, because such a path names
  a person and their machine. Every gitleaks run in the commands, the hook and CI reads
  this file.

```toml
# The secrets scan reads the working folder, so it would report the local keys file.
# Git ignores that file, so it is left out of the scan.
[extend]
useDefault = true

[[allowlists]]
description = "The local keys file, which git ignores"
paths = ['''^\.env$''']

# The match reported is the folder's name, because gitleaks' default settings pass
# over a match that is a whole path under `/home/`.
[[rules]]
id = "home-folder-path"
description = "A path inside a person's home folder"
regex = '''(?:^|[^A-Za-z0-9._-])(?:/Users/|/home/|[A-Za-z]:[\\/]+(?i:users)[\\/]+)([A-Za-z0-9._-]+)'''
secretGroup = 1

# Folders that tools write on each machine and git ignores hold such paths. So do the
# local harness's folders, the agent's local settings and the review's findings.
[[rules.allowlists]]
paths = [
  '''(?:^|/)(?:\.venv|\.ruff_cache|\.pytest_cache|__pycache__)/''',
  '''^(?:planning|panels|briefs|\.scratch)/''',
  '''^\.claude/settings\.local\.json$''',
  '''^ai-code-review-findings\.(?:json$|answers/)''',
]
```

## Hooks

Add three hooks:

- A lefthook pre-commit hook that formats the staged files, then runs lint, types and
  gitleaks. Gitleaks scans the staged changes (`gitleaks git --pre-commit --staged`), so
  what it checks is what the commit will hold. The hook skips the tests, so that it stays
  quick.
- A hook for the coding agent in use that runs `npm run check:quick` when the agent
  finishes a turn and sends any failure back to the agent to fix. It blocks once and then
  lets the agent stop, so it can't loop forever.
- A hook for the coding agent in use that blocks any edit to `.env`.

If the coding agent doesn't support one of these hooks, tell the user.

## CI

Add `.github/workflows/ci.yaml` with one job named `check` that runs on every push to any
branch.

- It checks out the full history, installs gitleaks and scans every commit first
  (`gitleaks git`), so a leaked secret fails the run straight away, also one that a later
  commit removed. A finding that has been dealt with is listed in `.gitleaksignore`.
- Then it installs Node, uv and Playwright's Chromium, and runs `npm run check`.
- If the run fails, it uploads the Playwright report.
- Add no secrets.
- `astral-sh/setup-uv` has no major version tags like `v10`, so use the full version
  number of its latest release, and let it install the latest uv.

## Fixing what the checks find

Fix what the checks find, without weakening any rule. If a rule doesn't suit this project,
ask first.
