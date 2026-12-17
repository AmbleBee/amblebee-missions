# Local build and site generation

The repeatable website output is produced by repository tools and GitHub Actions. Work from source inputs.

## Source map

- [README.md](../../README.md)
- [tools/preview.sh](../../tools/preview.sh)
- [.github/workflows/pages.yml](../../.github/workflows/pages.yml)
- [tools/build_catalog.py](../../tools/build_catalog.py)
- [tools/build_pages.py](../../tools/build_pages.py)
- [tools/build_icons.py](../../tools/build_icons.py)
- [tools/build_roadmap.py](../../tools/build_roadmap.py)
- [tools/build_cards.py](../../tools/build_cards.py)
- [tools/serve.py](../../tools/serve.py)

## How it works and what to preserve

1. Use a local development checkout, install the documented dependency and run `bash tools/preview.sh` for the normal preview flow (README documents port 8811).
   The preview never talks to the live Intake: it builds with `build_pages.py --intake off`, so forms, counts and profile sync stay on the preview server and show their "not available" state. `INTAKE=http://127.0.0.1:8000 bash tools/preview.sh` points it at a local Intake instead (that Intake needs `ALLOWED_ORIGINS=http://localhost:8811`). CI builds without `--intake`, so the deployed site always uses the live one.
2. Validators check catalog, roadmap, packs, pins, icons, contrast and distribution copies. The build creates `_site/` by copying `site/` and writing generated catalog, roadmap, page and icon outputs plus lookup data.
3. CI creates share images in a later job. A website preview need not recreate every publishing artifact manually for a narrow change, but the full pipeline owns release output.
4. Do not commit or edit generated output as the canonical change. A root-level `docs/` does not need to be put into the public site copy.

## When changing this system

Use the same authored files and command arguments as CI whenever reproducing a build defect. Record failure output succinctly. If changing outputs, confirm the consumers and that public deployment excludes private files.

## Related knowledge

- [Checks](validation.md)
- [CI release](publishing.md)

---
Return to the [documentation index](../INDEX.md).
