# AmbleBee Missions — documentation index

Read this index to select knowledge for a task, **not to expand every link into context**. Start with one or two relevant notes, then inspect their named source files and tests. Follow additional dependencies only when the change crosses them. All source paths refer to the repository this index lives in unless explicitly identified as cross-repository.

Source of truth: the code on `main`, together with authoritative schemas and approved specifications. These notes summarize it; when they disagree, the source wins and the note should be updated.

## Orientation

- [Website architecture](architecture.md) — Site layout, dependencies, data flow, entry points.
- [AmbleBee product principles](principles.md) — Product direction, values, feature decisions.

## Systems

- [Mission catalog](systems/mission-catalog.md) — YAML schema, mission IDs, catalog.json, draft behavior.
- [Discovery, filtering and mission reveal](systems/mission-discovery.md) — Search page (/search/, All, Missions, Field notes scopes, local index), Every state card, filter chips, roll, browsing, zero results, sort, distance.
- [Mission packs and collections](systems/mission-packs.md) — State packs, regions, pack counts, pack tiers, collections, Amble Anywhere.
- [Mission Manager](systems/mission-manager.md) — Local editor, dashboard, YAML save, coverage, link check, drafts.
- [Maps and location](systems/maps.md) — State map, pins, ZIP/city lookup, distance, tier display.
- [Local history and optional profiles](systems/profiles.md) — Completions, local data, profile tabs, Not for us and Save for later marks, profile links, sync, recovery, preferences, devices, feedback.
- [After the adventure photo cards (BETA)](systems/photo-cards.md) — Make a photo card from a done mission: crop, four shapes, stays on the device.
- [Achievements and stamp book](systems/achievements.md) — Stamp computation, permanent milestones, planned ahead, gift stamps.
- [Voting and polls](systems/voting.md) — Friends votes, official polls, outcomes, share links.
- [Mission planning and calendars](systems/planning.md) — Current mission, date/time, My plans, Saved for later (plans with no day), calendar export, reminders, plan completion.
- [Field Notes website](systems/fieldnotes.md) — Blog rendering, published posts, tags, photos, static pages.
- [AmbleBee programs](systems/programs.md) — After Dark, program pages, membership, program tabs.
- [Intake integration boundary](systems/intake-integration.md) — Forms, public API, status, profile messages, optional service, shared contracts.
- [Public roadmap and status](systems/roadmap.md) — Bee Trail, roadmap YAML, releases, notices.

## Standards

- [Frontend and build conventions](standards/coding.md) — Shared globals, module boundaries, safe rendering, Python, dependency changes.
- [Interface design conventions](standards/design.md) — Visual language, mobile layout, readability, cards, light/dark.
- [Accessibility and inclusive browsing](standards/accessibility.md) — Keyboard, screen readers, motion, contrast, fallback content.
- [Mission research and quality](standards/mission-quality.md) — Drafts, last checked, safety, location, links, mission prose.
- [Website data and privacy](standards/privacy.md) — Analytics, location, GPC, optional profiles, consent, sharing.

## Workflows

- [Local build and site generation](workflows/build.md) — Preview, catalog/build scripts, assets, generated site.
- [Catalog and content validation](workflows/validation.md) — Schema checks, pin check, pack check, numbers, icons, copies.
- [Frontend and mission tests](workflows/testing.md) — Browser smoke tests, contrast, manager tests, targeted regression, Pick tests (what to run for a change).
- [Content publishing and deployment](workflows/publishing.md) — CI, GitHub Pages, PR, publish from Intake.

Finding code fast: each system note's Source map names its files, CSS sections and tests (the browser tests are modules in `tools/smoke/`, listed in the testing note). `site/style.css` and `tools/build_pages.py` open with a contents comment listing what to grep for.

## Decisions

- [Architecture decision records](decisions/INDEX.md) — Why a significant decision was made; proposed architecture or policy.

## Existing authoritative references

- [Mission schema](../missions/SCHEMA.md) — exact field constraints and pack format.
- [README](../README.md) — local commands and product overview.
- [Contributing](../CONTRIBUTING.md) — contributions and mission review.
- [Pages workflow](../.github/workflows/pages.yml) — actual CI and build/deploy behavior.
- Cross-repository API/publishing: coordinate with Intake's documentation index where available. The public-facing caller is not the API authority.
- Cross-repository device: the Hive (photo frame and AmbleCam's dock) has its own documentation index in `amblebee-hive`. Coordinate catalog output changes with it.

## Maintenance

Update the affected note when behavior or boundaries change. Remove stale statements rather than appending conflicting history. Record significant decisions in the decision log. If documentation disagrees with code, verify the intended behavior and report the disagreement; do not silently rewrite implementation to match a summary.
