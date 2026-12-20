# Frontend and build conventions

Use the existing lightweight static architecture unless a specific architectural change is agreed.

## Source map

- [README.md](../../README.md)
- [tools/build_pages.py](../../tools/build_pages.py)
- [site/index.html](../../site/index.html)
- [site/js/util.js](../../site/js/util.js)
- [site/js/core.js](../../site/js/core.js)
- [site/style.css](../../site/style.css)
- [tools/smoke_test.py](../../tools/smoke_test.py) and its test modules in [tools/smoke/](../../tools/smoke/__init__.py)

## How it works and what to preserve

- Choose the feature's existing file before creating a new global helper. Preserve shared public symbols and deferred script order; avoid introducing a bundler/framework for a small change.
- Build from authored source and templates. Never patch generated files to fix a persistent problem.
- Treat mission/user-facing text as data. Prefer safe DOM construction with existing helpers; do not introduce unescaped HTML interpolation for untrusted values.
- Keep Python tooling and browser logic consistent with the checker and catalog contract. Use the repository's documented dependencies and existing tests.
- Avoid broad formatting-only rewrites; preserve comments, behavior and source attribution when making narrow fixes.
- `site/style.css` stays one file. Put new rules in their subject's section (its contents comment at the top lists them), not at the end of the file, and add a contents line for a new subject. `tools/build_pages.py` stays one file too, with its own contents comment; keep both lists in step when adding a section or table.

## When changing this system

Run targeted checks, inspect diffs, and extend tests for changed behavior. A dependency or new storage design requires a recorded reason and a compatibility review.

## Related knowledge

- [Site architecture](../architecture.md)
- [Test selection](../workflows/testing.md)

---
Return to the [documentation index](../INDEX.md).
