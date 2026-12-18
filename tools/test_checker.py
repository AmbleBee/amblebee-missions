"""Tests for the mission checker's rules (tools/missions_lib.py), on a tiny catalog built in a temp folder.

    python tools/test_checker.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import missions_lib as lib  # noqa: E402

MISSION = """\
{draft}number: 1
name: Test Falls
mode: both
who: [friends]
place:
  name: Test Falls Trailhead
  area: Testville
  coords: [45.50000, -122.50000]{note}
short: Walk to the falls and take a photo.
description: >
  Walk the short trail to the falls, pick the best spot together, and take a photo of you with the falls.
duration: short
effort: easy
themes: [waterfalls]
{extra}"""


class CheckerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "missions"
        (self.root / "oregon").mkdir(parents=True)
        shutil.copy(ROOT / "missions" / "catalog.yaml", self.root / "catalog.yaml")
        shutil.copy(ROOT / "missions" / "oregon" / "pack.yaml", self.root / "oregon" / "pack.yaml")
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(setattr, lib, "PIN_NOTES_BLOCK_LIVE", lib.PIN_NOTES_BLOCK_LIVE)

    def problems(self, draft=False, note="", extra=""):
        text = MISSION.format(draft="draft: true\n" if draft else "checked: 2026-11-01\n", note=note, extra=extra)
        (self.root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        return lib.check_catalog(self.root)

    def assertProblem(self, problems, words):
        self.assertTrue(any(words in p for p in problems), f"expected a problem mentioning {words!r}, got {problems}")

    def test_clean_mission_passes(self):
        self.assertEqual(self.problems(), [])

    # ---- suggestion (the AmbleBee Intake number a mission came from) ----
    def test_every_theme_is_in_exactly_one_family(self):
        # the website's Filters panel groups theme chips by family (catalog.json theme_families)
        listed = [t for _, ids in lib.THEME_FAMILIES.values() for t in ids]
        self.assertEqual(sorted(listed), sorted(lib.THEMES), "each theme in one family, and no unknown ones")
        self.assertEqual(len(listed), len(set(listed)), "no theme in two families")

    def test_suggestion_number_passes(self):
        self.assertEqual(self.problems(extra="suggestion: 12\n"), [])

    def test_suggestion_must_be_a_number(self):
        for bad in ("suggestion: twelve\n", "suggestion: 0\n", "suggestion: true\n"):
            self.assertProblem(self.problems(extra=bad), "suggestion should be")

    # ---- gear ----
    def test_known_gear_with_rent_passes(self):
        self.assertEqual(self.problems(extra="gear:\n  - item: headlamps\n    rent: on-site\n"), [])

    def test_every_listed_gear_item_is_accepted(self):
        items = "".join(f"  - item: {g}\n" for g in sorted(lib.GEAR))
        self.assertEqual(self.problems(extra="gear:\n" + items), [])

    def test_unknown_gear_item_fails(self):
        self.assertProblem(self.problems(extra="gear:\n  - item: jetpack\n"), "isn't in the gear list")

    def test_gear_written_as_plain_word_fails(self):
        self.assertProblem(self.problems(extra="gear: [kayak]\n"), "isn't in the gear list")

    def test_bad_rent_fails(self):
        self.assertProblem(self.problems(extra="gear:\n  - item: kayak\n    rent: maybe\n"), "gear rent 'maybe'")

    def test_every_rent_value_is_accepted(self):
        for rent in sorted(lib.RENT):
            self.assertEqual(self.problems(extra=f'gear:\n  - item: kayak\n    rent: "{rent}"\n'), [], rent)

    def test_unquoted_rent_no_explains_the_quotes(self):
        self.assertProblem(self.problems(extra="gear:\n  - item: kayak\n    rent: no\n"), 'write rent: "no"')

    # ---- fields written twice ----
    def test_field_written_twice_fails(self):
        self.assertProblem(self.problems(extra="name: Another Name\n"), "'name' is written twice")

    # ---- "check the pin before publishing" notes ----
    def test_pin_note_is_only_a_reminder_while_switch_is_off(self):
        lib.PIN_NOTES_BLOCK_LIVE = False
        self.assertEqual(self.problems(note="  # APPROX: set at the entrance before publishing"), [])

    def test_pin_note_on_live_mission_fails_with_switch_on(self):
        lib.PIN_NOTES_BLOCK_LIVE = True
        self.assertProblem(self.problems(note="  # APPROX: set at the entrance before publishing"),
                           "still says the pin needs checking")

    def test_pin_note_on_draft_is_fine_with_switch_on(self):
        lib.PIN_NOTES_BLOCK_LIVE = True
        self.assertEqual(self.problems(draft=True, note="  # APPROX: set at the entrance before publishing"), [])

    def test_pin_notes_finds_the_usual_wordings(self):
        for note in ("# APPROX: set at the dock", "# verify: corner of Jefferson", "# placeholder",
                     "# trailhead coords from WTA; confirm before publishing"):
            self.assertTrue(lib.pin_notes(f"coords: [1, 2]  {note}"), note)
        self.assertFalse(lib.pin_notes("coords: [1, 2]  # entrance on the north side"))

    # ---- min_age and the 21+ reminder (Global Guidelines rule 1.6) ----
    def reminders(self, extra="", desc=None, ok=None):
        text = MISSION.format(draft="checked: 2026-11-01\n", note="", extra=extra)
        if desc:
            text = text.replace("Walk the short trail to the falls, pick the best spot together, and take a photo of you with the falls.", desc)
        (self.root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        if ok is not None:
            (self.root / lib.AGE_OK_FILE).write_text(ok, encoding="utf-8")
        _, _, missions = lib.load_catalog(self.root)
        return lib.check_catalog(self.root), [m["id"] for m, _ in lib.needs_min_age(missions, self.root)]

    def test_min_age_21_passes(self):
        self.assertEqual(self.problems(extra="min_age: 21\n"), [])

    def test_bad_min_age_fails(self):
        for bad in ("min_age: 21+\n", "min_age: 16\n", "min_age: 18\n", "min_age: 99\n", "min_age: true\n", "min_age: 21.5\n"):
            self.assertProblem(self.problems(extra=bad), "min_age should be")

    def kids_problems(self, draft=False, extra=""):
        text = MISSION.format(draft="draft: true\n" if draft else "checked: 2026-11-01\n", note="", extra=extra)
        text = text.replace("who: [friends]", "who: [friends, kids]")
        text += "for_kids:\n  short: Find the falls.\n  steps:\n    - A photo of the falls\n"
        (self.root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        return lib.check_catalog(self.root)

    def test_kids_mission_passes(self):
        self.assertEqual(self.kids_problems(), [])

    def test_kids_and_min_age_fails(self):
        self.assertProblem(self.kids_problems(extra="min_age: 21\n"), "who includes kids, but min_age is 21")

    def test_kids_and_min_age_is_fine_on_a_draft(self):
        self.assertFalse([p for p in self.kids_problems(draft=True, extra="min_age: 21\n") if "min_age" in p])

    def test_brewery_without_min_age_gets_a_reminder_but_passes(self):
        problems, flagged = self.reminders(desc="Split a flight at the brewery, then walk to the falls.")
        self.assertEqual(problems, [])
        self.assertEqual(flagged, ["test-falls"])

    def test_brewery_with_min_age_is_not_flagged(self):
        _, flagged = self.reminders(extra="min_age: 21\n", desc="Split a flight at the brewery, then walk to the falls.")
        self.assertEqual(flagged, [])

    def test_age_ok_list_silences_the_reminder(self):
        problems, flagged = self.reminders(desc="Split a flight at the brewery, then walk to the falls.", ok="- test-falls\n")
        self.assertEqual((problems, flagged), ([], []))

    def test_age_ok_list_with_a_missing_mission_fails(self):
        problems, _ = self.reminders(ok="- no-such-mission\n")
        self.assertProblem(problems, "lists no-such-mission")

    def test_gold_and_gravel_bars_are_not_drinks(self):
        _, flagged = self.reminders(desc="Lift a gold bar, then eat lunch on a gravel bar by the falls.")
        self.assertEqual(flagged, [])

    def test_drink_words_are_found(self):
        for desc in ("Find a rooftop bar.", "Taste three wines.", "Tour the distillery.", "Order cocktails.", "Visit a pub."):
            self.assertTrue(lib.drink_words({"description": desc}), desc)
        self.assertFalse(lib.drink_words({"description": "Grab a drink at the café.", "about": "It was a brewery in 1900."}))

    def test_no_reminders_where_the_drinking_age_is_18(self):
        self.addCleanup(setattr, lib, "DRINKING_AGE", lib.DRINKING_AGE)
        lib.DRINKING_AGE = 18
        _, flagged = self.reminders(desc="Split a flight at the brewery, then walk to the falls.")
        self.assertEqual(flagged, [])



class PackRegionTest(unittest.TestCase):
    """tools/check_pins.py: a pack that needs places but whose region isn't a state name would skip every pin check."""

    def setUp(self):
        import check_pins
        self.check_pins = check_pins
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "missions"
        (self.root / "oregon").mkdir(parents=True)
        shutil.copy(ROOT / "missions" / "catalog.yaml", self.root / "catalog.yaml")
        self.pack = (ROOT / "missions" / "oregon" / "pack.yaml").read_text(encoding="utf-8")
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_pins(self, region, draft=False):
        (self.root / "oregon" / "pack.yaml").write_text(self.pack.replace("region: Oregon", f"region: {region}"), encoding="utf-8")
        text = MISSION.format(draft="draft: true\n" if draft else "checked: 2026-11-01\n", note="", extra="")
        (self.root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        return self.check_pins.check(self.root, ROOT / "data" / "cities.json", self.tmp / "none.txt")

    def test_a_state_region_is_checked(self):
        checked, errors, _ = self.run_pins("Oregon")
        self.assertEqual((checked, errors), (1, []))

    def test_a_misspelled_region_is_an_error(self):
        _, errors, _ = self.run_pins("Oregn")
        self.assertTrue(any("region 'Oregn' isn't a US state name" in e for e in errors), errors)

    def test_only_a_warning_while_every_mission_is_a_draft(self):
        _, errors, warnings = self.run_pins("Oregn", draft=True)
        self.assertEqual(errors, [])
        self.assertTrue(any("Oregn" in w for w in warnings), warnings)


class UnitTokenTest(unittest.TestCase):
    """{30 F}, {5 mi} and friends (missions/SCHEMA.md): written out in US units by every build, and units
    outside tokens are a reminder (UNITS_REQUIRED) until they're switched on."""

    def test_us_units(self):
        r = lib.render_units
        self.assertEqual(r("It drops to {30 F} at night."), "It drops to 30°F at night.")
        self.assertEqual(r("{-1 C}"), "30°F")
        self.assertEqual(r("{1 mi} each way, a loop of {3-5 mi}"), "1 mile each way, a loop of 3–5 miles")
        self.assertEqual(r("{2 km}"), "1.2 miles")
        self.assertEqual(r("{4000 ft} up, a {60 m adj} cliff"), "4,000 feet up, a 200-foot cliff")
        self.assertEqual(r("a {10 mi adj} hike, a {130 ft adj} tower"), "a 10-mile hike, a 130-foot tower")
        self.assertEqual(r("{10 F diff} colder"), "10°F colder")
        self.assertEqual(r("{30f}, {30 °F}"), "30°F, 30°F")
        self.assertEqual(r("no tokens {here}"), "no tokens {here}")

    def test_typed_numbers_stay_as_typed(self):
        r = lib.render_units
        self.assertEqual(r("{0.25 mi}, {12.5 acres}, {1.0 mi}, {4000 ft}"), "0.25 miles, 12.5 acres, 1 mile, 4,000 feet")

    def test_any_capitals(self):
        r = lib.render_units
        self.assertEqual(r("{80 FT}, {5 MI}, {2 Km}, {30 f}"), "80 feet, 5 miles, 1.2 miles, 30°F")
        self.assertEqual(r("a {10 MI ADJ} hike, {10 F DIFF} colder"), "a 10-mile hike, 10°F colder")
        self.assertEqual(lib.unit_issues({"short": "{80 FT} and {3 IN}"}), [])

    def test_more_units(self):
        cases = {   # token: (US readers, metric readers)
            "{3 in}": ("3 inches", "7.6 cm"), "{1 in}": ("1 inch", "2.5 cm"), "{30 cm}": ("12 inches", "30 cm"),
            "{5 mm}": ("0.2 inches", "5 mm"), "{40 yd}": ("40 yards", "37 m"), "{2 acres}": ("2 acres", "0.8 hectares"),
            "{1 acre}": ("1 acre", "0.4 hectares"), "{2 ha}": ("4.9 acres", "2 hectares"),
            "{35 sq ft}": ("35 square feet", "3.3 m²"), "{35 ft2}": ("35 square feet", "3.3 m²"),
            "{35 ft²}": ("35 square feet", "3.3 m²"), "{3 sq m}": ("32 square feet", "3 m²"), "{3 m²}": ("32 square feet", "3 m²"),
            "{3 m2}": ("32 square feet", "3 m²"), "{55000 sq ft}": ("55,000 square feet", "5,110 m²"),
            "{25 mph}": ("25 mph", "40 km/h"), "{40 km/h}": ("25 mph", "40 km/h"), "{5 lb}": ("5 pounds", "2.3 kg"),
            "{8 oz}": ("8 ounces", "227 g"), "{500 g}": ("18 ounces", "500 g"), "{2 gal}": ("2 gallons", "7.6 L"),
            "{4 L}": ("1.1 gallons", "4 L"), "{1 gal}": ("1 gallon", "3.8 L"),
            "a {35 sq ft adj} room": ("a 35-square-foot room", "a 3.3 m² room"),
            "a {72 oz adj} steak": ("a 72-ounce steak", "a 2 kg steak"), "a {500 acre adj} park": ("a 500-acre park", "a 202-hectare park"), "{100 in}": ("100 inches", "2.5 m"),
            "{40 oz}": ("40 ounces", "1.1 kg"),
            "{12 sq mi}": ("12 square miles", "31 km²"), "{1 sq mi}": ("1 square mile", "2.6 km²"),
            "{30 km²}": ("12 square miles", "30 km²"), "{30 sq km}": ("12 square miles", "30 km²"),
            "{3 mi²}": ("3 square miles", "7.8 km²"), "a {12 sq mi adj} park": ("a 12-square-mile park", "a 31 km² park"),
        }
        for token, (us, metric) in cases.items():
            self.assertEqual((lib.render_units(token), lib.render_units(token, "metric")), (us, metric), token)

    def test_more_units_outside_tokens_are_found(self):
        found = [w for _, w in lib.unit_issues({"about": "Its 120 acres hold a 55,000-square-foot hall; trains hit 65 mph, "
                                                         "the steak is 72 ounces, the tank holds 400,000 gallons, "
                                                         "and the snow drifts 30 inches deep 40 yards out."})]
        self.assertEqual(sorted(w.split(" ")[0] for w in found), ["area", "area", "distance", "distance", "speed", "volume", "weight"], found)
        self.assertEqual(lib.unit_issues({"name": "The 72-ounce Steak Challenge"}), [])   # names are proper nouns

    def test_metric_overflow_is_only_a_note(self):
        short = "Walk " + "x" * 80 + " {2 mi}"                                  # 93 characters in US units, more in metric
        self.assertLessEqual(len(lib.render_units(short)), lib.SHORT_MAX)
        self.assertEqual(lib.metric_long({"short": short}), [])
        short2 = "Walk " + "x" * 83 + " {2 acres}"                              # 97 in US units ("2 acres"), 101 in metric
        notes = lib.metric_long({"short": short2})
        self.assertEqual([f for f, _ in notes], ["short"], (len(lib.render_units(short2)), len(lib.render_units(short2, "metric"))))

    def test_limits_count_what_readers_see(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        root = tmp / "missions"
        (root / "oregon").mkdir(parents=True)
        shutil.copy(ROOT / "missions" / "catalog.yaml", root / "catalog.yaml")
        shutil.copy(ROOT / "missions" / "oregon" / "pack.yaml", root / "oregon" / "pack.yaml")
        long_raw = "Hike " + "y" * 83 + " {2 mi} {3 F diff}"      # 106 typed, 100 as shown ("2 miles 3°F")
        self.assertEqual(len(lib.render_units(long_raw)), lib.SHORT_MAX)
        text = MISSION.format(draft="checked: 2026-11-01\n", note="", extra="").replace(
            "short: ", f'short: "{long_raw}"\nx_old_short: ', 1)
        text = "\n".join(line for line in text.splitlines() if not line.startswith("x_old_short:"))
        (root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        self.assertEqual([p for p in lib.check_catalog(root) if "short" in p], [])

    def test_the_editors_counter_agrees_with_the_site(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node isn't installed")
        html = (ROOT / "tools" / "mission_management" / "app.html").read_text(encoding="utf-8")
        js = html[html.index("// units:start"):html.index("// units:end")]
        schema = {"token": lib.UNIT_TOKEN.pattern, "system": lib.UNIT_SYSTEM, "spelling": lib._SPELLING,
                  "units": {k: [v[1], v[2], v[3]] for k, v in lib.UNITS.items()},
                  "factor": [[a, b, f] for (a, b), f in lib._FACTOR.items()], "promote": {k: list(v) for k, v in lib.PROMOTE.items()}}
        texts = ["{30 F}", "{-1 c}", "{80 FT}", "{10 F DIFF} colder", "a {10 MI ADJ} hike", "{2 km}", "{4000 ft}", "{60 m}",
                 "{1.5 mi}", "a loop of {3-5 mi}", "{3 in}", "{30 cm}", "{5 mm}", "{40 yd}", "{2 acres}", "{2 ha}",
                 "{35 sq ft}", "{3 m²}", "{55000 sq ft}", "a {35 sq ft adj} room", "{25 mph}", "{40 km/h}", "{5 lb}",
                 "{8 oz}", "{500 g}", "{2 gal}", "{4 L}", "{12.5 acres}", "{0.5 mi}", "{1 mi}", "no {token} here",
                 "a {72 oz adj} steak", "{100 in}", "{400000 gal}", "{2.5 F diff}", "{-40 F}", "{0.25 mi}", "{1005 sq ft}",
                 "{12.50 acres}", "{1.0 mi}", "{0.75 mi}", "{2.35 km}", "{12 sq mi}", "{30 km²}", "a {12 sq mi adj} park",
                 "{1 sq mi}", "{0.5 sq mi}", "Including {an 8 ft adj} ledge", "{An 8 ft adj} ledge", "{a 5 mi adj} trail",
                 "{a 11 mi adj} loop", "{a 180 ft adj} drop", "{a 1100 ft adj} climb", "{a 18000 ft adj} peak", "{a 3-5 mi adj} walk",
                 "{35 million gal}", "{a 35 million gal adj} day", "{1.2 billion gal}", "{3-5 million gal}", "{8 million acres}",
                 "{1 million gal}", "{1 million sq ft}", "{an 8 million gal adj} day", "{300 million gal}"]
        script = (f"const D = {{schema: {{units: {json.dumps(schema)}}}}};\n{js}\n"
                  f"const T = {json.dumps(texts)};\nconsole.log(JSON.stringify(T.map(t => [renderUnits(t, 'us'), renderUnits(t, 'metric')])));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [[lib.render_units(t, "us"), lib.render_units(t, "metric")] for t in texts])

    def test_metric_units(self):
        r = lambda t: lib.render_units(t, "metric")   # noqa: E731
        self.assertEqual(r("{30 F}"), "-1°C")
        self.assertEqual(r("{10 F diff} colder"), "6°C colder")
        self.assertEqual(r("{5 mi}"), "8 km")
        self.assertEqual(r("{1.5 mi}"), "2.4 km")
        self.assertEqual(r("{200 ft}"), "61 m")
        self.assertEqual(r("a {10 mi adj} hike"), "a 16 km hike")
        self.assertEqual(r("{2 km}"), "2 km")

    def test_units_outside_tokens_are_found(self):
        found = lib.unit_issues({"short": "It hits 30°F, a 2-mile walk", "about": "4,000 feet up and 72 degrees. {30 F} is fine.",
                                 "description": "Highway 101, room 12, 3 kids.", "kids": {"steps": ["Walk 5 miles"]}})
        self.assertEqual(sorted(w for _, w in found), sorted(['temperature "30°F" outside a token', 'distance "2-mile" outside a token',
                                                  'distance "4,000 feet" outside a token', 'temperature "72 degrees" outside a token',
                                                  'distance "5 miles" outside a token']))
        self.assertIn(("kids.steps[1]", 'distance "5 miles" outside a token'), found)

    def test_a_brace_that_isnt_a_token_is_found(self):
        self.assertEqual(len(lib.unit_issues({"short": "about {30 degrees} out"})), 1)

    def test_load_catalog_writes_tokens_out_and_keeps_the_note(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        root = tmp / "missions"
        (root / "oregon").mkdir(parents=True)
        shutil.copy(ROOT / "missions" / "catalog.yaml", root / "catalog.yaml")
        shutil.copy(ROOT / "missions" / "oregon" / "pack.yaml", root / "oregon" / "pack.yaml")
        text = MISSION.format(draft="checked: 2026-11-01\n", note="", extra="about: The loop is {5 mi}, about 2 miles more.\n")
        (root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        _, _, ms = lib.load_catalog(root)
        self.assertEqual(ms[0]["about"], "The loop is 5 miles, about 2 miles more.")
        self.assertEqual(ms[0]["unit_issues"], [("about", 'distance "2 miles" outside a token')])
        self.assertEqual(lib.check_catalog(root), [])           # a reminder, not a failure, while the switch is off
        self.addCleanup(setattr, lib, "UNITS_REQUIRED", lib.UNITS_REQUIRED)
        lib.UNITS_REQUIRED = True
        self.assertTrue(any("outside a token" in p for p in lib.check_catalog(root)))



    def test_highlight_finds_what_the_checker_finds(self):
        """Mission Management's Highlight units runs the checker's own patterns in the browser: same matches."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node isn't installed")
        texts = ["It stays around 42°F inside", "a 2.5-mile loop", "about 300 feet up", "a 35 sq ft room", "20 mph winds",
                 "a 72 oz steak", "5 gallons", "3 kilometers", "{42 f} and 2.5 miles", "Highway 101 and 3 lakes"]
        want = []
        for t in texts:
            bare = lib.UNIT_TOKEN.sub(lambda mt: " " * len(mt.group(0)), t)
            want.append(sorted(mt.group(0).strip() for _k, rx in lib.LOOSE_UNITS for mt in rx.finditer(bare)))
        script = ("const L = " + json.dumps([rx.pattern for _k, rx in lib.LOOSE_UNITS]) + ", T = " + json.dumps(texts) +
                  ", tok = new RegExp(" + json.dumps(lib.UNIT_TOKEN.pattern) + ", 'gi');"
                  "console.log(JSON.stringify(T.map(t => { const bare = t.replace(tok, w => ' '.repeat(w.length));"
                  " return L.flatMap(p => [...bare.matchAll(new RegExp(p, 'gi'))].map(m => m[0].trim())).sort(); })));")
        got = json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got, want)
        self.assertIn(["42°F"], want)

    def test_highlight_finds_words_like_the_checker(self):
        """Measurements written in words: the browser runs the same patterns, case-sensitive (no i flag), same matches."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node isn't installed")
        texts = ["Walk three miles in.", "Half a mile on", "a mile and a half later", "Seventy degrees", "highs in the seventies",
                 "in the mid-60s", "Five Mile Road", "sixty-five mph", "three-quarters of a mile", "{3 mi} and three miles"]
        want = []
        for t in texts:
            bare = lib.UNIT_TOKEN.sub(lambda mt: " " * len(mt.group(0)), t)
            want.append(sorted(mt.group(0) for _k, rx in lib.UNIT_WORDS for mt in rx.finditer(bare)))
        script = ("const W = " + json.dumps([rx.pattern for _k, rx in lib.UNIT_WORDS]) + ", T = " + json.dumps(texts) +
                  ", tok = new RegExp(" + json.dumps(lib.UNIT_TOKEN.pattern) + ", 'gi');"
                  "console.log(JSON.stringify(T.map(t => { const bare = t.replace(tok, w => ' '.repeat(w.length));"
                  " return W.flatMap(p => [...bare.matchAll(new RegExp(p, 'g'))].map(m => m[0])).sort(); })));")
        got = json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got, want)
        self.assertEqual(want[6], [])            # Five Mile Road

class WordUnitsTest(unittest.TestCase):
    """Measurements written in words ("three miles", "half a mile", "seventy degrees"): always just a note."""

    def words(self, text):
        return [w for _, w in lib.unit_word_issues({"about": text})]

    def test_found(self):
        for text, spot in [("Walk three miles in.", "three miles"), ("two and a half miles round trip", "two and a half miles"),
                           ("about half a mile in", "half a mile"), ("a half-mile loop", "half-mile"),
                           ("a quarter mile past the gate", "quarter mile"), ("a mile and a half later", "a mile and a half"),
                           ("nearly a mile long", "a mile"), ("a few feet from the edge", "a few feet"),
                           ("a couple of miles", "a couple of miles"), ("twenty-five feet tall", "twenty-five feet"),
                           ("hundreds of feet below", "hundreds of feet"), ("two hundred acres", "two hundred acres"),
                           ("three square miles", "three square miles"), ("sixty-five mph", "sixty-five mph"),
                           ("Seventy degrees and sunny", "Seventy degrees"), ("highs in the seventies", "highs in the seventies"),
                           ("in the low forties", "in the low forties"), ("in the mid-60s", "in the mid-60s")]:
            found = self.words(text)
            self.assertEqual(len(found), 1, (text, found))
            self.assertIn(f'"{spot}"', found[0], text)

    def test_not_found(self):
        for text in ["Five Mile Road", "Mile End", "popular in the seventies", "in the 1980s", "go on foot",
                     "at the foot of the hill", "miles of beach", "one foot in front of the other", "{3 mi} loop", "5 miles"]:
            self.assertEqual(self.words(text), [], text)

    def test_never_blocks_and_is_noted(self):
        self.addCleanup(setattr, lib, "UNITS_REQUIRED", lib.UNITS_REQUIRED)
        lib.UNITS_REQUIRED = True
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        root = tmp / "missions"
        (root / "oregon").mkdir(parents=True)
        shutil.copy(ROOT / "missions" / "catalog.yaml", root / "catalog.yaml")
        shutil.copy(ROOT / "missions" / "oregon" / "pack.yaml", root / "oregon" / "pack.yaml")
        text = MISSION.format(draft="checked: 2026-11-01\n", note="", extra="about: The loop is about three miles.\n")
        (root / "oregon" / "test-falls.yaml").write_text(text, encoding="utf-8")
        self.assertEqual(lib.check_catalog(root), [])
        _, _, ms = lib.load_catalog(root)
        self.assertEqual(ms[0]["unit_words"], [("about", 'distance "three miles" written in words')])


class SkipCheckTest(unittest.TestCase):
    """skip_check: a mission turns off a check that gets it wrong, with a reason, for some spots, until a date."""
    setUp, problems, assertProblem = CheckerTest.setUp, CheckerTest.problems, CheckerTest.assertProblem

    def test_match_skips_only_those_spots(self):
        m = {"about": "Shows 35mm and 70mm film, 2 miles from town.",
             "skip_check": [{"check": "units", "match": ["35mm", "70mm"], "reason": "Film formats, not lengths"}]}
        self.assertEqual([w for _, w in lib.unit_issues(m)], ['distance "2 miles" outside a token'])

    def test_no_match_skips_the_whole_check(self):
        m = {"about": "Shows 35mm film, 2 miles from town.", "skip_check": [{"check": "units", "reason": "Old text, redoing later"}]}
        self.assertEqual(lib.unit_issues(m), [])

    def test_a_bad_brace_is_never_skipped(self):
        m = {"short": "about {30 degrees} out", "skip_check": [{"check": "units", "reason": "x"}]}
        self.assertEqual(len(lib.unit_issues(m)), 1)

    def test_expired_skip_runs_the_check_again(self):
        m = {"about": "2 miles", "skip_check": [{"check": "units", "reason": "x", "until": lib.datetime.date(2026, 1, 1)}]}
        self.assertEqual(len(lib.unit_issues(m)), 1)
        self.assertTrue(lib.skipped(m, "units", "2 miles", today=lib.datetime.date(2025, 12, 31)))
        ending = lib.skips_ending([m], today=lib.datetime.date(2026, 1, 2))
        self.assertEqual([(c, gone) for _, c, _, gone in ending], [("units", True)])

    def test_word_units_skip(self):
        m = {"about": "Turn at Half Mile Creek, then walk three miles.",
             "skip_check": [{"check": "unit_words", "match": ["three miles"], "reason": "Quoting the sign"}]}
        self.assertEqual(lib.unit_word_issues(m), [])

    def test_length_skip(self):
        long = "x" * (lib.DESCRIPTION_MAX + 20)
        text = f"skip_check:\n  - check: description_length\n    reason: Long name, can't shorten\n"
        probs = self.problems(extra=text)
        self.assertEqual(probs, [])
        (self.root / "oregon" / "test-falls.yaml").write_text(
            (self.root / "oregon" / "test-falls.yaml").read_text().replace(
                "description: >\n  Walk", f"description: >\n  {long} Walk"), encoding="utf-8")
        self.assertEqual([p for p in lib.check_catalog(self.root) if "description is" in p], [])

    def test_mistakes_in_skip_check_block(self):
        probs = self.problems(extra="skip_check:\n  - check: unit\n    reson: typo\n    until: someday\n")
        self.assertProblem(probs, "'unit' isn't a check that can be skipped")
        self.assertProblem(probs, "'reson', which isn't a skip field")
        self.assertProblem(probs, "needs a reason")
        self.assertProblem(probs, "until should be a date")

    def test_needs_21_skip(self):
        m = {"id": "x", "short": "Tour the brewery.", "skip_check": [{"check": "needs_21", "reason": "Historic building tour"}]}
        self.assertEqual(lib.needs_min_age([m], self.root, ok=set()), [])



class CheckOneTest(unittest.TestCase):
    """check_one(): saving checks only that mission (against the others), and finds what the full check finds for it."""

    def setUp(self):
        CheckerTest.setUp(self)
        for n, mid in enumerate(["aa-falls", "bb-falls", "cc-falls"], 1):
            text = MISSION.format(draft="checked: 2026-11-01\n", note="", extra="").replace("number: 1", f"number: {n}")
            (self.root / "oregon" / f"{mid}.yaml").write_text(text.replace("Test Falls", f"{mid} Falls"), encoding="utf-8")

    def full_for(self, rel):
        return sorted(p.split(": ", 1)[1] for p in lib.check_catalog(self.root) if p.startswith(rel + ": "))

    def test_same_as_the_full_check(self):
        bb = self.root / "oregon" / "bb-falls.yaml"
        bb.write_text(bb.read_text().replace("short: Walk", "short: " + "x" * 120 + " Walk")
                      + "about: See [[no-such-mission]].\nskip_check:\n  - check: unit\n    reason: x\n", encoding="utf-8")
        got = sorted(lib.check_one(self.root, "oregon", "bb-falls", bb.read_text()))
        self.assertEqual(got, self.full_for("oregon/bb-falls.yaml"))
        self.assertEqual(len(got), 3, got)          # too long, a link to nothing, a misspelled skip code

    def test_unsaved_text_is_checked_against_the_others(self):
        text = (self.root / "oregon" / "cc-falls.yaml").read_text().replace("number: 3", "number: 1")
        self.assertEqual(lib.check_one(self.root, "oregon", "cc-falls", text),
                         ["number 1 already used in pack 'oregon' by oregon/aa-falls.yaml"])
        self.assertEqual(lib.check_one(self.root, "oregon", "new-one", text.replace("number: 1", "number: 9")), [])

    def test_a_file_is_read_again_when_it_changes(self):
        lib.load_catalog(self.root)
        f = self.root / "oregon" / "aa-falls.yaml"
        f.write_text(f.read_text().replace("name: aa-falls Falls", "name: Renamed"), encoding="utf-8")
        os.utime(f, ns=(f.stat().st_atime_ns, f.stat().st_mtime_ns + 5_000_000))
        self.assertIn("Renamed", [m["name"] for m in lib.load_catalog(self.root)[2]])



class ArticleTokenTest(unittest.TestCase):
    """{an 8 ft adj}: the article travels in the token and fits whatever number the reader sees."""

    def test_rendered(self):
        for text, us, metric in [
                ("Including {an 8 ft adj} lava ledge.", "Including an 8-foot lava ledge.", "Including a 2.4 m lava ledge."),
                ("{An 8 ft adj} ledge", "An 8-foot ledge", "A 2.4 m ledge"),
                ("Follow {a 5 mi adj} trail.", "Follow a 5-mile trail.", "Follow an 8 km trail."),
                ("{a 11 mi adj} loop", "an 11-mile loop", "an 18 km loop"),
                ("{a 180 ft adj} drop", "a 180-foot drop", "a 55 m drop"),
                ("{a 1100 ft adj} climb", "a 1,100-foot climb", "a 340 m climb"),
                ("{a 18000 ft adj} peak", "an 18,000-foot peak", "a 5,490 m peak"),
                ("{a -1 C} night", "a 30°F night", "a -1°C night")]:
            self.assertEqual(lib.render_units(text, "us"), us)
            self.assertEqual(lib.render_units(text, "metric"), metric)

    def test_article_rule(self):
        for shown, want in [("8", "an"), ("8.5", "an"), ("80", "an"), ("800", "an"), ("8,000", "an"), ("11", "an"),
                            ("18", "an"), ("11,000", "an"), ("1", "a"), ("1.5", "a"), ("100", "a"), ("110", "a"),
                            ("180", "a"), ("1,100", "a"), ("2.4", "a"), ("-8", "a")]:
            self.assertEqual(lib.article_for(shown + " m"), want, shown)
        self.assertEqual(lib.article_for("8 m", "A"), "An")

    def test_an_article_outside_is_noted(self):
        found = [w for _, w in lib.unit_issues({"about": "Past an {8 ft adj} ledge, then {an 8 ft adj} one, and A {5 mi adj} loop."})]
        self.assertEqual(found, ['article "an {8 ft adj}" outside a token', 'article "A {5 mi adj}" outside a token'])



class ScaleTest(unittest.TestCase):
    """{35 million gal}: big numbers keep their word, and "35 million gallons" in plain text is noted."""

    def test_render(self):
        self.assertEqual(lib.render_units("{35 million gal}", "us"), "35 million gallons")
        self.assertEqual(lib.render_units("{35 million gal}", "metric"), "132 million L")
        self.assertEqual(lib.render_units("{1 million gal}", "us"), "1 million gallons")
        self.assertEqual(lib.render_units("{a 35 million gal adj} day", "us"), "a 35-million-gallon day")
        self.assertEqual(lib.render_units("{1.2 billion gal}", "metric"), "4.5 billion L")
        self.assertEqual(lib.render_units("{1 million sq ft}", "metric"), "92,900 m²")

    def test_notes(self):
        m = {"id": "x", "description": "Pouring some 35 million gallons a day, two million gallons more, in a ten-gallon hat."}
        self.assertEqual(lib.unit_issues(m), [("description", 'volume "35 million gallons" outside a token')])
        self.assertEqual(lib.unit_word_issues(m), [("description", 'weight or volume "two million gallons" written in words')])
        self.assertEqual(lib.unit_issues({"id": "x", "description": "Pouring {35 million gal} a day."}), [])

class PackTierTest(unittest.TestCase):
    """Pack maturity (docs/systems/mission-packs.md): the right tier at every boundary, and no guess without a proper count."""

    def test_boundaries(self):
        want = {0: "planned", 1: "initial", 10: "initial", 11: "emerging", 25: "emerging", 26: "developing", 50: "developing",
                51: "established", 99: "established", 100: "extensive", 150: "extensive"}
        for n, tier in want.items():
            self.assertEqual(lib.pack_tier(n), tier, n)

    def test_no_count_no_tier(self):
        for n in (None, -1, 2.5, "3", True):
            self.assertIsNone(lib.pack_tier(n), n)

    def test_table(self):
        t = lib.tier_table()
        self.assertEqual([x["name"] for x in t], ["On the Horizon", "First Footsteps", "Finding Our Way", "Taking Shape",
                                                  "Well Explored", "A World to Explore"])
        self.assertEqual([x["invite"] for x in t], [True, True, True, False, False, False])
        self.assertTrue(all("{location}" in x["about"] for x in t))
        self.assertEqual([(x["min"], x["max"]) for x in t], [(0, 0), (1, 10), (11, 25), (26, 50), (51, 99), (100, None)])

    def test_place(self):
        self.assertEqual(lib.tier_place({"id": "nebraska", "region": "Nebraska"}), "Nebraska")
        self.assertEqual(lib.tier_place({"id": "uk", "region": "United Kingdom", "place": "the United Kingdom"}), "the United Kingdom")
        self.assertIsNone(lib.tier_place({"id": "anywhere", "region": "Anywhere"}))


PROGRAM = """\
---
name: After Dark
tagline: Bring back the stars.
about: After Dark is AmbleBee's night sky program.
{extra}---
# The sky is half of every view

Go look up.
"""


class ProgramsTest(unittest.TestCase):
    """programs/<id>.md (a program's page) and a mission's `programs` list."""
    setUp, problems, assertProblem = CheckerTest.setUp, CheckerTest.problems, CheckerTest.assertProblem

    def program(self, pid="after-dark", extra="", text=None):
        folder = self.tmp / "programs"
        folder.mkdir(exist_ok=True)
        (folder / f"{pid}.md").write_text(text if text is not None else PROGRAM.format(extra=extra), encoding="utf-8")

    def test_no_programs_folder_is_fine(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(lib.load_programs(self.root), {})

    def test_program_and_mission_pass(self):
        self.program(extra="motto: Experience. Discover. Preserve.\nseason: [summer, fall]\n")
        self.program("amble-wild")
        self.assertEqual(self.problems(extra="programs: [after-dark, amble-wild]\n"), [])
        p = lib.load_programs(self.root)["after-dark"]
        self.assertEqual((p["name"], p["season"]), ("After Dark", ["summer", "fall"]))
        self.assertTrue(p["body"].startswith("# The sky"))

    def test_unknown_program(self):
        self.program()
        self.assertProblem(self.problems(extra="programs: [after-drak]\n"), "no programs/after-drak.md")

    def test_unpublished_program_known_only_to_the_intake(self):
        self.assertProblem(self.problems(extra="programs: [after-dark]\n"), "no programs/after-dark.md")
        self.addCleanup(setattr, lib, "EXTRA_PROGRAMS", set())
        lib.EXTRA_PROGRAMS = {"after-dark"}
        self.assertEqual(self.problems(extra="programs: [after-dark]\n"), [])

    def test_programs_must_be_a_list_without_repeats(self):
        self.program()
        self.assertProblem(self.problems(extra="programs: after-dark\n"), "should be a list")
        self.assertProblem(self.problems(extra="programs: [after-dark, after-dark]\n"), "'after-dark' twice")
        self.assertEqual(self.problems(extra="programs: []\n"), [])

    def test_check_one_sees_programs(self):
        self.program()
        self.problems()
        text = (self.root / "oregon" / "test-falls.yaml").read_text() + "programs: [nope]\n"
        self.assertTrue(any("no programs/nope.md" in x for x in lib.check_one(self.root, "oregon", "test-falls", text)))

    def test_program_rules(self):
        self.program(extra="colour: blue\nseason: [summer, monsoon]\nimage: sky.png\n")
        found = self.problems()
        for words in ("'colour' isn't a program field", "season should be a list", "image 'sky.png' isn't in programs/images/"):
            self.assertProblem(found, words)
        self.program(text="---\nname: \"AmbleBee: After Dark\"\n---\n")
        found = self.problems()
        for words in ("needs a tagline", "leave out", "the page is empty", "needs an about"):
            self.assertProblem(found, words)
        self.program(text="name: After Dark\n")
        self.assertProblem(self.problems(), "should start with a line of ---")

    def test_bad_file_name_and_long_text(self):
        self.program("After_Dark")
        self.assertProblem(self.problems(), "use lowercase letters")
        self.program("after-dark", extra=f"motto: {'x' * 61}\n")
        self.assertProblem(self.problems(), "motto is 61 characters")
        self.program("after-dark", text=PROGRAM.format(extra="").replace("about: After Dark is AmbleBee's night sky program.",
                                                                        "about: |\n  One.\n\n  Two."))
        self.assertProblem(self.problems(), "one plain paragraph")
        self.program("after-dark", text=PROGRAM.format(extra="") + "x" * 50001)
        self.assertProblem(self.problems(), "keep it to 50000")

    def test_image_and_template(self):
        (self.tmp / "programs" / "images").mkdir(parents=True)
        (self.tmp / "programs" / "images" / "sky.jpg").write_bytes(b"jpg")
        (self.tmp / "programs" / "_template.md").write_text("not a program", encoding="utf-8")
        self.program(extra="image: sky.jpg\nimage_x: 0.25\n")
        self.assertEqual(self.problems(), [])
        self.program(extra="image: sky.jpg\nimage_x: 2\n")
        self.assertProblem(self.problems(), "image_x should be a number")
        self.program(extra="image_x: 0.5\n")
        self.assertProblem(self.problems(), "no image for it")
        self.assertEqual(list(lib.load_programs(self.root)), ["after-dark"])

    def test_catalog_lists_programs_without_the_page(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import build_catalog
        self.program(extra="season: any\n")
        self.problems(extra="programs: [after-dark]\n")
        cat = build_catalog.build(self.root)
        self.assertEqual(cat["programs"], [{"id": "after-dark", "name": "After Dark", "tagline": "Bring back the stars.",
                                            "about": "After Dark is AmbleBee's night sky program.", "season": "any"}])
        self.assertEqual(cat["missions"][0]["programs"], ["after-dark"])


class ProgramPageTest(unittest.TestCase):
    """tools/build_programs.py: the page's Markdown, its section list, and nothing unsafe getting through."""

    def test_markdown(self):
        import build_programs as bp
        html, toc = bp.markdown("# Why it matters\n\nGo **look** *up*. [DarkSky](https://darksky.org)\n\n## Good lighting\n"
                                "- one\n- two\n\n> quiet\n\n<script>x</script> [bad](javascript:alert(1))\n\n# Why it matters")
        self.assertIn('<h2 id="why-it-matters">', html)
        self.assertIn('<h2 id="why-it-matters-2">', html)
        self.assertIn('<h3 id="good-lighting">', html)
        self.assertIn("<strong>look</strong> <em>up</em>", html)
        self.assertIn('<a href="https://darksky.org" rel="noopener" target="_blank">DarkSky</a>', html)
        self.assertIn("<ul><li>one</li><li>two</li></ul>", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn('href="javascript', html)
        self.assertEqual([t[1] for t in toc], ["why-it-matters", "good-lighting", "why-it-matters-2"])

    def test_page(self):
        import build_programs as bp
        p = {"id": "after-dark", "name": "After Dark", "tagline": "Bring back the stars.", "about": "The night sky.",
             "season": ["summer"], "body": "# One\n\nText."}
        page = bp.program_main(p, [], {}, lambda m: "")
        for bit in ('href="#program"', 'href="#missions"', 'href="#read-more"', 'data-season="summer"', "On this page",
                    "Jump to a section", "Missions for this program are on the way", "Field Notes for After Dark are on the way"):
            self.assertIn(bit, page)
        self.assertEqual(bp.badge_html({"programs": ["after-dark", "unknown"]}, {"after-dark": p}),
                         '<p class="prog-badge">Part of <a href="/programs/after-dark/">AmbleBee: After Dark</a></p>')


if __name__ == "__main__":
    unittest.main(verbosity=2)
