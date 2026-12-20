# Frontend and mission tests

The repository uses Python validation scripts and Playwright browser smoke tests, with multiple engines in CI.

## Source map

- [README.md](../../README.md)
- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
- [tools/smoke_test.py](../../tools/smoke_test.py): the runner (`MODULES` sets the order; `SMOKE_ONLY`, `SMOKE_FILE`, `SMOKE_ENGINE`, `SMOKE_CHROME`, `SMOKE_TRACE`)
- [tools/smoke/](../../tools/smoke/__init__.py): the browser tests, one module per part of the site, plus `harness.py` (`Site`, the local server), `fake_intake.py` (the stand-in Intake) and `helpers.py` (helpers several modules share)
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
- Where a new browser test goes: in the module for its part of the site (the table below), after the tests already there; a new part of the site gets a new module, added to `MODULES` in `tools/smoke_test.py`. A helper used by one module stays in it; one that two modules need moves to `tools/smoke/helpers.py`. Modules import only from `harness`, `fake_intake` and `helpers`, never from each other. The runner collects every `t_` function, module by module in `MODULES` order and then in the order written, so every test still runs on every pull request.
- To see the first page load's requests, pass `watch=` to `Site.open`: it runs before the page opens. A test that something is never sent needs a control that shows the same listener does catch it (as the count.js test does on pages served as amblebee.com).
- Add a regression assertion for changed behavior, not just a screenshot or a pass message. Prefer fixtures and local state; avoid modifying production or contacting real accounts.
- CI distinguishes content-only pushes from full-test changes. Root docs edits currently fall into the full-test category; no CI rule is changed by the documentation package.

## Pick tests

Run what the change touches while you work; the pull request's CI runs everything (every browser test in Chromium, Firefox and WebKit) and is the gate before merging. Each feature's note in `docs/systems/` names its CSS sections and tests in its Source map.

- **Browser tests need a test-ready site:** the README's Browser Testing block (no `--intake`), not `tools/preview.sh`. Rebuild after changing `site/`, `pages/` or `tools/build_*.py`.
- `SMOKE_FILE=votes,stamps python tools/smoke_test.py` runs every test in those modules of `tools/smoke/`. An unknown module name, or a choice that leaves no tests, stops with an error.
- `SMOKE_ONLY=<word> python tools/smoke_test.py` runs the tests whose name contains the word (`stamp`, `profile`, `vote`, `plan`, `fieldnotes`, `search`, `filter`, `notice`, `done`, `photo_card`). Used alone it behaves as it always has (no match runs 0 tests). Both can be set: `SMOKE_FILE=profiles SMOKE_ONLY=link`. List names with `grep -n "^def t_" tools/smoke/*.py`.

| Module (`tools/smoke/`) | Covers |
|---|---|
| `home_search` | home page, Search and its scopes, old list addresses, filters, the homepage sheet, sliding toggles |
| `reveal_share` | picks without a ZIP, the note card and letter, reveal and mission view, sharing, zero results, ZIP and units, 404 |
| `places_nav_pages` | time of day, city search and location, filters in the address, header and phone menus, footer, idea pages, FAQ, built pages load |
| `forms` | Suggest, the mission builder, Report, Contact, Status |
| `mark_done` | Mark done, Not for us, Save for later, Planned and Saved chips, rolls, the hide-done filter, profile prompts around Mark done |
| `photo_cards` | After the adventure photo cards |
| `profiles` | starting and opening a profile, sync, storage, sign out with unsent changes, notes lock, profile links, backup code |
| `stamps` | stamp rules, new stamps, the stamp book, stamp settings |
| `plans` | Add to calendar, calendar files, My plans, Someday, Did you go?, Planned Ahead, plan sync |
| `profile_page` | Your profile: profile button, no-profile page and nudge, sign out, local delete, PIN and devices, Messages, forms' sign-in |
| `votes` | votes with friends |
| `toolbars_packs` | header on one line, Start mission bar, list toolbar, pack page filters and distance |
| `contribute` | Contribute polls, contribution stamps, vote-ended notice, feedback after a thumb |
| `privacy_reach` | which pages may call Intake, local previews, count.js, profile tabs |
| `fieldnotes` | Field notes |
| `maps` | the state map, scripted scrolls and reduced motion, the map from the keyboard |
| `errors` | error handling: failed sends, retries kept once, late errors, profile sync retries |
| `packs` | pack maturity tiers |
| `notice` | the site notice (planned maintenance) |

| You changed | Run locally |
|---|---|
| A mission or pack YAML | `python tools/check_missions.py`, `python tools/check_packs.py --strict`, `python tools/check_pins.py` |
| The mission checker or the contributor file check | `python tools/test_checker.py`, `python tools/test_pr_files.py` |
| The Mission Manager | its four tests in `tools/mission_management/` (`safety_test.py`, `history_test.py`, `search_test.py`, `linkcheck_test.py`) |
| A page, script or `tools/build_pages.py` | the test-ready build, then the feature's module (`SMOKE_FILE=`) |
| CSS or anything visible | the feature's module, then `SMOKE_FILE=<module> python tools/contrast_audit.py` (dark and light); `python tools/check_contrast.py` for the color variables |
| A call to Intake | the feature's module; the fake (`tools/smoke/fake_intake.py`) and `tools/fake_intake_routes.json` together ([Intake integration](../systems/intake-integration.md)) |
| Shared code: the smoke harness or fake Intake, `site/js/util.js`, `site/nav.js`, `page()` in `tools/build_pages.py`, shared CSS (header, buttons, pills) | the whole local suite, `python tools/smoke_test.py` |

The full Chromium suite takes about 2.5 minutes. Rerun only what failed while you fix it, and report the commands you actually ran.

## When changing this system

Choose tests using the source map of the affected feature. Report actual commands/outcomes, not assumed coverage. A failing unrelated test still needs disclosure; don't disable it to complete a change.

## Related knowledge

- [Build a fresh site](build.md)
- [Catalog checks](validation.md)

---
Return to the [documentation index](../INDEX.md).
