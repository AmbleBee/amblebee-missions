# Catalog and content validation

Select validators according to the authored input that changed. CI remains the final complete check.

## Source map

- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
- [tools/check_missions.py](../../tools/check_missions.py)
- [tools/test_checker.py](../../tools/test_checker.py)
- [tools/check_packs.py](../../tools/check_packs.py)
- [tools/check_pins.py](../../tools/check_pins.py)
- [tools/check_numbers.py](../../tools/check_numbers.py)
- [tools/check_copies.py](../../tools/check_copies.py)
- [tools/build_icons.py](../../tools/build_icons.py)
- [tools/build_roadmap.py](../../tools/build_roadmap.py)
- [tools/check_contrast.py](../../tools/check_contrast.py)
- [tools/mission_management/amble_checks.py](../../tools/mission_management/amble_checks.py)

## How it works and what to preserve

Run from the Missions repository root; documented CI commands include:

```sh
python tools/check_missions.py
python tools/test_checker.py
python tools/check_packs.py --strict
python tools/check_pins.py
python tools/check_numbers.py
python tools/build_icons.py
python tools/check_contrast.py
python tools/check_copies.py
python tools/build_roadmap.py
```

- Number gaps may be intentional; the normal number command reports instead of forcing contiguous numbering.
- The shared checker validates catalog shape/relationships. State pin validation and link checking are not substitutes for on-the-ground research.
- Avoid bulk automatic correction of YAML unrelated to the task. An intentionally exempted check needs explicit reason and review.

## When changing this system

Run the relevant commands before offering a publish-ready change, and report which checks were not run. If changing check rules, create tests with positive/negative fixtures and verify the standalone manager uses the same rules.

## Related knowledge

- [Shared checker](../systems/mission-catalog.md)
- [Research](../standards/mission-quality.md)

---
Return to the [documentation index](../INDEX.md).
