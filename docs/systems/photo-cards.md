# After the adventure: photo cards (BETA)

"Make a photo card" puts a visitor's own photo in an AmbleBee card for a mission they've done, to keep or share. It is a beta: the title and buttons carry a BETA tag while it's being tested.

## Source map

- [site/js/photocard.js](../../site/js/photocard.js) — the dialog, crop, the four looks and the download/copy/share
- [site/js/done.js](../../site/js/done.js) — the button on each time a mission was done (the Mark done box)
- [site/js/me.js](../../site/js/me.js) — the button on each completion in Your missions
- [site/style.css](../../site/style.css) — "Make a photo card" section, `.beta-tag`
- [tools/build_pages.py](../../tools/build_pages.py), [site/index.html](../../site/index.html), [pages/me.html](../../pages/me.html) — where the script loads
- Tests: [photo_cards.py](../../tools/smoke/photo_cards.py), `SMOKE_FILE=photo_cards` (`t_photo_card_*`)

## How it works and what to preserve

- **The photo never leaves the device.** It is read from the picked file, shrunk to a working copy (3,200 px long edge), drawn on a canvas and handed back as a download (JPEG), a copy (PNG, computers) or the share sheet (phones). Nothing is uploaded, stored in the browser, synced to a profile or sent to Intake, and closing the dialog drops it. Re-drawing the pixels drops the photo's location data. The dialog says so under the buttons; keep that line true. A test checks that no POST/PUT goes out while a card is made.
- No address or coordinates on a card (unlike Save as image, which is for planning). The optional line is typed fresh for the card, up to 80 characters; it is never filled from the personal note, which the site promises is "just for you".
- Each shape keeps its own look (no look picker yet): Portrait 4:5 (1080×1350) ticket stub, Landscape 3:2 (1620×1080) paper frame with a round seal, Square 1:1 (1080×1080) full-bleed photo with a postage stamp, Story 9:16 (1080×1920) taped polaroid plus ticket, with the top 250 px and bottom 300 px left clear for Instagram's buttons.
- Stamps, seals and stubs show the mission's **pack icon** (from `icons.json`, via the pack's `icon`); the hive appears only in the "AmbleBee Missions" wordmark. Mission number, pack name and icon come from `catalog.json`; a completion for a mission no longer in the catalog still makes a card, with a compass icon and no number.
- Text over a photo always sits on a see-through walnut band (78%, with the photo blurred behind it where the browser supports canvas filters), so white text passes 4.5:1 even over a white photo. Cards always use the light palette.
- Crop: drag, pinch, mouse wheel, the slider and +/− buttons, arrow keys (Shift for bigger steps) and +/− keys on the focused preview. Zoom never goes below the photo filling its frame; **Fit whole photo** is the only way to see all of it (the gaps are oat paper). Center, Reset and Change photo are beside it.
- "When did you go?" starts at the completion's day; **Show on card** (on by default) hides it. Choosing another day asks Yes/No whether to change the completion too; only Yes calls `AmbleDone.update(rid, { done_at })`, which keeps the time of day and syncs to a profile like any other edit. No changes only the card.
- Nothing is counted: no analytics event for opening, saving or sharing a card.

## When changing this system

Test with made-up images only (the smoke tests build one in code); never commit real photos. Check every shape at both phone and computer widths, long mission names, a missing line and a hidden date, and the white-photo case for band contrast. Any change that would send, keep or sync the photo, or count card use, needs explicit approval and updates to the privacy page and [privacy standard](../standards/privacy.md) first.

## Related knowledge

- [Completions](profiles.md)
- [Save as image](mission-discovery.md) (`site/js/image.js`), whose look and helpers this follows
- [Privacy](../standards/privacy.md)

---
Return to the [documentation index](../INDEX.md).
