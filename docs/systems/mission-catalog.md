# Mission catalog

The mission catalog is the authored source of experiences, organized as individual YAML files in packs. The generated catalog is a public consumer format.

## Source map

- [missions/SCHEMA.md](../../missions/SCHEMA.md)
- [tools/missions_lib.py](../../tools/missions_lib.py)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)
- [tools/build_catalog.py](../../tools/build_catalog.py)
- [tools/check_missions.py](../../tools/check_missions.py)
- [tools/test_checker.py](../../tools/test_checker.py)
- Tests: `python tools/check_missions.py`, `python tools/test_checker.py`, `python tools/check_packs.py --strict`, `python tools/check_numbers.py` (see [validation](../workflows/validation.md))

## How it works and what to preserve

- Use `missions/SCHEMA.md` for field requirements, enumerations, size limits, pack structure and ID conventions. Do not copy the schema into an AI instruction file.
- The checker implementation is in Mission Management's `amble_checks.py`; `missions_lib.py` is a compatibility shim used by the build tools. Keep both editor and build on the shared rules.
- `build_catalog.py` loads the authored files and writes a generated catalog. Never treat generated JSON as the editable source.
- Mission identity is tied to pack/file identifiers; renaming or moving a file can affect links, completed-history references and other consumers.
- Draft visibility and verification metadata matter across build output, cards, routes, packs and program membership. A valid draft is not permission to publish.
- The standalone manager carries a schema copy checked by `tools/check_copies.py`; schema changes require synchronized copies and checker tests.
- `catalog.json` lists `themes` (id, label and `family`) and `theme_families` (id and label) in display order, from `THEMES` and `THEME_FAMILIES` in `amble_checks.py`. Families only group the website's theme chips; `test_checker.py` checks every theme has exactly one. The Mission Manager and Intake's suggestion form still group themes their own way (`THEME_GROUPS` in the manager, `theme_groups` in Intake's schema).
- The Hive (photo frame and AmbleCam's dock, private `amblebee-hive` repository) is the intended downloader of `catalog.json`; the builder's content hash and "Hive never downloads it" exclusions exist for it. The Hive's current code still reads its own separate YAML catalog, so compatibility with this output is not yet tested. See the Hive's `docs/systems/mission-catalog.md` before changing the output shape.

## When changing this system

Read the actual schema and shared checker before editing fields or changing the output contract. Run `python tools/check_missions.py`, `python tools/test_checker.py`, `python tools/check_copies.py` and relevant pack/pin checks. Test website consumers and Intake's builder API if the shape changes.

## Related knowledge

- [Pack model](mission-packs.md)
- [Editing and validation](mission-manager.md)
- [Checks](../workflows/validation.md)
- Hive catalog consumer: the Hive repository's documentation index (`amblebee-hive`, `docs/INDEX.md`)

---
Return to the [documentation index](../INDEX.md).
