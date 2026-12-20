"""Browser tests: pack maturity: a pack page's tier card, the pack picked in the list, and the map's tier colors
(tools/build_pages.py, site/js/packfilter.js, site/js/map.js; docs/systems/mission-packs.md).

Run just these: SMOKE_FILE=packs python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
from smoke.harness import PHONE


# ---------- pack maturity (docs/systems/mission-packs.md) ----------

def tier_for(catalog, pack_id):
    """The tier catalog.json gives a pack, and its row in the tier table."""
    p = next(p for p in catalog["packs"] if p["id"] == pack_id)
    return p, next(t for t in catalog["tiers"] if t["id"] == p["tier"])


def a_place_pack(catalog):
    return max((p for p in catalog["packs"] if p.get("tier")), key=lambda p: p["count"])


def t_pack_page_says_how_far_along_it_is(site, catalog):
    """A place's pack page leads with its tier and the whole pack's count; Amble Anywhere has none."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open(f"/packs/{p['id']}/")
    card = page.inner_text(".tier-card")
    assert t["name"].upper() in card.upper() and f"{p['count']} mission" in card and p["location"] in card, card
    assert (page.locator(".tier-card .tier-links a").count() == 2) == t["invite"], "the smaller tiers invite a spot"
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page = site.open("/packs/anywhere/")
        assert page.locator(".tier-card").count() == 0, "Amble Anywhere isn't a place: no tier"


def t_all_missions_picks_a_pack_and_shows_its_tier_first(site, catalog):
    """All Missions with one place's pack picked: its card leads the grid, full width, whatever the other filters leave;
    it isn't a result. Every state, or Amble Anywhere: no card."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open("/search/?in=missions")
    page.wait_for_selector(".pf-pack")
    assert page.locator(".tier-card").count() == 0, "no card for every state"
    page.select_option(".pf-pack", p["id"])
    page.wait_for_selector(".pack-cards > .tier-card")
    assert page.evaluate("document.querySelector('.pack-cards').firstElementChild.classList.contains('tier-card')")
    grid, card = page.locator(".pack-cards").first.bounding_box(), page.locator(".pack-cards > .tier-card").bounding_box()
    assert abs(card["width"] - grid["width"]) < 2, "the card spans the whole grid"
    assert t["name"].upper() in page.inner_text(".tier-card").upper() and f"{p['count']} mission" in page.inner_text(".tier-card")
    shown = page.locator(".pack-cards a.card:not([hidden])").count()
    assert f"Showing {shown} of" in page.inner_text(".pf-count"), "the count is the missions, not the card"
    page.fill(".pf-search", "zzqxv nothing like this")
    page.wait_for_timeout(400)
    assert page.locator(".pack-cards > .tier-card").is_visible(), "nothing matches: the card stays"
    assert f"{p['count']} mission" in page.inner_text(".tier-card"), "and keeps the whole pack's count"
    page.fill(".pf-search", "")
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page.select_option(".pf-pack", "anywhere")
        page.wait_for_timeout(300)
        assert page.locator(".tier-card").count() == 0, "Amble Anywhere: no tier"
    page.select_option(".pf-pack", "all")
    page.wait_for_timeout(300)
    assert page.locator(".tier-card").count() == 0


def t_map_colors_states_by_tier_and_the_state_card_sits_in_the_header(site, catalog):
    """The US map's key is the six tiers with their ranges, and each state says its tier and count without color; a
    state's own view has the card in the header, right of the title (under it on a phone); Amble Anywhere has none."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    keys = page.eval_on_selector_all("#map-key span", "s => s.map(x => x.textContent)")
    assert keys == [f"{x['name']} ({x['min']}{'' if x['min'] == x['max'] else '+' if x['max'] is None else '–' + str(x['max'])})"
                    for x in catalog["tiers"]], keys
    label = page.get_attribute(f"#map-svg a.us-st[href='#{p['id']}']", "aria-label")
    assert label == f"{p['location']} · {t['name']} · {p['count']} mission{'' if p['count'] == 1 else 's'}", label
    page.goto(site.base + f"/map/#{p['id']}")
    page.wait_for_selector("#map-tier .tier-card")
    tier, svg, side_, h1 = (page.locator(x).bounding_box() for x in ("#map-tier", "#map-svg", "#map-side", "#map-page h1"))
    assert tier["x"] >= h1["x"] + h1["width"] - 1 and tier["y"] < h1["y"] + h1["height"], "in the header, right of the title"
    assert tier["y"] + tier["height"] <= min(svg["y"], side_["y"]) + 1, "above the map and the list, not pushing the list down"
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page.goto(site.base + "/map/#anywhere")
        page.wait_for_selector("#map-side li.mi")
        assert page.is_hidden("#map-tier"), "Amble Anywhere: no tier card"
    phone = site.open(f"/map/#{p['id']}", PHONE)
    phone.wait_for_selector("#map-tier .tier-card")
    tier, svg = phone.locator("#map-tier").bounding_box(), phone.locator("#map-svg").bounding_box()
    assert tier["y"] + tier["height"] <= svg["y"] + 1, "on a phone the card comes before the map"
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing wider than a phone"
