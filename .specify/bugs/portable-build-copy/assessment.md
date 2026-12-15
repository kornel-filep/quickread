# Build script fails ShellCheck 0.12

Verdict: valid. Severity: medium.

Run `shellcheck scripts/*.sh`. SC2336 reports five uses of `cp -r` in
`scripts/build.sh`. The behavior depends on the platform. Use `cp -R` for each directory copy.
