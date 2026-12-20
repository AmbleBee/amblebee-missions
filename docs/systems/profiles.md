# Local history and optional profiles

Website history is local-first. Optional profiles synchronize history and settings with Intake; profile behavior is distinct from staff administration.

## Source map

- [site/js/done.js](../../site/js/done.js)
- [site/js/profile.js](../../site/js/profile.js)
- [site/js/me.js](../../site/js/me.js)
- [site/js/current.js](../../site/js/current.js)
- [site/js/qr.js](../../site/js/qr.js)
- [site/js/metabs.js](../../site/js/metabs.js): the profile tabs' counts (Plans: dated plans to come; Saved for later) and dots (honey on Plans for a plan to check and on Votes for an ended vote not looked at; red on Messages for a reply), and on phones scrolling the current tab into view
- [tools/build_pages.py](../../tools/build_pages.py): `ME_TABS` builds the profile tabs (Stamps, Plans, Saved for later, Messages, Votes, Settings); each `me-*` page is also listed in `INFO_PAGES`, `WIDE_PAGES`, `NOINDEX_PAGES`, `PAGE_PATHS` and `CARD_EYEBROW`
- [site/nav.js](../../site/nav.js): the header's profile button (a plain link to /me/; solid sage with a profile) and its dot
- [site/js/home-notes.js](../../site/js/home-notes.js)
- [site/js/photocard.js](../../site/js/photocard.js)
- [pages/me.html](../../pages/me.html)
- [pages/me-settings.html](../../pages/me-settings.html)
- [pages/me-plans.html](../../pages/me-plans.html) and [pages/me-saved.html](../../pages/me-saved.html) (their lists are in `plans.js`, see [planning](planning.md))
- CSS: [site/style.css](../../site/style.css), sections "and the Your missions page" (Mark done), "earlier times:", "The marks at the bottom right", "---- profiles (site/js/profile.js)", "start-a-profile steps", "Your profile: the shared top with tabs", "Your profile without a profile", "the Sign out confirm" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [profiles.py](../../tools/smoke/profiles.py), [profile_page.py](../../tools/smoke/profile_page.py), [mark_done.py](../../tools/smoke/mark_done.py); `SMOKE_ONLY=profile`

## How it works and what to preserve

