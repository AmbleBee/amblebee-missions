# Accessibility and inclusive browsing

Use the repository's visual and browser checks as guardrails; do not treat a passing checker as full accessibility certification.

## Source map

- [tools/check_contrast.py](../../tools/check_contrast.py)
- [tools/contrast_audit.py](../../tools/contrast_audit.py)
- [tools/smoke_test.py](../../tools/smoke_test.py): "scripted scrolls respect reduced motion" and keyboard map use are in [tools/smoke/maps.py](../../tools/smoke/maps.py), "toggles slide" in [tools/smoke/home_search.py](../../tools/smoke/home_search.py); `python tools/contrast_audit.py` runs every browser test in dark and light mode
- [site/js/reveal.js](../../site/js/reveal.js)
- [site/js/faq.js](../../site/js/faq.js)
- [site/js/program.js](../../site/js/program.js)
- [site/style.css](../../site/style.css)

## How it works and what to preserve

- Ensure interactive elements have accessible names, keyboard operation, focus indication and predictable focus movement for sheets/dialogs.
- Maintain reduced-motion behavior in reveal animations and avoid relying on motion to communicate the result. The stylesheet's reduced-motion rule doesn't reach a scroll a script asks for, so a scripted smooth scroll uses `AmbleUtil.scrollHow()` (`site/js/util.js`), which jumps instead when less motion is asked for. The smoke test "scripted scrolls respect reduced motion" finds any that don't. The sliding pill of segmented toggles (`AmbleUtil.slidePill()`) glides only without reduced motion; the smoke test "toggles slide" checks both.
- Preserve the static content fallback where features enhance pre-rendered pages (FAQ, program contents, list pages).
- The token-based contrast checker and browser contrast audit cover different surfaces; add coverage when introducing new theme pairings.
- `tools/contrast_audit.py` runs every browser test in dark mode, then light mode, and needs a built `_site` (it says so, and names failed tests, rather than printing an empty report). Both runs should pass all tests with 0 spots; a test that checks a color must accept each mode's value. In dark mode it also flags any light box; the footer's white icon names are its one known exception.
- Keyboard focus rings use the `--focus` token (a deep honey in light mode, honey in dark), never plain `--honey`, which is under 3:1 on the light papers. `check_contrast.py` checks `--focus` at 3:1 on every paper and on `--line`.
- Mission accessibility facts are destination-specific; verify them instead of assuming that a generally accessible website makes a destination accessible.

## When changing this system

Use keyboard-only and mobile checks, reduced motion, light/dark contrast, and representative browser tests. Test actual dialog focus and labels rather than only visual appearance.

## Related knowledge

- [Design conventions](design.md)
- [Testing](../workflows/testing.md)

---
Return to the [documentation index](../INDEX.md).
