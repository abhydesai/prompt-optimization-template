# Community files

This folder holds the stock texts of the files GitHub's "Community standards" checklist
looks for: a code of conduct, a contributing guide, a security policy, issue forms and a
pull request template. GitHub does not read this folder, so a text counts for a repo
only once it is copied into its place and filled in.

`docs/agents/START.md` sends the agent to each section below in turn. A project that has
already started no longer has this folder. To add the files there, copy the folder in
from the template and follow the same steps. To change the wording of a text, change it
in the template, not in a project.

## 1. Ask

Ask the user which of these files the project gets.

| File here                  | Goes to                            | Fits                                           |
| -------------------------- | ---------------------------------- | ---------------------------------------------- |
| `CODE_OF_CONDUCT.md`       | `CODE_OF_CONDUCT.md`               | A public repo.                                 |
| `CONTRIBUTING.md`          | `CONTRIBUTING.md`                  | A public repo.                                 |
| `SECURITY.md`              | `SECURITY.md`                      | A public repo.                                 |
| `ISSUE_TEMPLATE/`          | `.github/ISSUE_TEMPLATE/`          | A public repo that takes `SECURITY.md`.        |
| `pull_request_template.md` | `.github/pull_request_template.md` | A repo whose changes go through pull requests. |

The issue forms send security problems to the security policy and to GitHub's
private reporting page, so they need `SECURITY.md`.

A private repo gets at most the pull request template, because the checklist and private
vulnerability reporting are for public repos.

If the user takes `CONTRIBUTING.md` or the pull request template, also ask whether a
pull request has a size limit in changed lines.

## 2. Place the files

Copy each file the user said yes to from this folder to the path under "Goes to".
`ISSUE_TEMPLATE/` goes as a whole folder, with its three files.

## 3. Fill them in

Replace every placeholder in the copied files.

| Placeholder             | What goes in                                                                                         |
| ----------------------- | ---------------------------------------------------------------------------------------------------- |
| `{{project_name}}`      | The project's name, as in the README's title.                                                        |
| `{{repo}}`              | `owner/name` on GitHub, from `git remote get-url origin`, or ask.                                    |
| `{{check_command}}`     | The command under "Before the merge" in `AGENTS.md`.                                                 |
| `{{max_changed_lines}}` | The most changed lines a pull request may have.                                                      |
| `{{supported}}`         | "the latest released version" if the project is released in versions, otherwise "the `main` branch". |

A block runs from `<!-- if:name -->` to `<!-- end:name -->`. If its condition holds,
keep the lines between the two markers. If not, delete them. Delete the two marker lines
either way.

| Block      | Kept when                                              |
| ---------- | ------------------------------------------------------ |
| `keys`     | The project holds keys or handles personal data.       |
| `versions` | The project is released in versions.                   |
| `review`   | `ai-code-review` reviews each change before the merge. |
| `size`     | The user named a size limit for a pull request.        |
| `license`  | The repo has a `LICENSE`.                              |
| `conduct`  | `CODE_OF_CONDUCT.md` was added.                        |
| `security` | `SECURITY.md` was added.                               |
| `issues`   | `ISSUE_TEMPLATE/` was added.                           |

The other HTML comments in the pull request template are notes for whoever writes a pull
request. Leave them in.

Delete a heading left with nothing under it. Then search the copied files for `{{`,
`<!-- if:` and `<!-- end:`. None may be left.

## 4. Settings

Do this once the files are on `main` on GitHub. Ask the user before each command that
changes a setting.

If `SECURITY.md` was added:

- Turn on private vulnerability reporting, then read it back. The security policy and
  the issue forms send reporters to it, so it has to be on.

  ```
  gh api -X PUT "repos/{owner}/{repo}/private-vulnerability-reporting"
  gh api "repos/{owner}/{repo}/private-vulnerability-reporting"
  ```

  Run both in the repo's folder and leave `{owner}` and `{repo}` as they are, because
  `gh` fills them in. The second command should print `"enabled": true`. If the first
  fails, ask the user to turn on "Private vulnerability reporting" in the repo's
  settings on GitHub.
- Tell the user that GitHub notifies them of a new security report only if they watch
  the repo with "All activity", or with "Custom" and "Security alerts" ticked.

If the repo is public and any file was added, tell the user to open the repo's
"Insights", then "Community standards", and check that each file added is ticked.

## 5. Finish

Add an entry to `docs/DECISIONS.md`: which files were added, which the user declined,
and the template version they came from. In a project that is starting, that version is
named at the top of `AGENTS.md`. Delete this folder there once the entry is written.
