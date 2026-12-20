# Security policy

## Reporting a vulnerability

Report it privately at https://github.com/{{repo}}/security/advisories/new, which is
"Report a vulnerability" under this repo's Security tab. Only you and the maintainer can
see the report. Do not open a public issue or a pull request for it.

Say what is affected, how to reproduce it and what an attacker gains.
<!-- if:keys -->
Leave real keys, tokens and personal data out of the report. If you found a key that
works, say where it is, not what it is.
<!-- end:keys -->

{{project_name}} is maintained by one person. There is no bounty and no promised answer
time. The maintainer answers in the report's thread and credits you in the advisory if
you wish.

## What is covered

The code and configuration in this repo. Fixes are made to {{supported}} only.
<!-- if:keys -->

A problem in this code that leaks a key, or lets a caller do what its permissions
forbid, is covered. So is a real key found in this repo's files or history. A deployment
of {{project_name}} run by someone else, with its keys and data, is the responsibility
of whoever runs it. Report a problem with a single deployment to them.
<!-- end:keys -->
