"""Browser tests: After the adventure photo cards (BETA) from Mark done (site/js/photocard.js).

Run just these: SMOKE_FILE=photo_cards python tools/smoke_test.py (the runner and its options are in tools/smoke_test.py).
"""
from smoke.helpers import mark


def test_photo(w=600, h=400):
    """A made-up photo (sky over grass) as PNG bytes, so the photo card tests never touch a real picture."""
    import struct
    import zlib
    rows = b"".join(b"\x00" + (bytes((120, 170, 220)) if y < h // 2 else bytes((60, 110, 70))) * w for y in range(h))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def add_photo(page):
    page.set_input_files(".pc-dialog .pc-file", {"name": "trip.png", "mimeType": "image/png", "buffer": test_photo()})
    page.wait_for_selector(".pc-dialog.has-photo")


def t_photo_card_from_mark_done_stays_on_the_device(site, catalog):
    """After the adventure (BETA): Mark done offers a photo card; each shape draws at its own size, the zoom never
    goes below filling the frame, and the photo is never sent anywhere."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method != "GET" else None)   # a photo could only leave in a POST or PUT
    mark(page)
    page.click(".done-title .pc-open")
    page.wait_for_selector(".pc-dialog[open]")
    assert page.inner_text(".pc-dialog h2 .beta-tag").lower() == "beta", "it says it's a beta"
    assert "never leaves this device" in page.inner_text(".pc-promise") and "never uploads or stores it" in page.inner_text(".pc-promise")
    assert page.is_disabled(".pc-save"), "nothing to save before there's a photo"
    assert page.evaluate("document.activeElement.classList.contains('pc-choose')"), "it starts at Choose a photo"
    before = len(sent)
    add_photo(page)
    sizes = page.evaluate("AmblePhotoCard.shapes")
    for shape, (w, h) in {"portrait": (1080, 1350), "landscape": (1620, 1080), "square": (1080, 1080), "story": (1080, 1920)}.items():
        assert (sizes[shape]["w"], sizes[shape]["h"]) == (w, h), shape
        page.check(f".pc-shape input[value={shape}]")
        page.wait_for_function(f"() => {{ const c = document.querySelector('.pc-canvas'); return Math.abs(c.width / c.height - {w / h}) < 0.01; }}")
    page.check(".pc-shape input[value=square]")
    page.press(".pc-canvas", "-")
    assert page.input_value(".pc-slider") == "100", "zooming out stops when the photo just fills the frame"
    page.click(".pc-zoomrow [aria-label='Zoom in']")
    assert int(page.input_value(".pc-slider")) > 100 and "Zoom 1" in page.inner_text(".pc-zoom")
    page.click("text=Fit whole photo")
    assert page.get_attribute(".pc-tools [aria-pressed]", "aria-pressed") == "true" and "Whole photo" in page.inner_text(".pc-zoom")
    page.click(".pc-tools >> text=Reset")
    assert page.input_value(".pc-slider") == "100" and page.get_attribute(".pc-tools [aria-pressed]", "aria-pressed") == "false"
    page.fill(".pc-line", "x" * 120)
    assert len(page.input_value(".pc-line")) == 80, "the line stops at 80 characters"
    with page.expect_download() as download:
        page.click(".pc-save")
    assert download.value.suggested_filename == f"amblebee-{mission['id']}-square.jpg", download.value.suggested_filename
    assert len(sent) == before, sent[before:]
    assert not [k for k in page.evaluate("Object.keys(localStorage)") if "photo" in k], "nothing about the photo is kept"
    page.keyboard.press("Escape")
    page.wait_for_selector(".pc-dialog", state="detached")
    assert page.evaluate("document.activeElement.classList.contains('pc-open')"), "focus goes back to the button"


def t_photo_card_date_asks_before_changing_the_completion(site, catalog):
    """The card's "When did you go?" starts at the completion's day; a new day asks Yes/No, and only Yes changes it."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.fill('.done-box input[type="date"]', "2026-06-21")
    page.wait_for_function("() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at.startsWith('2026-06-21')")
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li .pc-open")
    page.click(".me-list li .pc-open")
    page.wait_for_selector(".pc-dialog[open]")
    assert page.input_value(".pc-dialog input[type=date]") == "2026-06-21", "prefilled from the completion"
    assert page.get_attribute(".pc-switch", "aria-checked") == "true", "the date shows on the card unless switched off"
    page.click(".pc-switch")
    assert page.get_attribute(".pc-switch", "aria-checked") == "false"
    page.fill(".pc-dialog input[type=date]", "2026-06-19")
    ask = page.inner_text(".pc-ask")
    assert "Also change when you did it in Your missions?" in ask and "June 21, 2026 becomes June 19, 2026" in ask, ask
    page.click(".pc-no")
    assert page.is_hidden(".pc-ask")
    day = "() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at"
    assert page.evaluate(day).startswith("2026-06-2"), "No leaves Your missions alone"
    page.fill(".pc-dialog input[type=date]", "2026-06-18")
    page.click(".pc-yes")
    page.wait_for_function("() => new Date(JSON.parse(localStorage.getItem('amble.done')).done[0].done_at).getDate() === 18")
    page.click(".pc-close")
    page.wait_for_selector(".pc-dialog", state="detached")
    assert "Jun 18, 2026" in page.inner_text(".me-list li"), page.inner_text(".me-list li")
