# Contributing to {{project_name}}

{{project_name}} is maintained by one person in their own time. Issues and pull
requests are welcome, and an answer may take a while.

## Issues

<!-- if:issues -->
- A bug or a proposal: use a form at https://github.com/{{repo}}/issues/new/choose.
<!-- end:issues -->
<!-- if:security -->
- A security problem: do not open an issue. Follow [SECURITY.md](SECURITY.md).
<!-- end:security -->
<!-- if:keys -->
- Never paste a key, a token or personal data into an issue or a pull request, not even
  inside a log. Replace it with `***` first.
<!-- end:keys -->

## Pull requests

- For more than a small fix, open an issue first, so the work is agreed before it is
  done. `docs/DECISIONS.md` lists what was already decided, for and against.
- One piece of work per pull request.
<!-- if:size -->
- At most about {{max_changed_lines}} changed lines. Split a larger change.
<!-- end:size -->
- Follow "Before a change" and "During a change" in [AGENTS.md](AGENTS.md): what to read
  before a change and what to update with it. The file is written for coding agents,
  and these two sections hold for people too.
- Run `{{check_command}}` and fix what it finds, without weakening a rule. The other
  steps under "Before the merge" in `AGENTS.md` are the maintainer's.
<!-- if:review -->
- Before the merge the maintainer reviews the change with `ai-code-review`, as
  [docs/agents/REVIEW.md](docs/agents/REVIEW.md) describes, and may ask for fixes. The
  review calls paid model APIs. You are not asked to run it.
<!-- end:review -->
<!-- if:license -->

## License

What you contribute is under the project's [LICENSE](LICENSE).
<!-- end:license -->
<!-- if:conduct -->

## Conduct

The [code of conduct](CODE_OF_CONDUCT.md) applies in this repo's issues and pull
requests.
<!-- end:conduct -->
