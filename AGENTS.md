# Agent instructions

Started from [agent-repo-template](https://github.com/abhydesai/agent-repo-template),
version 2026-12-13.

## Starting a new project

If `docs/agents/START.md` exists, the project has not been started yet. Follow that file
before any other work. Its last step deletes it and this section.

## Wider context

What lies outside this repo that a change here must respect: the organization the
project belongs to, its rules and earlier decisions, related projects. Each is listed
below as a path or a URL with a line on what it holds. Read what the change needs from
them, and if the change would go against one, stop and ask.

- Filled in when the project starts.

## Before a change

- Read `docs/SPEC.md`, and open only the area files it links to that the change needs.
- Use the stack in `docs/TECH_STACK.md`. Ask before adding a framework or replacing a
  choice.
- Before proposing a new approach or feature, search `docs/DECISIONS.md` for an earlier
  decision on it.
- When planning new work, read `docs/PROPOSED.md` for proposals the work covers.
- If the work needs a spec or will take more than one session, create its file in
  `docs/work/` as described in `docs/work/README.md`.
- If `npm run check`, the hooks or the CI workflow do not exist yet, set them up as
  described in `docs/agents/CHECKS.md`.

## During a change

- Follow the coding standards in `docs/agents/STANDARDS.md`.
- Keep the work's file in `docs/work/` current.
- When the user decides for or against something, add an entry to `docs/DECISIONS.md`.
- When something is proposed and put off, add an entry to `docs/PROPOSED.md`.
- Update `docs/SPEC.md` in the same change that alters how the app works, and
  `docs/TECH_STACK.md` in the same change that adds or replaces a choice.

## Before the merge

- Run `npm run check`. Fix what the checks find, without weakening any rule. If a rule
  doesn't suit this project, ask first.
- Review the change as described in `docs/agents/REVIEW.md` and fix the findings.
- Follow `docs/agents/IMPROVE.md`.
- Close the work's file in `docs/work/`: move what lasts into `docs/SPEC.md` and
  `docs/DECISIONS.md`, then delete it.

## Commits and pushes

- Leave commits and pushes to the user, unless the user explicitly asks for one in a
  specific case.
