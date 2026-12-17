# Mission research and quality

Catalog quality requires editorial verification as well as schema validity. The current schema is the source for exact field constraints.

## Source map

- [missions/SCHEMA.md](../../missions/SCHEMA.md)
- [CONTRIBUTING.md](../../CONTRIBUTING.md)
- [pages/safety.html](../../pages/safety.html)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)
- [tools/check_pins.py](../../tools/check_pins.py)
- [tools/check_numbers.py](../../tools/check_numbers.py)
- [tools/check_missions.py](../../tools/check_missions.py)
- [tools/mission_management/linkcheck.py](../../tools/mission_management/linkcheck.py)

## How it works and what to preserve

- A mission's description covers what a visitor does and experiences; its about field explains the place's distinctive history, features or reason to visit. Do not use either for internal QA notes.
- Keep drafts marked as such until independently verified. Founder drafting convention: `draft: true` with no inline comment; draft coordinates retain `# APPROX: set at the entrance before publishing`. Research notes stay outside public mission prose.
- Verify practical arrival coordinates, access, appropriate season, location rules, safety restrictions, destination identity and source links. The offline pin checker cannot prove real-world access. It also refuses a place-based pack whose `region` isn't a US state name (it would otherwise skip that pack's pins), and the mission checker refuses a live mission with both `kids` and `min_age`.
- Use schema cost tiers and check-ahead cues instead of hard-coded volatile prices/hours in prose; verify conditions at visit time. Keep research source details in an accompanying note.
- Permanent mission identifiers matter. Use the number tool, preserve existing stable IDs, validate kid-specific requirements where applicable and do not suppress a check just to make a draft pass.

## When changing this system

Read the schema directly; use the official destination source plus reliable corroboration, and run the mission, pack and pin checks. A human should approve publication when safety/location uncertainty remains.

## Related knowledge

- [Canonical schema](../systems/mission-catalog.md)
- [Validation tools](../workflows/validation.md)

---
Return to the [documentation index](../INDEX.md).
