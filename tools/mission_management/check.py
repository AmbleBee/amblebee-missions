"""Check a mission catalog for mistakes: the same rules the mission manager runs on every save.

    python check.py                  # the missions/ folder here (or next to this script's folder)
    python check.py path/to/missions

Exits with an error when anything fails, so it can run on every push (the manager's setup adds that).
Needs only PyYAML and amble_checks.py, which sits next to this file.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from amble_checks import (AGE_OK_FILE, DRINKING_AGE, PIN_NOTES_BLOCK_LIVE, THEMES_REQUIRED, UNITS_REQUIRED, check_catalog,  # noqa: E402
                          expired_cautions, load_catalog, needs_min_age, pin_notes, reminders_due, skips_ending)


def find_missions():
    """The missions/ folder to check: here, or next to the folder this script is in (tools/ in a pack repo)."""
    for base in (Path.cwd(), HERE.parent, HERE.parent.parent):
        if (base / "missions").is_dir():
            return base / "missions"
    return Path.cwd() / "missions"


folder = Path(sys.argv[1]) if len(sys.argv) > 1 else find_missions()
problems = check_catalog(folder)
if problems:
    print(f"{len(problems)} problem(s) in {folder}:")
    for p in problems:
        print("  -", p)
    sys.exit(1)
info, packs, missions = load_catalog(folder)
drafts = sum(1 for m in missions if m.get("draft"))
print(f"OK: {info['name']} ({info['source_id']}), {len(missions) - drafts} missions on the site"
      + (f", {drafts} drafts hidden until verified" if drafts else ""))
for pid, p in packs.items():
    print(f"  {p.get('name', pid)}: {p['count']}" + (f" (+{p['drafts']} drafts)" if p.get("drafts") else ""))
# reminders only (never a failure): cautions past their caution_until date are already hidden on the site
old = expired_cautions(missions)
if old:
    print(f"\nNote: {len(old)} caution(s) have ended; delete the caution and caution_until lines:")
    for m, d in old:
        print(f"  - {Path(m['file']).relative_to(folder)} (ended {d.isoformat()})")
# your own reminders (reminder + remind_date) whose date has come; never published, never a failure
due = reminders_due(missions)
if due:
    print(f"\nNote: {len(due)} reminder(s) are due; update the mission, then delete the reminder and remind_date lines:")
    for m, d in due:
        print(f"  - {Path(m['file']).relative_to(folder)} ({d.isoformat()}): {' '.join(str(m['reminder']).split())}")
# alcohol missions without a 21+ marking (Global Guidelines rule 1.6). A reminder, never a failure: a word list
# can't tell a winery tour from a farmers market in an old brewery
age = needs_min_age(missions, folder)
if age:
    print(f"\nNote: {len(age)} mission(s) mention alcohol but have no `min_age: {DRINKING_AGE}`. Add it if the mission is "
          f"about drinking, or list the mission in missions/{AGE_OK_FILE} if it isn't:")
    for m, words in age:
        print(f"  - {Path(m['file']).relative_to(folder)} ({', '.join(words)})")
# themes are optional for now; this shows how far along the backfill is (never a failure)
if not THEMES_REQUIRED:
    missing = [m for m in missions if not m.get("themes")]
    if missing:
        live = sum(1 for m in missing if not m.get("draft"))
        print(f"\nNote: {len(missing)} mission(s) have no themes yet ({live} of them on the site). "
              "python tools/suggest_themes.py suggests some from their tags.")
# temperatures and distances not yet in unit tokens ({30 F}, {5 mi}); a reminder until UNITS_REQUIRED is on
if not UNITS_REQUIRED:
    loose = [m for m in missions if m.get("unit_issues")]
    if loose:
        spots = sum(len(m["unit_issues"]) for m in loose)
        print(f"\nNote: {len(loose)} mission(s) have {spots} measurement(s) outside a unit token. Write "
              "{30 F}, {5 mi}, {3-5 mi}, {10 mi adj}, {35 sq ft}, {12 sq mi} or {10 F diff}; Mission Management's Needs "
              "filter lists them (Units outside tokens).")
# measurements written in words ("three miles", "half a mile"); always just a note, even once UNITS_REQUIRED is on
worded = [m for m in missions if m.get("unit_words")]
if worded:
    spots = sum(len(m["unit_words"]) for m in worded)
    print(f"\nNote: {len(worded)} mission(s) have {spots} measurement(s) written in words (like \"three miles\" or "
          "\"half a mile\"). Give them digits in a token ({3 mi}, {0.5 mi}, {70 F}), or skip a spot the check gets wrong "
          "with skip_check (check: unit_words). Mission Management lists them under Units outside tokens.")
# skip_check entries that have ended (the check runs again) or end soon
ending = skips_ending(missions)
skipping = sum(1 for m in missions if m.get("skip_check"))
if skipping:
    print(f"\nNote: {skipping} mission(s) skip a check with skip_check"
          + (f"; {sum(1 for e in ending if not e[3])} end(s) within 30 days, {sum(1 for e in ending if e[3])} ended:" if ending else "."))
    for m, code, until, gone in ending:
        print(f"  - {Path(m['file']).relative_to(folder)}: {code} {'ended' if gone else 'ends'} {until.isoformat()}"
              + (" (the check runs again; update or delete the skip)" if gone else ""))
# fits in US units but runs over its limit in metric (only matters once readers can pick metric; never a failure)
long_metric = [m for m in missions if m.get("metric_long")]
if long_metric:
    print(f"\nNote: {len(long_metric)} mission(s) fit their limits in US units but run over in metric:")
    for m in long_metric:
        for field, words in m["metric_long"]:
            print(f"  - {Path(m['file']).relative_to(folder)}: {field}: {words}")
# live missions whose file still says the pin needs checking (a reminder until PIN_NOTES_BLOCK_LIVE is on)
if not PIN_NOTES_BLOCK_LIVE:
    noted = [m for m in missions if not m.get("draft") and pin_notes(Path(m["file"]).read_text(encoding="utf-8"))]
    if noted:
        print(f"\nNote: {len(noted)} live mission(s) still have a \"check the pin before publishing\" note. Check each pin, "
              "delete the note, then set PIN_NOTES_BLOCK_LIVE = True in tools/missions_lib.py:")
        for m in noted:
            print(f"  - {Path(m['file']).relative_to(folder)}")
