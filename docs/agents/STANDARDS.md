# Standards

Follow these coding guidelines.

## Code

- Be thoughtful and careful about naming things so that code is expressive and easy to
  read.
- A file, folder or function name says what it does without opening it: prefer
  `parse_invoice_dates.py` over `utils.py`.
- Don't comment out unused code; delete it.
- Favor short functions and methods with one purpose.
- Make code readable so that only very short comments are needed, and mostly comment the
  why.
- Clean abstractions with clear separation of concerns, but don't abstract before it's
  needed.
- Write the smallest code that does the job. No options, layers or configuration nobody
  asked for.
- Keep files to about 350 lines, comments included, and over 500 only by exception. Never
  squeeze code or split out a module just to meet this.
- Wrap lines at 90 characters.

## Python

- Type hints on every function signature.
- A one-line docstring per module and per public function saying what it does. Write more
  only where the reason is not obvious from the code.
- File and function names in `snake_case`.

## JavaScript

- A short header comment per file and a one-line comment on exported functions. No JSDoc
  type blocks.
- File names in `kebab-case`.

## Tests

- Avoid brittle tests that are tied to implementation specifics.
- Test what is likely to break: the logic, the contracts, the edge and error cases. Don't
  test argument parsing, print formats, trivial helpers or third-party code.
- Each test's name is one sentence stating what it checks.
- Build made-up data inside the test. No network, no live files, no snapshot tests. A test
  run leaves `git status` clean.
- A test never depends on how fast the machine is. It waits for the result it checks,
  never for a fixed time or number of ticks, and it sets any clock or file time it
  compares. When a test fails from timing, search the suite for the same pattern and fix
  every case in that change.
- A comment that says "never" or "always" is a promise that needs a test, so keep such
  comments rare.
- Where real data exists, check the code against it by hand before the pull request, and
  say what was compared.
