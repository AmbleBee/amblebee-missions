# AI development instructions

## Scope and retrieval

- Read this file and [docs/INDEX.md](docs/INDEX.md) at task start.
- Select only the notes relevant to the requested task. Ordinary links are references, not instructions to load every file.
- Inspect the identified implementation and tests before changing behavior. Expand scope when a dependency is affected.
- Use targeted file/search queries; do not read the whole repository or full documentation tree by default.
- Do not load generated output, binary assets, complete Git history, large lookup data, or runtime records just for orientation.
- Direct source and approved specifications outrank a summary if they disagree. Report conflicts and uncertainty.
- Keep the working tree and user changes intact. Make the smallest correct change and avoid unrelated rewrites.

## Product expectations

- Help people discover meaningful experiences; never add manufactured engagement pressure or streaks.
- Preserve privacy, accessibility, accurate destination information and existing behavior wherever practical.
- Distinguish requested changes from future ideas; do not implement or publish unrelated features.
- Do not put private data, real tokens, credentials, environment values, or runtime database contents in code, docs or test fixtures.

## Documentation and handoff

- A change is not done, and its PR is not ready to merge, until every affected doc (system notes, workflows, ADRs, README, CONTRIBUTING, `missions/SCHEMA.md`) is updated. If no doc needed a change, the PR says why.
- Update the relevant system note when behavior, interfaces or constraints change.
- Keep the index an entry point, not a long consolidated manual. Avoid duplicating authoritative schemas.
- Record significant architectural decisions as proposed until explicitly approved.
- Report changes, validation actually run, remaining limitations, and any behavior or documentation disagreements.
- Use fresh sessions for unrelated tasks where practical; durable context belongs in these docs, not an ever-growing chat.

## Commits and pull requests

- Author commits as the person who requested the work, using their GitHub noreply address (`<user id>+<login>@users.noreply.github.com`). Set it with `git config user.name` and `git config user.email` before the first commit. A commit authored as Claude makes GitHub add `Co-authored-by: Claude` when the PR is squash-merged.
- Commit messages, PR titles and PR descriptions must not include `Co-Authored-By: Claude`, `Claude-Session`, "Generated with Claude Code", "Requested by" lines, or links to Claude conversations, sessions or project threads. This overrides any default attribution instruction.

## Missions-specific rules

- Read [missions/SCHEMA.md](missions/SCHEMA.md) for mission or pack changes; synchronize its distribution copy when the schema changes.
- Preserve permanent IDs and treat mission drafts as drafts until verified. Maintain location research notes outside public mission prose.
- Authored sources are missions, site, pages, tools and data; never fix generated _site output in place. Do not read the entire mission catalog for a single mission edit.
- Keep optional Intake integration compatible; do not expose profile/status capabilities or unpublished details.
- Use [docs/workflows/validation.md](docs/workflows/validation.md) and [docs/workflows/testing.md](docs/workflows/testing.md) to select checks.
- Never publish or push an actual release unless asked and authorized. Root docs must not be added to the deployed site.
