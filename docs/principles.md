# AmbleBee product principles

Founder-stated product values and repository goals. These are expectations for new work; they are not assertions that every current code path already satisfies them.

## Source map

- [README.md](../README.md)
- [CONTRIBUTING.md](../CONTRIBUTING.md)
- [pages/about.html](../pages/about.html)
- [pages/privacy.html](../pages/privacy.html)
- [pages/safety.html](../pages/safety.html)
- [site/js/stamps.js](../site/js/stamps.js)

## How it works and what to preserve

- Meaningful experiences come before repeat visits, growth metrics or engagement for its own sake.
- Do not add streak mechanics, artificial loss, or pressure to return. Achievements should represent milestones earned, not rented access.
- Keep privacy central: minimize collection and make optional sharing clear. Personal history should remain useful without a compulsory online account.
- Prioritize safe, accurate, worthwhile missions. Being physically present on a map is not sufficient to merit a recommendation. Drafts and research checks are part of quality control.
- Keep the experience accessible to solo visitors, couples, friends and families where appropriate; cost, travel and ability differ from person to person.
- Use the current names (since 2026-11-03). **AmbleBee** is the whole project. In prose and the footer, the website is **AmbleBee Missions**, the frame is **the Hive** and the camera is **AmbleCam**; never call the camera "the AmbleBee" or "the AmbleBee camera". Browser tab titles and search metadata stay plain "AmbleBee" on purpose. Code-level names (such as the Hive's `datecam`) are renamed separately.
- Distinguish intent from implementation: stamps currently derive from completion records and settings. Deleting underlying completion data can affect earned results. Preserve the no-manufactured-loss principle without changing behavior accidentally; any change to that model needs an explicit decision.

## When changing this system

Ask before making a change that conflicts with a product principle. Prefer a small, reversible change and verify actual behavior in code. Do not present unimplemented features or future regional plans as existing functionality.

## Related knowledge

- [Achievement implementation](systems/achievements.md)
- [Privacy standard](standards/privacy.md)
- [Mission quality](standards/mission-quality.md)

---
Return to the [documentation index](INDEX.md).
