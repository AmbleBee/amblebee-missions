# Content publishing and deployment

Publishing is an approved change to authored inputs followed by a successful site build, not simply saving a draft.

## Source map

- [CONTRIBUTING.md](../../CONTRIBUTING.md)
- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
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
- The deployment is a generated site artifact; keep docs, credentials, working data and research notes out of the published output.
- A commit or successful push is not proof the public site has deployed. Check the Actions outcome and relevant visitor-facing page.

- A PR isn't ready to merge until the docs it affects (system notes, workflows, ADRs, README, CONTRIBUTING, `missions/SCHEMA.md`) are updated in the same PR, or the PR says why none needed to change. Since merging to `main` deploys the site, this is checked before merge, not after.

## When changing this system

Do not automatically push or publish as part of an unrelated task. Run validations, inspect exactly what is being changed, confirm authorization and observe CI before declaring the site updated.

## Related knowledge

- [Pre-publish validation](validation.md)
- [Tests](testing.md)

---
Return to the [documentation index](../INDEX.md).
