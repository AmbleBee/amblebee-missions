"""Build catalog.json from the missions/ folder (the one file the Hive downloads).

    python tools/build_catalog.py                       # writes build/catalog.json
    python tools/build_catalog.py --out _site/catalog.json

Never edit catalog.json by hand: edit the mission files and rebuild (the GitHub Action does
this on every push). Refuses to build if tools/check_missions.py finds problems.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from missions_lib import (THEME_FAMILIES, THEME_FAMILY, THEMES, check_catalog, live_stats, load_catalog, load_programs, pack_tier,  # noqa: E402
                          tier_place, tier_table)

PRIVATE_KEYS = {"file", "about", "suggestion", "unit_issues", "metric_long", "unit_words", "skip_check", "reminder", "remind_date"}  # local paths never go into the published file; a mission's about is for its
# web page only; suggestion just links a mission back to AmbleBee Intake; skip_check is for the checker; reminder and
# remind_date are a private note to yourself


def last_changed(folder):
    """The date of the newest commit that touched the missions (None outside a full git checkout)."""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "."], cwd=folder, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def build(folder):
    problems = check_catalog(folder)
    if problems:
        raise SystemExit("Not building, fix these first:\n  - " + "\n  - ".join(problems))
    info, packs, missions = load_catalog(folder)
    stats = live_stats(packs, missions)
    # draft missions (draft: true) are left out until they're verified
    out_missions = [{k: v for k, v in m.items() if k not in PRIVATE_KEYS and k != "draft"}
                    for m in sorted(missions, key=lambda m: (m["pack"] != "general", m["pack"], m["number"]))
                    if not m.get("draft")]
    # "about" (a pack page's long description) is for the website only, so the Hive never downloads it
    packs = {pid: {k: v for k, v in p.items() if k not in ("drafts", "about")} for pid, p in packs.items() if p["count"]}
    # each place's pack gets its tier and the place it's about (docs/systems/mission-packs.md); Amble Anywhere gets none
    for p in packs.values():
        if tier_place(p):
            p["tier"], p["location"] = pack_tier(p["count"]), tier_place(p)
    body = {
        "schema_version": info["schema_version"],
        "source": {**{k: info.get(k) for k in ("name", "source_id", "author")}, "updated": last_changed(folder)},
        "stats": stats,
        "packs": list(packs.values()),
        # the theme list (filter chips): id + label + family, in display order; missions list theirs under "themes"
        "themes": [{"id": t, "label": label, "family": THEME_FAMILY[t]} for t, label in THEMES.items()],
        # how the Filters panel groups the themes ("Kinds of mission"), in display order
        "theme_families": [{"id": fid, "label": label} for fid, (label, _) in THEME_FAMILIES.items()],
        # pack maturity tiers, lowest first: the website's pack pages, All Missions and map all read this one table
        "tiers": tier_table(),
        "missions": out_missions,
    }
    # programs (programs/<id>.md): the card fields only; the page itself is for the website, not the Hive. Left out
    # while there are none, so adding this didn't change every Hive's content hash for nothing
    programs = [{k: p[k] for k in ("id", "name", "tagline", "motto", "about", "season", "image") if p.get(k) not in (None, "")}
                for p in sorted(load_programs(folder).values(), key=lambda p: str(p.get("name", "")).lower())]
    if programs:
        body["programs"] = programs
    # content hash: lets the Hive's "Check for updates" tell instantly whether anything changed. It leaves out
    # the date and the draft count, so editing a draft doesn't send every Hive off to download the same missions
    published = {**body, "source": {k: v for k, v in body["source"].items() if k != "updated"},
                 "stats": {k: v for k, v in stats.items() if k != "drafts"}}
    digest = hashlib.sha256(json.dumps(published, sort_keys=True, default=str).encode()).hexdigest()
    return {**body, "content_hash": digest,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--missions", default=str(ROOT / "missions"))
    ap.add_argument("--out", default=str(ROOT / "build" / "catalog.json"))
    args = ap.parse_args()
    catalog = build(Path(args.missions))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(f"Built {out}: {len(catalog['missions'])} missions in {len(catalog['packs'])} packs "
          f"(hash {catalog['content_hash'][:12]})")


if __name__ == "__main__":
    main()
