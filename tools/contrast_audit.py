"""Runs every browser test (tools/smoke_test.py) in dark mode, then light mode, and reports any text that's hard to
read against what is really behind it: pop-ups, sheets, nudges and menus included, since the tests open them all.

    python tools/contrast_audit.py            # both modes
    AUDIT_SCHEME=dark python tools/contrast_audit.py

Each time the page changes, every visible bit of text is measured against the colors under it (its own background,
or the nearest one behind it), and anything under 3:1 is noted once: where, what it says, and the two colors.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import smoke_test as st  # noqa: E402

CHECK = r"""
(() => {
  const found = window.__lowContrast = window.__lowContrast || {};
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (top, under) => { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + under[i] * (1 - a)).concat([1]); };
  const lum = (c) => { const v = c.slice(0, 3).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const hex = (c) => "#" + c.slice(0, 3).map(x => Math.round(x).toString(16).padStart(2, "0")).join("").toUpperCase();
  function behind(el) {   // the solid color under el, or null when an image or gradient is in the way
    const layers = [];
    const at = el.getBoundingClientRect(), x = at.left + at.width / 2, y = at.top + at.height / 2;
    for (let e = el; e; e = e.parentElement) {
      // a sliding toggle (AmbleUtil.slidePill): the pill under the picked segment is a sibling, not an ancestor
      const thumb = e.classList.contains("seg-live") && e.querySelector(":scope > .seg-thumb");
      if (thumb) {
        const r = thumb.getBoundingClientRect(), t = parse(getComputedStyle(thumb).backgroundColor);
        if (t && t[3] > 0 && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) { layers.push(t); if (t[3] >= 1) break; }
      }
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== "none") return null;
      const b = parse(cs.backgroundColor);
      if (b && b[3] > 0) { layers.push(b); if (b[3] >= 1) break; }
      if (e.tagName === "DIALOG" && e.open && !(b && b[3] >= 1)) break;
    }
    let c = [255, 255, 255, 1];
    if (!layers.length || layers[layers.length - 1][3] < 1) c = parse(getComputedStyle(document.documentElement).backgroundColor) || c;
    for (let i = layers.length - 1; i >= 0; i--) c = over(layers[i], c);
    return c;
  }
  function where(el) {
    const parts = [];
    for (let e = el; e && e !== document.body && parts.length < 4; e = e.parentElement) {
      parts.unshift(e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (e.classList.length ? "." + [...e.classList].slice(0, 2).join(".") : ""));
      if (e.id) break;
    }
    return parts.join(" > ");
  }
  function scan() {
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    for (let n; (n = walk.nextNode());) {
      const el = n.parentElement;
      if (!el || seen.has(el) || !n.textContent.trim()) continue;
      seen.add(el);
      if (el.closest("[hidden],[aria-hidden=true],script,style,noscript,option,svg,[disabled]")) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.top > innerHeight * 3) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === "hidden" || +cs.opacity < .2) continue;
      let op = 1; for (let e = el; e; e = e.parentElement) op *= +getComputedStyle(e).opacity;
      if (op < .2) continue;
      const fg = parse(cs.color), bg = behind(el);
      if (!fg || !bg) continue;
      const rr = ratio(over(fg, bg), bg);
      if (rr < 3) {
        const k = where(el) + " | " + hex(fg) + " on " + hex(bg);
        if (!found[k]) found[k] = { where: where(el), text: n.textContent.trim().slice(0, 60), fg: hex(fg), bg: hex(bg), ratio: +rr.toFixed(2), page: location.pathname + location.hash };
      }
    }
  }
  // in dark mode: a light box (a pop-up or nudge that stayed light) is out of place even when its text reads fine
  function patches() {
    if (!matchMedia("(prefers-color-scheme: dark)").matches) return;
    document.querySelectorAll("body *").forEach(el => {
      if (el.closest("[hidden],svg,img,video,canvas,picture,iframe")) return;
      if (el.matches(".foot-tip")) return;   // the footer's icon names: white on purpose (Max, Dec 2026), and the footer is dark in both modes
      const cs = getComputedStyle(el), b = parse(cs.backgroundColor);
      if (!b || b[3] < .6 || lum(b) < .45) return;
      const r = el.getBoundingClientRect();
      if (r.width < 60 || r.height < 24 || r.bottom < 0 || r.top > innerHeight * 3 || cs.visibility === "hidden") return;
      const k = "light box: " + where(el) + " | " + hex(b);
      if (!found[k]) found[k] = { where: "LIGHT BOX " + where(el), text: (el.innerText || "").trim().slice(0, 60), fg: "-", bg: hex(b), ratio: 0, page: location.pathname + location.hash };
    });
  }
  let t = null;
  const later = () => { clearTimeout(t); t = setTimeout(() => { scan(); patches(); }, 120); };
  const start = () => { new MutationObserver(later).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true }); later(); };
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
  window.__scanNow = () => { scan(); patches(); };
})();
"""


def run(scheme):
    pages, found = [], {}
    real_new_context = None

    def patched_open(self, path="/", viewport=st.DESKTOP, first_visit=False, watch=None):
        nonlocal real_new_context
        browser = self.browser
        if real_new_context is None:
            real_new_context = browser.new_context

            def new_context(**kw):
                ctx = real_new_context(**{**kw, "color_scheme": scheme})
                ctx.add_init_script(CHECK)
                ctx.on("page", lambda p: pages.append(p))
                return ctx
            browser.new_context = new_context
        return original_open(self, path, viewport, first_visit, watch)

    def harvest():
        for p in pages:
            try:
                if p.is_closed():
                    continue
                p.evaluate("window.__scanNow && window.__scanNow()")
                for k, v in (p.evaluate("window.__lowContrast || {}") or {}).items():
                    found.setdefault(k, v)
            except Exception:  # noqa: BLE001  a page that navigated away or closed
                pass
        pages.clear()

    original_open = st.Site.open
    st.Site.open = patched_open
    tests = [(n, f) for n, f in vars(st).items() if n.startswith("t_")]
    for name, fn in tests:   # harvest after each test, before its pages go
        def wrapped(site, catalog, fn=fn):
            try:
                fn(site, catalog)
            finally:
                harvest()
        setattr(st, name, wrapped)
    try:
        sys.argv = [sys.argv[0]]
        st.main()
    except SystemExit as e:   # failed tests, or no built site: say so, since the report alone would read as all clear
        if e.code:
            print(f"  ({scheme}) {e.code}")
    finally:
        st.Site.open = original_open
    return found


if __name__ == "__main__":
    schemes = [os.environ["AUDIT_SCHEME"]] if os.environ.get("AUDIT_SCHEME") else ["dark", "light"]
    report = {s: run(s) for s in schemes}
    out = Path(os.environ.get("AUDIT_OUT", "/tmp/contrast_audit.json"))
    out.write_text(json.dumps(report, indent=1))
    for s, f in report.items():
        print(f"\n== {s}: {len(f)} hard-to-read spots")
        for v in sorted(f.values(), key=lambda v: v["ratio"]):
            print(f"  {v['ratio']:>4}  {v['fg']} on {v['bg']}  {v['where']}  “{v['text']}”  ({v['page']})")
