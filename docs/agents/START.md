# Starting a new project

Follow these steps once, in order, when the repo is started from the template. Write no
code for the app until step 6 is done. The last step deletes this file.

## 1. Ask about the project

Ask these a few at a time and wait for the answers.

- What the app is and who it is for.
- The project's name, as it is written in a title.
- What kind of thing it is: a library, a command-line tool, a service or an app with a
  user interface.
- Whether the repo is public or private, and under which license.
- Whether the project belongs to an organization, or has other context outside this repo
  that a change must respect.
- Whether it is released to others in versions, for example a package, a command-line
  tool or a template, and if so how a version is named.
- The stack: the default tools in `docs/agents/CHECKS.md`, or another.
- Whether it holds keys, calls paid services or handles personal data.
- Where it runs: on the user's machine only, or deployed, and where.

## 2. Ask about the way of working

- How a change reaches `main`: through a pull request each time or directly, and who
  merges.
- Whether `ai-code-review` reviews each change before the merge, as
  `docs/agents/REVIEW.md` describes.
- How the build is cut: one piece of work per session, or a plan of steps agreed first.
- Which community files the project gets: a code of conduct, a contributing guide, a
  security policy, issue forms and a pull request template. Ask as section 1 of
  `docs/agents/community/README.md` says, including its follow-up question.

## 3. Write the files

Each file keeps its rules, such as "Keeping this file". The answers go under its
headings.

- The template's own files: if `.github/`, `LICENSE` or `.gitattributes` came with the
  copy, delete them. `git archive` leaves them out. A copy made another way, such as
  GitHub's "Use this template", does not.
- `AGENTS.md`: list the wider context under "Wider context", or delete that section if
  there is none. Write the answers on the way of working under "Before the merge" and
  "Commits and pushes".
- `docs/SPEC.md` and `docs/TECH_STACK.md`: ask the user how the spec is to be written.
  The user may have a process of their own for it. Without one, write both files from
  the answers. Either way, the user confirms both files before step 4.
- `README.md`: replace it. The one in the template describes the template. The
  project's own has the project's name as its title, what the project does, and how to
  set it up and run it.
- `LICENSE`: add it if the user named a license.
- `CHANGELOG.md`: if the project is released to others in versions, create it and add
  this line under "Before the merge" in `AGENTS.md`: "Update `CHANGELOG.md` when the
  change is one a user of the project would notice." Also add a "Releases" section to
  `AGENTS.md` that says how a version is cut: the form of the version, the heading it
  gets in `CHANGELOG.md`, where the package holds the version, and the commit the tag
  goes on. If the package format cannot hold the version as written, give the form used
  there, for example `2026.12.4` in a Python package for the version `2026-12-04`. If the
  project is not released in versions, add none of these.
- `.env.example`: if the project holds keys, add it with the name of each key and no
  values.

## 4. Set up the checks

Set up the checks, the hooks and the CI workflow as described in
`docs/agents/CHECKS.md`.

## 5. Add the community files

Follow sections 2 and 3 of `docs/agents/community/README.md` for the files the user
said yes to in step 2. If the user said no to all of them, add none.

## 6. See the CI workflow pass

Ask the user to commit and push the setup. Wait until the first run of the `check` job
has passed on GitHub. If it fails, fix it before anything else.

Then follow sections 4 and 5 of `docs/agents/community/README.md`. Section 5 applies
even when no file was added.

## 7. Delete the start instructions

Delete this file, `docs/agents/community/` if it is still there, and the "Starting a new
project" section of `AGENTS.md`.
