# Content publishing and deployment

Publishing is an approved change to authored inputs followed by a successful site build, not simply saving a draft.

## Source map

- [CONTRIBUTING.md](../../CONTRIBUTING.md)
- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
- [.github/workflows/mission-pr-files.yml](../../.github/workflows/mission-pr-files.yml) and [tools/check_pr_files.py](../../tools/check_pr_files.py) (tests: [tools/test_pr_files.py](../../tools/test_pr_files.py))
- [.github/PULL_REQUEST_TEMPLATE.md](../../.github/PULL_REQUEST_TEMPLATE.md)
- [tools/build_catalog.py](../../tools/build_catalog.py)
- [tools/build_pages.py](../../tools/build_pages.py)
- [README.md](../../README.md)
- [missions/SCHEMA.md](../../missions/SCHEMA.md)

## How it works and what to preserve

- Review draft metadata and verification evidence. The mission manager can prepare content but does not make a local save live.
- Intake's authorized Publish operation or a reviewed Git change updates this repository. Follow the permanent identity and schema constraints.
- The Pages workflow validates and builds on pushes to main, pull requests and scheduled/manual checks. Full browser testing is conditional for ordinary content-only pushes, and PRs are fully tested.
- The PR template's *Intake Compatibility* section asks whether the change touches anything Intake calls or reads (mission files and `SCHEMA.md`, the checkers, Mission Management, the roadmap, Field Notes, programs, the site notice, the site's API code). If it does, the PR links the matching Intake PR and says which merges first; see [Intake integration](../systems/intake-integration.md#changing-an-api-call).
- **Contributor pull requests change mission files only (SEC-3).** A pull request from someone without write access may only add, change or remove `missions/<pack>/<name>.yaml`. Anything else, including a pack's `pack.yaml`, `missions/SCHEMA.md`, the template, tools, site code and workflows, fails the commit status **Mission PR files**. Maintainers (write, maintain or admin on this repository) pass whatever they change, so there are no labels or branch names to remember. Bots and anyone GitHub can't confirm count as contributors.
- That status comes from `mission-pr-files.yml`, a `workflow_run` workflow that GitHub always runs from `main`, so a pull request can't edit the check to let itself through. It starts when `pages.yml` ("Missions website") is asked to run for a pull request, and compares the pull request's commits without running any of them. If the two workflow names drift apart, or a pull request deletes `pages.yml`, the status never arrives and nothing merges: fail closed, by design. `pull_request_target` isn't used because GitHub blocks it on public repositories by default (Dec 2026).
- The check only blocks merges once the ruleset below is on. Intake's Publish pushes straight to `main` with its deploy key, so the deploy key must stay on the bypass list.
- The deployment is a generated site artifact; keep docs, credentials, working data and research notes out of the published output.
- A commit or successful push is not proof the public site has deployed. Check the Actions outcome and relevant visitor-facing page.

- A PR isn't ready to merge until the docs it affects (system notes, workflows, ADRs, README, CONTRIBUTING, `missions/SCHEMA.md`) are updated in the same PR, or the PR says why none needed to change. Since merging to `main` deploys the site, this is checked before merge, not after.

### Ruleset for `main` (set up by an admin)

Rulesets are free on public repositories. GitHub → **amblebee-missions → Settings → Rules → Rulesets → New ruleset → New branch ruleset**:

1. **Ruleset name:** `main: contributor pull requests`. **Enforcement status:** Active.
2. **Bypass list → Add bypass:** *Repository admin* (Role) and *Deploy keys*, both **Always allow**. Deploy keys is what lets Intake keep publishing; admin lets a maintainer merge an outside code change they've reviewed.
3. **Target branches → Add target → Include default branch.**
4. **Rules:** keep *Restrict deletions* and *Block force pushes* ticked. Tick **Require status checks to pass**, then **Add checks**, type `Mission PR files` and pick it with the **GitHub Actions** source. Leave *Require branches to be up to date* off.
5. **Create.**

GitHub only suggests checks it has seen recently, so if `Mission PR files` isn't offered yet, open any pull request after this workflow is on `main`, then add it. To confirm: a maintainer's pull request shows **Mission PR files** passing, and a direct push from Intake's Publish still goes through.

## When changing this system

Do not automatically push or publish as part of an unrelated task. Run validations, inspect exactly what is being changed, confirm authorization and observe CI before declaring the site updated.

## Related knowledge

- [Pre-publish validation](validation.md)
- [Tests](testing.md)

---
Return to the [documentation index](../INDEX.md).
