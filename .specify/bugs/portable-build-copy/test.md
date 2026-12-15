# Build script check

Result: verified.

ShellCheck 0.12.0 reported five SC2336 warnings before the change.
After the change, `shellcheck scripts/*.sh` passed.
`make build` produced five valid archives. The application and QA archives
contain the correct web pages. The QA archive also contains `qa/app.py`.
