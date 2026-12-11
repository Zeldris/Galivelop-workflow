# CI run locally

Written by `ci-local.py --record`: one line per local run of the GitHub CI (green or red, with what it
did not cover). The PR hook takes a green line whose commit has only content after it as the CI that
GitHub did not start; the person confirms it first ("checked only locally").

- 2026-12-11 · `6acf1a456444` · red: check.yml / check (ubuntu-latest) › Front (E5) on Linux - packages outside the tree, Chromium, then front.py run full (exit 1); not run: 3 setup steps; all covered
- 2026-12-11 · `1bd4b923b78d` (uncommitted changes) · red: check.yml / check (ubuntu-latest) › Front (E5) on Linux - packages outside the tree, Chromium, then front.py run full (exit 1); not run: 3 setup steps; all covered
