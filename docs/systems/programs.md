# AmbleBee programs

A program is an editorial collection with a public page and selected missions. The program authoring workflow is in Intake.

## Source map

- [tools/build_programs.py](../../tools/build_programs.py)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)
- [tools/build_pages.py](../../tools/build_pages.py)
- [site/js/program.js](../../site/js/program.js)
- [missions/SCHEMA.md](../../missions/SCHEMA.md)
- CSS: [site/style.css](../../site/style.css), sections "Programs (tools/build_programs.py" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: no browser tests yet

## How it works and what to preserve

- `build_programs.py` makes program pages from published program documents when present. The builder is called by the site build and may also be used as a preview by Intake.
- The shared checker parses and verifies program metadata and references; mission membership and eligibility must use the actual catalog rules.
- `program.js` handles program, missions and read-more tabs and follows section anchors. Keep meaningful content usable with JavaScript unavailable.
- The source includes the program engine; the existence of a planned program does not itself mean its page or every mission is published.
- Do not publish unapproved collaborator attribution or destinations merely because a program draft exists.

## When changing this system

Validate program content and membership together with the catalog. Compare preview with generated site output. Check deep links/tab behavior and avoid exposing an unpublished program.

## Related knowledge

- [Member missions](mission-catalog.md)
- [Publication](../workflows/publishing.md)

---
Return to the [documentation index](../INDEX.md).
