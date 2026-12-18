# Local history and optional profiles

Website history is local-first. Optional profiles synchronize history and settings with Intake; profile behavior is distinct from staff administration.

## Source map

- [site/js/done.js](../../site/js/done.js)
- [site/js/profile.js](../../site/js/profile.js)
- [site/js/me.js](../../site/js/me.js)
- [site/js/current.js](../../site/js/current.js)
- [site/js/qr.js](../../site/js/qr.js)
- [site/js/metabs.js](../../site/js/metabs.js): the profile tabs' counts (Plans: dated plans to come; Saved for later) and Messages dot, and on phones scrolling the current tab into view
- [tools/build_pages.py](../../tools/build_pages.py): `ME_TABS` builds the profile tabs (Stamps, Plans, Saved for later, Messages, Votes, Settings); each `me-*` page is also listed in `INFO_PAGES`, `WIDE_PAGES`, `NOINDEX_PAGES`, `PAGE_PATHS` and `CARD_EYEBROW`
- [site/nav.js](../../site/nav.js): the profile menu (My plans, Saved for later, Messages, Voting, ...)
- [site/js/home-notes.js](../../site/js/home-notes.js)
- [site/js/photocard.js](../../site/js/photocard.js)
- [pages/me.html](../../pages/me.html)
- [pages/me-settings.html](../../pages/me-settings.html)
- [pages/me-plans.html](../../pages/me-plans.html) and [pages/me-saved.html](../../pages/me-saved.html) (their lists are in `plans.js`, see [planning](planning.md))
- [tools/smoke_test.py](../../tools/smoke_test.py)

## How it works and what to preserve

- `done.js` manages completions, current mission, plans, settings, local persistence and backup/import. Completions carry mission snapshots used by stamps. Avoid breaking persisted record compatibility.
- `profile.js` handles creation/opening, optional recovery, device/PIN state and incremental sync. The browser keeps sensitive profile credentials and uses the API; personal notes are encrypted client-side before being sent.
- What the notes lock promises (privacy page, FAQ, `me.js`): a copy of the database or a backup can't be read. It does not promise that AmbleBee couldn't read notes, because the profile key that derives the lock is also the sign-in credential sent to Intake on every sync, and the recovery-email lock (PBKDF2 of the address) is only as strong as the address is hard to guess. Keep visitor-facing copy within that; a stronger promise needs a separate secret that never reaches the server, and a design review.
- The Mark done box (`box()` and `entry()` in `done.js`, `.done-*` in `site/style.css`), once a mission is done, is the Tidy tray ([design](../standards/design.md)): the newest time fills it, with "Done on [day]" as the title line (the date field, still labelled "Day you did it" for screen readers), Make a photo card, any new stamp, How was it? and "We did this one as a date" in one band, the feedback box after a thumb, Not for us after a thumbs down, the personal note, then Mark done again, See your profile and that time's Remove. Earlier times are collapsed rows under it ("The time before" / "Earlier times"), each opening to its own day, photo card, rating, note and Remove. Marking done moves focus to the Done heading; changing a day so the time is no longer the newest opens its row so focus stays on it.
- Each completion (in the Mark done box and in Your missions) has a **Make a photo card** button ([photo cards](photo-cards.md)). The photo is never stored or synced; the only record it can change is that completion's `done_at`, and only after the visitor answers Yes.
- Not for us and Save for later (`marks()` in `done.js`): a red X and a gold star at the bottom of every mission and popup, each with a hover title, a small word beside it on screens wider than 600px (read aloud on phones), and a `role=status` line under the row saying what the tap did on every screen size. Save for later is a plan with no day (`day: ""`), so it syncs, backs up and imports with plans and needs no Intake change; it's listed on its own profile tab, Saved for later (`/me/saved/`), not in My plans. Keeping it a plan is a choice for now (Max, Dec 2026): it can become its own list when a companion's profile link is designed. The two exclude each other: setting one clears the other. Cards show a gold-star "Saved" chip, or a "Planned Sat" chip for the soonest dated plan to come (Planned wins), beside Done.
- `me.js` renders the profile and settings views, including backup, security and recovery controls. `current.js` shows the active mission and photo/activity progress.
- `qr.js` makes a QR code from the profile link; treat that link as sensitive. Never paste real profile keys, links or personal notes into docs, logs or test fixtures.
- The frontend must tolerate local-only users, API downtime and retries; sync must preserve intentional removals and not overwrite unrelated newer state.
- If the browser refuses a save (storage full or switched off), `done.js` keeps the newest copy in memory for the rest of the tab, reads from it instead of the older stored copy, and shows a one-time warning bar. `done.js` runs once per page even when `current.js` loads it too, so there is only one in-memory copy.
- Switching to another profile or signing out wipes this device's copy, so `profile.js` first tries to send anything waiting (`settle()`). If something still hasn't reached the profile (offline, a PIN not entered, locked notes), `open()` and `signOut()` change nothing and report it; the visitor has to confirm a second time (`open(key, true)` / `signOut(true)`) to go ahead and lose those changes.

## When changing this system

For record shape changes inspect `done.js`, `profile.js` and the Intake profiles implementation and tests. Test offline use, export/import, multiple devices, recovery, deletion, and note handling with synthetic data. Don't call a live API to test a real visitor account.

Adding or renaming a profile tab: update `ME_TABS` and the page lists in `build_pages.py`, the profile menu in `nav.js`, `metabs.js` if the tab shows a count (it finds tabs by `data-tab`, the first word of the label), and the smoke tests `t_profile_pages_share_tabs` and `t_profile_menu`.

## Related knowledge

- [Completions and stamps](achievements.md)
- [Plan state](planning.md)
- [API boundary](intake-integration.md)
- [Photo cards](photo-cards.md)

---
Return to the [documentation index](../INDEX.md).
