# Frontend and mission tests

The repository uses Python validation scripts and Playwright browser smoke tests, with multiple engines in CI.

## Source map

- [README.md](../../README.md)
- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
- [tools/smoke_test.py](../../tools/smoke_test.py)
- [tools/fake_intake_routes.json](../../tools/fake_intake_routes.json)
- [tools/contrast_audit.py](../../tools/contrast_audit.py)
- [tools/test_checker.py](../../tools/test_checker.py)
- [tools/test_pr_files.py](../../tools/test_pr_files.py) — the contributor file check behind *Mission PR files* (see [publishing](publishing.md)); runs in the build job.
- [tools/mission_management/safety_test.py](../../tools/mission_management/safety_test.py)
- [tools/mission_management/history_test.py](../../tools/mission_management/history_test.py)
- [tools/mission_management/search_test.py](../../tools/mission_management/search_test.py)
- [tools/mission_management/linkcheck_test.py](../../tools/mission_management/linkcheck_test.py)

## How it works and what to preserve

- For catalog rules, run the validation and checker tests first. For UI changes generate a current local site before testing; otherwise tests may exercise stale `_site/`. Build it the way CI does (README's Browser Testing commands, no `--intake`): a `_site/` from `tools/preview.sh` is built with `--intake off`, and the smoke tests' stand-in Intake then never sees a request, so the form, profile and vote tests fail.
- README documents `pip install playwright==1.64.1`, browser installation and `python tools/smoke_test.py`. The workflow runs Chromium, Firefox and WebKit for full-test cases.
- Use `tools/contrast_audit.py` for rendered contrast, and manager safety/history/search/link-checker tests for corresponding editor changes. CI runs those four manager tests in the build job on every push and pull request, so a failure stops the deploy. That step has a 3-minute limit, so a manager that never reports it started fails fast instead of holding the deploy.
- Browser errors fail a test. The only ones the smoke tests let through are designed answers from the stand-in Intake (a form's 400, an outage the test set up), a Field notes post opening through `404.html`, and addresses a test adds to `site.missing` because it opens them knowing they don't exist. A request for an Intake route not in `tools/fake_intake_routes.json` fails the test, never passes as noise.
- To see the first page load's requests, pass `watch=` to `Site.open`: it runs before the page opens. A test that something is never sent needs a control that shows the same listener does catch it (as the count.js test does on pages served as amblebee.com).
- Add a regression assertion for changed behavior, not just a screenshot or a pass message. Prefer fixtures and local state; avoid modifying production or contacting real accounts.
- CI distinguishes content-only pushes from full-test changes. Root docs edits currently fall into the full-test category; no CI rule is changed by the documentation package.

## When changing this system

Choose tests using the source map of the affected feature. Report actual commands/outcomes, not assumed coverage. A failing unrelated test still needs disclosure; don't disable it to complete a change.

## Related knowledge

- [Build a fresh site](build.md)
- [Catalog checks](validation.md)

---
Return to the [documentation index](../INDEX.md).