- `done.js` manages completions, current mission, plans, settings, local persistence and backup/import. Completions carry mission snapshots used by stamps. Avoid breaking persisted record compatibility.
- `profile.js` handles creation/opening, optional recovery, device/PIN state and incremental sync. The browser keeps sensitive profile credentials and uses the API; personal notes are encrypted client-side before being sent.
- What the notes lock promises (privacy page, FAQ, `me.js`): a copy of the database or a backup can't be read. It does not promise that AmbleBee couldn't read notes, because the profile key that derives the lock is also the sign-in credential sent to Intake on every sync, and the recovery-email lock (PBKDF2 of the address) is only as strong as the address is hard to guess. Keep visitor-facing copy within that; a stronger promise needs a separate secret that never reaches the server, and a design review.
- The Mark done box (`box()` and `entry()` in `done.js`, `.done-*` in `site/style.css`), once a mission is done, is the Tidy tray ([design](../standards/design.md)): the newest time fills it, with "Done on [day]" as the title line (the date field, still labelled "Day you did it" for screen readers), Make a photo card, any new stamp, How was it? and "We did this one as a date" in one band, the feedback box after a thumb, Not for us after a thumbs down, the personal note, then Mark done again, See your profile and that time's Remove. Earlier times are collapsed rows under it ("The time before" / "Earlier times"), each opening to its own day, photo card, rating, note and Remove. Marking done moves focus to the Done heading; changing a day so the time is no longer the newest opens its row so focus stays on it.
- Each completion (in the Mark done box and in Your missions) has a **Make a photo card** button ([photo cards](photo-cards.md)). The photo is never stored or synced; the only record it can change is that completion's `done_at`, and only after the visitor answers Yes.
- Not for us and Save for later (`marks()` in `done.js`): a red X and a gold star at the bottom of every mission and popup, each with a hover title, a small word beside it on screens wider than 600px (read aloud on phones), and a `role=status` line under the row saying what the tap did on every screen size. Save for later is a plan with no day (`day: ""`), so it syncs, backs up and imports with plans and needs no Intake change; it's listed on its own profile tab, Saved for later (`/me/saved/`), not in My plans. Keeping it a plan is a choice for now (Max, Dec 2026): it can become its own list when a companion's profile link is designed. The two exclude each other: setting one clears the other. Cards show a gold-star "Saved" chip, or a "Planned Sat" chip for the soonest dated plan to come (Planned wins), beside Done.
- `me.js` renders the profile and settings views, including backup, security and recovery controls.
- The header's profile button goes straight to Your profile (no popup menu since Dec 2026). Its dot (honey: plans to check or ended votes; red: a reply) shows on the matching tab too, so nothing the old menu showed is lost. Support is Contact in More.
- Your profile without a profile (`layout()`, `buildWelcome()` and `profileBar()` in `me.js`; Max's design, Dec 2026). A prompt, never a gate (see [principles](../principles.md)):
  - **Nothing saved on this device** (no missions, plans, Saved for later, Not for us or list of votes) and no profile: /me/ is a full page with three cards, Start a free profile, Open my profile (link or recovery code; "Lost it?" opens the recovery email form) and Use this device for now. The tabs, the hand line and the empty stamp book step aside (`body.me-welcoming`). "Use local for now" is remembered (`amble.local`), and the page never shows while a profile link is opening (`/me/#<key>`).
  - **Something saved, no profile**: the normal profile with a one-line nudge in the profile bar (Start a free profile, Keep using local, and a "?" toggletip that opens on hover, focus, tap or click; Escape or a tap outside closes it). "Keep using local" keeps the stamp keys held then (`amble.nudge.local`); the nudge comes back only once a stamp not in that list is earned. No timer and no "never show again" for now (Max).
  - **Signed in**: no warnings on the bar, only "Profile link and recovery" and Sign out (the old "add an email" nag is gone).
- Sign out (`outConfirm()` in `me.js`) is one inline confirm, opened from the profile bar on /me/ and from Settings: what this device forgets (only what's really here), the line that votes, feedback and forms already sent stay counted, the no-recovery-email warning with Copy my profile link (only when no recovery email is set, the one place that warning appears), then Sign out (red ring) and Cancel (Escape cancels). The unsent-changes guard below still applies.
- No profile, no Sign out: Settings shows "Delete what's on this device" instead (`deleteLocalSection()`): what goes, step 1 Back up first (download a file or copy a code), step 2 a tick box and Delete everything on this device. With a profile, Settings' Remove account deletes it from the server too.
- What sign out, Remove account and local delete clear (`AmbleDone.clearDevice()` in `done.js`, Max, Dec 2026): only this device's copies: `amble.done`, `amble.stamps.seen`, the profile and remembered email, the list of votes and the voter code (`amble.votes`, `amble.voter`, `amble.vote.draft`), `amble.zip`, `amble.submissions`, form drafts and the profile page's own reminders. Anything already in Intake (votes, feedback, sent forms) stays there and still counts. Switching profiles (`open()`) still uses `removeAll()` and keeps those.
- Votes after signing back in: Intake keys a signed-in ballot by the profile, not the voter code (`_voter_hash` in Intake's `app/polls.py`), so a vote cast while signed in shows as yours again once you open the vote. Votes you started come back on the Votes tab (`/polls/mine`). The "Votes you joined" list is this device's own, so it starts empty and refills as you open each vote. A ballot cast without a profile is tied to the voter code; after a delete it still counts, but this browser can no longer see or change it. Restoring it would need Intake to keep the code with the profile. `current.js` shows the active mission and photo/activity progress.
- `qr.js` makes a QR code from the profile link; treat that link as sensitive. Never paste real profile keys, links or personal notes into docs, logs or test fixtures.
- The frontend must tolerate local-only users, API downtime and retries; sync must preserve intentional removals and not overwrite unrelated newer state.
- If the browser refuses a save (storage full or switched off), `done.js` keeps the newest copy in memory for the rest of the tab, reads from it instead of the older stored copy, and shows a one-time warning bar. `done.js` runs once per page even when `current.js` loads it too, so there is only one in-memory copy.
- Switching to another profile or signing out wipes this device's copy, so `profile.js` first tries to send anything waiting (`settle()`). If something still hasn't reached the profile (offline, a PIN not entered, locked notes), `open()` and `signOut()` change nothing and report it; the visitor has to confirm a second time (`open(key, true)` / `signOut(true)`) to go ahead and lose those changes.

## When changing this system

For record shape changes inspect `done.js`, `profile.js` and the Intake profiles implementation and tests. Test offline use, export/import, multiple devices, recovery, deletion, and note handling with synthetic data. Don't call a live API to test a real visitor account.

Adding or renaming a profile tab: update `ME_TABS` and the page lists in `build_pages.py`, `metabs.js` if the tab shows a count or dot (it finds tabs by `data-tab`, the first word of the label), and the smoke tests `t_profile_pages_share_tabs` and `t_profile_button_goes_straight_to_the_profile`. A new key in this browser that belongs to the visitor goes in `clearDevice()` too. The no-profile states are tested by `t_no_profile_and_nothing_saved_gets_the_full_page`, `t_local_nudge_explains_and_comes_back_with_a_new_stamp`, `t_sign_out_confirm_on_the_profile_bar_clears_this_device` and `t_without_a_profile_delete_whats_on_this_device`.

## Related knowledge

- [Completions and stamps](achievements.md)
- [Plan state](planning.md)
- [API boundary](intake-integration.md)
- [Photo cards](photo-cards.md)

---
Return to the [documentation index](../INDEX.md).
