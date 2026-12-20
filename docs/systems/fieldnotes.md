# Field Notes website

Field Notes are authored in Intake and exported to the static website. Generated pages and live API enhancement work together.

## Source map

- [data/fieldnotes/posts.json](../../data/fieldnotes/posts.json)
- [pages/fieldnotes.html](../../pages/fieldnotes.html)
- [site/js/fieldnotes.js](../../site/js/fieldnotes.js)
- [site/js/fn-route.js](../../site/js/fn-route.js)
- [tools/build_fieldnotes.py](../../tools/build_fieldnotes.py)
- [tools/build_pages.py](../../tools/build_pages.py)
- [pages/404.html](../../pages/404.html)
- CSS: [site/style.css](../../site/style.css), sections "Field notes, the blog:" (through "a post's summary and dates"), "Field notes: a post's series" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [fieldnotes.py](../../tools/smoke/fieldnotes.py), `SMOKE_FILE=fieldnotes`

## How it works and what to preserve

- Intake exports published post text and selected media to `data/fieldnotes/`; `build_fieldnotes.py` writes real pages via the main build. This keeps page routes readable by search engines and supports a static reading experience. The same built posts (title, summary, topics, series, card) are what the Search page's All and Field notes scopes search ([discovery](mission-discovery.md)); no Intake call.
- `fieldnotes.js` renders list and post UI, tags, series context, media and dynamic interactions. A fallback route helps handle links before the new deploy finishes.
- Accessibility: picking a topic redraws the chips when the posts arrive, and the chip that had focus gets it back. Without JavaScript the built list page has no busy marker and no dead controls: the sort button is `hidden` until `fieldnotes.js` shows it (smoke test "fieldnotes list without javascript").
- The live API supplies current enhancements such as feedback; don't assume all article information is continuously fetched only from the backend.
- Drafts and private editorial data must not enter the published export. Preserve canonical paths, public-only metadata and graceful fallback.

## When changing this system

Check the generated list and at least one post, series/tag links, broken or delayed media, and reading with Intake unavailable. For export shape or publish timing, review Intake's `fieldnotes.py` and `fnsite.py` too.

## Related knowledge

- [Static generation](../workflows/build.md)
- [Publishing boundary](intake-integration.md)

---
Return to the [documentation index](../INDEX.md).
