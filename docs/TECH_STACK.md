# Tech stack

The main technology choices for this repo: one line per choice, saying what it is and why
it was chosen, for example the language and framework of the frontend and of the backend,
the database, and where the app is hosted. The dependency files list every package, so
this file lists only the choices a change should not go against. The test, lint and format
tools are in `docs/agents/CHECKS.md`.

Update it in the same change that adds or replaces a choice.

## Choices

- **Python 3.12 or later, with uv and `uv.lock` committed:** the language of the
  template set; the harness needs 3.12, and the lock pins every version.
- **`eval_harness`, installed by its git tag `2026-12-19`:** every prompt is measured
  through it. Its readers, response states, retries, stop check and saved reads are used
  as they are.
- **GEPA, pinned at `gepa==0.1.4`, without its `full` extra:** the search. It is the
  prompt optimizer built into DSPy and MLflow. The exact pin is needed because 0.1.4
  removed a parameter 0.1.3 had promised to keep. Models are passed to it as functions,
  which needs no extra.
- **The OpenAI SDK:** the built model call, to any endpoint in the OpenAI format, as in
  the other templates of the set. Prices are given in the settings. Not litellm, which is
  a larger dependency than one call needs.
- **httpx2's mock transport:** httpx2 is the HTTP client of the OpenAI SDK, and its mock
  transport answers the SDK's requests in tests, with no network.
- **scikit-learn:** `cohen_kappa_score`, the function a production team calls for kappa.
- **numpy:** the group bootstrap of the paired difference on test. Not
  `scipy.stats.bootstrap`, which resamples rows, not groups of related examples.
- **Standard library dataclasses and `json`:** the types are small and frozen, so no
  validation library is used.
- **pytest-socket:** makes "the tests open no network connection" a failing check.
- **No agent or pipeline framework:** the loop is plain functions.
- **The checks:** ruff, ty, pytest with coverage, gitleaks and lefthook, run through
  `npm run check`, as `docs/agents/CHECKS.md` describes for the Python half. The repo has
  no frontend.
