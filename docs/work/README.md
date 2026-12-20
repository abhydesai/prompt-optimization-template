# Work in progress

One file per piece of work that is being built: a feature, a larger fix or a refactor.
Each file holds the spec, plan and status of that work, and lives only until the work
merges. The files in this folder are the work in flight.

## Keeping these files

- Create `docs/work/<name>.md` when the work starts, if it needs a spec or will take more
  than one session. A small fix needs no file.
- Name the file after what the work does, for example `export-invoices-as-csv.md`.
- Keep the file current as the work moves, so a new session can continue from it without
  the earlier conversation.
- When the work is about to merge, move what lasts out of the file: how the app now works
  goes into `docs/SPEC.md`, and the decisions made go into `docs/DECISIONS.md`. Then
  delete the file.

## File format

```markdown
# Name of the work

Status: planned, in progress or in review

## What and why

The ask, in a few sentences.

## Spec

What the work must do, written before the build starts.

## Plan

- [ ] The steps as a checklist, ticked off as they are done.

## Open questions

Things waiting on the user.

## Notes for the next session

Where the work stopped and what comes next.
```
