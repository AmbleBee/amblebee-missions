# Voting and polls

Friend votes help groups choose missions; official polls collect community input. Intake owns the poll records and authoritative result handling.

## Source map

- [site/js/votes.js](../../site/js/votes.js)
- [site/js/contribute.js](../../site/js/contribute.js)
- [pages/vote.html](../../pages/vote.html)
- [pages/vote-new.html](../../pages/vote-new.html)
- [pages/poll.html](../../pages/poll.html)
- [pages/contribute.html](../../pages/contribute.html)
- [pages/me-votes.html](../../pages/me-votes.html)
- [site/js/profile.js](../../site/js/profile.js)
- CSS: [site/style.css](../../site/style.css), sections "votes with friends", "the countdown's cards", "Contribute: AmbleBee polls", "poll results:", "homepage notice: a vote", "the vote date box", "Contribute: open polls as compact rows" (grep for the quoted banner text; the contents comment at the top lists every subject)
- Tests: [votes.py](../../tools/smoke/votes.py), polls in [contribute.py](../../tools/smoke/contribute.py); `SMOKE_ONLY=vote`

## How it works and what to preserve

- `votes.js` implements the friend-vote builder, vote page, voting interaction, result display, ownership actions and local UI list of votes.
- Picking an option redraws the ballot. On both ballots (friends votes in `votes.js`, AmbleBee polls in `contribute.js`), the option just picked gets focus back (`refocusOption`), and on friends votes any details already opened stay open.
- `contribute.js` implements public official-poll browsing and ballot interaction. Community outcomes inform AmbleBee; they do not automatically decide organizational policy.
- The public poll API belongs to Intake. Voter codes and profile credentials serve different roles; do not put them into analytics URLs or third-party logs.
- Signing out or "Delete what's on this device" clears this browser's list of votes and its voter code (`clearDevice()`, see [profiles](profiles.md)); ballots already cast stay in Intake and still count. A signed-in ballot is keyed by the profile, so it shows as yours again after signing back in; a ballot cast without a profile can't be seen or changed from this browser after that.
- Planning can be linked to a winner. The displayed result, closing timing and selected mission must remain consistent with the server.

## When changing this system

Check both friend and official flows: open, ballot, invalid input, expiry, privacy, owner versus voter actions and result visibility. Coordinate with Intake `polls.py` and its tests when changing payloads. Use synthetic votes locally.

## Related knowledge

- [Calendar and winner plans](planning.md)
- [Profile identity](profiles.md)
- [API boundary](intake-integration.md)

---
Return to the [documentation index](../INDEX.md).
