/* Small helpers every page's scripts share. Loaded on every page (the shared <head> in tools/build_pages.py) before
   any other script, so the others can start with `var U = window.AmbleUtil;`. */
(function () {
  "use strict";

  // add a child (a node, text, or a list of them) to an element; null and false are skipped
  function add(e, kid) {
    if (kid == null || kid === false) return;
    if (Array.isArray(kid)) { kid.forEach(function (k) { add(e, k); }); return; }
    e.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }

  // el("p", { class: "x", text: "hi", onclick: fn, hidden: true }, child, child...)
  function el(tag, attrs) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) add(e, arguments[i]);
    return e;
  }

  function pad(n) { return ("0" + n).slice(-2); }
  function ymd(t) { return t.getFullYear() + "-" + pad(t.getMonth() + 1) + "-" + pad(t.getDate()); }   // the visitor's own calendar day
  function today() { return ymd(new Date()); }

  // this browser's storage, as JSON; private modes that refuse it just get the fallback
  function load(k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function save(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* fine */ } }

  // A US ZIP code's state, from its first three digits (USPS ranges), as a two-letter code; "" for military, territories
  // and anything unknown. Used only to count which state someone looked from: the ZIP itself is never sent anywhere.
  var ZIP3 = [[5, 5, "ny"], [10, 27, "ma"], [28, 29, "ri"], [30, 38, "nh"], [39, 49, "me"], [50, 54, "vt"], [55, 55, "ma"],
    [56, 59, "vt"], [60, 69, "ct"], [70, 89, "nj"], [100, 149, "ny"], [150, 196, "pa"], [197, 199, "de"], [200, 200, "dc"],
    [201, 201, "va"], [202, 205, "dc"], [206, 219, "md"], [220, 246, "va"], [247, 268, "wv"], [270, 289, "nc"], [290, 299, "sc"],
    [300, 319, "ga"], [320, 339, "fl"], [341, 349, "fl"], [350, 369, "al"], [370, 385, "tn"], [386, 397, "ms"], [398, 399, "ga"],
    [400, 427, "ky"], [430, 459, "oh"], [460, 479, "in"], [480, 499, "mi"], [500, 528, "ia"], [530, 549, "wi"], [550, 567, "mn"],
    [569, 569, "dc"], [570, 577, "sd"], [580, 588, "nd"], [590, 599, "mt"], [600, 629, "il"], [630, 658, "mo"], [660, 679, "ks"],
    [680, 693, "ne"], [700, 714, "la"], [716, 729, "ar"], [730, 732, "ok"], [733, 733, "tx"], [734, 749, "ok"], [750, 799, "tx"],
    [800, 816, "co"], [820, 831, "wy"], [832, 838, "id"], [840, 847, "ut"], [850, 865, "az"], [870, 884, "nm"], [885, 885, "tx"],
    [889, 898, "nv"], [900, 961, "ca"], [967, 968, "hi"], [970, 979, "or"], [980, 994, "wa"], [995, 999, "ak"]];
  function zipState(zip) {
    if (!/^\d{5}$/.test(zip || "")) return "";
    if (zip === "96799") return "as";   // American Samoa shares Hawaii's 967 start, 2,600 miles south of it
    var n = +zip.slice(0, 3);
    for (var i = 0; i < ZIP3.length; i++) if (n >= ZIP3[i][0] && n <= ZIP3[i][1]) return ZIP3[i][2];
    return "";
  }
  // "97201" or "Portland, OR": its state as a two-letter code, or "" ("your location", outside the US)
  function placeState(label) {
    var m = /,\s*([A-Za-z]{2})$/.exec(label || "");
    return m ? m[1].toLowerCase() : zipState(label);
  }

  // The "These work anywhere" note on Anywhere missions (the homepage's open mission and each mission's own page).
  // Hidden for good once someone closes it: kept in this browser (localStorage), or for this visit if the browser won't.
  var NOTE = "amble.nearnote", noteGone = false;
  function noteHidden() {
    if (noteGone) return true;
    try { if (localStorage.getItem(NOTE)) return true; } catch (e) { /* try the visit's own storage */ }
    try { if (sessionStorage.getItem(NOTE)) return true; } catch (e) { /* in memory, then */ }
    return false;
  }
  function hideNote() {
    noteGone = true;
    try { localStorage.setItem(NOTE, "hidden"); } catch (e) { try { sessionStorage.setItem(NOTE, "hidden"); } catch (e2) { /* in memory */ } }
    if (window.ambleTrack) window.ambleTrack("near_note", { item: "hide" });
  }
  function hasPlace() { try { return !!localStorage.getItem("amble.zip"); } catch (e) { return false; } }
  // tapped the note's link: remembered for this visit, so a ZIP set right after counts as coming from the note
  function noteTapped() {
    try { sessionStorage.setItem("amble.fromnote", "1"); } catch (e) { /* fine */ }
    if (window.ambleTrack) window.ambleTrack("near_note", { item: "tap" });
  }
  function noteFollowed() {
    try { if (!sessionStorage.getItem("amble.fromnote")) return false; sessionStorage.removeItem("amble.fromnote"); return true; } catch (e) { return false; }
  }
  // a mission's own page (tools/build_pages.py writes the note, hidden, on Anywhere missions only)
  var pageNote = document.querySelector("[data-near-note]");
  if (pageNote && !noteHidden() && !hasPlace()) {
    pageNote.hidden = false;
    var x = pageNote.querySelector(".note-x"), go = pageNote.querySelector("a");
    if (x) x.addEventListener("click", function () { hideNote(); pageNote.hidden = true; });
    if (go) go.addEventListener("click", noteTapped);
  }

  // Well-known cities outside the US that also name US towns (London, OH / KY / AR…). Searching one of these with no
  // state gives the US towns as usual, plus a note that AmbleBee covers the US only for now.
  var FOREIGN = ("london paris dublin toronto berlin rome madrid barcelona lisbon amsterdam brussels vienna prague " +
    "moscow sydney melbourne auckland tokyo delhi cairo lima liverpool edinburgh " +
    "glasgow belfast cardiff florence venice milan naples geneva zurich warsaw budapest stockholm " +
    "oslo copenhagen helsinki montreal ottawa calgary edmonton winnipeg quebec halifax mexico guadalajara").split(" ");
  function foreignCity(text) {
    var name = String(text || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z ]/g, " ")
      .replace(/\b(city|uk|england|france|ireland|canada|italy|spain|germany|australia)\b/g, " ").replace(/\s+/g, " ").trim();
    return FOREIGN.indexOf(name) >= 0;
  }
  var US_ONLY = "Missions are US-only for now.";

  // A send that failed without one of AmbleBee Intake's own messages (its errors always come as {"error": "…"}): say
  // roughly what happened from the status alone, never the raw answer. A 429 or 5xx like this comes from something in
  // front of the intake (the tunnel, a proxy), not the intake itself. kept = what's still safe ("Everything you typed is
  // still here."), added after the 5xx wording. Anything else keeps the caller's own fallback.
  function trouble(status, fallback, kept) {
    if (status === 429) return "We're getting a lot right now. Please wait a minute and try again.";
    if (status >= 500) return "Our server hit a snag." + (kept ? " " + kept : "") + " Please try again in a minute.";
    return fallback;
  }

  // "Saved to your profile." only when it is (WEB-33). The line rewrites itself after each sync, so it never goes stale.
  var SAVING = "Saving to your profile…", ON_DEVICE = "Saved on this device. It'll reach your profile when we're back online.";
  function savedText(saved, local) {
    var P = window.AmbleProfile, w = P && P.where ? P.where() : P && P.has && P.has() ? "profile" : "local";
    return w === "profile" ? saved : w === "saving" ? SAVING : w === "device" ? ON_DEVICE : local;
  }
  function savedLine(saved, local) {
    var p = document.createElement("p");
    p.className = "hint saved-where";
    p.textContent = savedText(saved, local);
    p.dataset.saved = saved; p.dataset.local = local;
    return p;
  }
  window.addEventListener("amble:profile", function () {
    var all = document.querySelectorAll(".saved-where");
    for (var i = 0; i < all.length; i++) all[i].textContent = savedText(all[i].dataset.saved, all[i].dataset.local);
  });

  // AmbleBee Intake; also in connect-src (CSP in tools/build_pages.py). A local preview (tools/preview.sh) is built with
  // <meta name="amble-intake">: a local Intake's address, or "off", which keeps every call on the preview server itself,
  // so trying the site on your computer never sends a form, a count or a profile to the live Intake.
  var API = (function () {
    var m = document.querySelector('meta[name="amble-intake"]'), v = m && m.getAttribute("content");
    if (!v) return "https://amblebee-intake.tail58116.ts.net";
    return v === "off" ? location.origin + "/intake-off" : v.replace(/\/+$/, "");
  })();

  // ---------- site notice: planned maintenance (INT-29) ----------
  // Before the intake goes offline on purpose (an update, a restart), it posts /notice.json straight to GitHub and waits
  // until it's live here. Every page reads it: a heads-up banner before the start, then a maintenance banner, and while
  // it's on every call to the intake stops right here (nothing is sent; what you do is kept on this device as usual and
  // goes out once we're back). After the "until" time it stays up and says it's taking longer, until it's cleared.
  //   {"id": "...", "notice": {"start": ISO, "until": ISO or null, "note": "plain text"}}   or   {"id": "...", "notice": null}
  var NOTICE_KEY = "amble.notice", notice = load(NOTICE_KEY, null), noticePhase = "none", noticeBar = null;
  function phaseOf(n, now) {
    if (!n || !n.start) return "none";
    var s = Date.parse(n.start), u = n.until ? Date.parse(n.until) : NaN;
    if (isNaN(s)) return "none";
    if (now < s) return "upcoming";
    return !isNaN(u) && now >= u ? "overdue" : "active";
  }
  function blocking() { return noticePhase === "active" || noticePhase === "overdue"; }
  function when(iso) {
    var t = new Date(iso);
    try {
      return t.toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" });
    } catch (e) { return t.toString(); }
  }
  function timeOnly(iso) {
    try { return new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", timeZoneName: "short" }); } catch (e) { return when(iso); }
  }
  function sameDay(a, b) { return new Date(a).toDateString() === new Date(b).toDateString(); }
  function noticeText(n, phase) {
    var note = n.note ? " " + n.note : "";
    if (phase === "upcoming") return { lead: "Heads-up: planned maintenance", text: when(n.start) +
      (n.until ? " until " + (sameDay(n.start, n.until) ? timeOnly(n.until) : when(n.until)) : ", until further notice") +
      ". Suggestions, messages, votes and profile syncing will pause while we work." + note };
    var back = phase === "overdue" ? "It's taking a little longer than planned. We'll be back soon."
      : n.until ? "We expect to be back " + when(n.until) + "." : "We'll be back as soon as we can.";
    return { lead: phase === "overdue" ? "Still under maintenance" : "AmbleBee is under maintenance",
             text: back + note + " Missions still work. Anything you mark or plan is kept on this device and sent once we're back." };
  }
  function noticeMessage() {     // for forms and the profile bar: what to say instead of "can't reach the server"
    if (!blocking()) return "";
    var t = noticeText(notice, noticePhase);
    return t.lead + ". " + t.text;
  }
  function drawNotice() {
    if (!document.body) return;
    if (noticePhase === "none") { if (noticeBar) { noticeBar.remove(); noticeBar = null; } return; }
    var t = noticeText(notice, noticePhase);
    if (!noticeBar) {
      noticeBar = el("div", { class: "site-notice", role: "status" });
      document.body.insertBefore(noticeBar, document.body.firstChild);
    }
    noticeBar.className = "site-notice is-" + noticePhase;
    noticeBar.replaceChildren(el("div", { class: "site-notice-in" }, el("b", { text: t.lead + ". " }), t.text));
  }
  function setNotice(n) {
    var was = noticePhase;
    notice = n && n.start ? n : null;
    save(NOTICE_KEY, notice);
    noticePhase = phaseOf(notice, Date.now());
    drawNotice();
    if (was !== noticePhase) {
      try { window.dispatchEvent(new CustomEvent("amble:notice", { detail: { phase: noticePhase, was: was } })); } catch (e) { /* old browser */ }
    }
  }
  noticePhase = phaseOf(notice, Date.now());     // what this browser last saw, until the fresh copy arrives
  var rawFetch = window.fetch ? window.fetch.bind(window) : null;
  function readNotice() {
    if (!rawFetch) return Promise.resolve();
    return rawFetch("/notice.json", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : { notice: null }; })
      .then(function (j) { setNotice(j && j.notice); }, function () { drawNotice(); /* offline: keep what we had */ });
  }
  // the intake waits for this before its first call on a page, but never long: a slow notice.json (GitHub Pages having
  // a moment) goes by what this browser saw last, and the fresh copy still lands when it comes
  function soon(p) { return Promise.race([p, new Promise(function (ok) { setTimeout(ok, 1500); })]); }
  var noticeReady = soon(readNotice());
  // a page left open: the phase moves on with the clock, and while there's a notice we look for a newer one now and then
  var lastRead = Date.now();
  setInterval(function () {
    if (notice && Date.now() - lastRead > 120000) { lastRead = Date.now(); noticeReady = soon(readNotice()); return; }
    var p = phaseOf(notice, Date.now());
    if (p !== noticePhase) setNotice(notice);
  }, 15000);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", drawNotice); else drawNotice();
  // while it's on, calls to the intake stop here: they fail like a dropped connection (every caller already copes with
  // that), without waiting on a server that's switched off
  function toIntake(u) { var s = typeof u === "string" ? u : u && u.url; return typeof s === "string" && s.indexOf(API) === 0; }
  function down() { return Promise.reject(new TypeError("AmbleBee is under maintenance")); }
  if (rawFetch) {
    window.fetch = function (u) {
      if (!toIntake(u)) return rawFetch.apply(window, arguments);
      var args = arguments;
      if (blocking()) return down();
      return noticeReady.then(function () { return blocking() ? down() : rawFetch.apply(window, args); });
    };
  }

  // ---------- pack maturity (docs/systems/mission-packs.md) ----------
  // The card that says how far along a place's pack is: its tier, the whole pack's live missions, a few kind words, and
  // for the smaller tiers a way to help. Same markup as tier_card() in tools/build_pages.py (the pack pages). pack and
  // tiers come from catalog.json; null for Amble Anywhere, or when there's no proper count (never a guessed "On the Horizon").
  function tierOf(pack, tiers) {
    if (!pack || !pack.tier || !pack.location || !Array.isArray(tiers) || typeof pack.count !== "number") return null;
    for (var i = 0; i < tiers.length; i++) if (tiers[i].id === pack.tier) return tiers[i];
    return null;
  }
  function tierCard(pack, tiers, extra) {
    var t = tierOf(pack, tiers);
    if (!t) return null;
    var n = pack.count;
    return el("section", { class: "tier-card tier-" + t.id + (extra ? " " + extra : ""), "aria-label": "How far along " + (pack.name || pack.location) + " is" },
      el("p", { class: "tier-line" },
        el("span", { class: "tier-dot", style: "background:" + t.fill + ";border-color:" + t.edge, "aria-hidden": "true" }),
        el("b", { class: "tier-name", text: t.name }), " ",
        el("span", { class: "tier-n", text: n + (n === 1 ? " mission" : " missions") + " in this pack" })),
      el("p", { class: "tier-about", text: t.about.replace("{location}", pack.location) }),
      t.invite ? el("p", { class: "tier-links" },
        el("a", { href: "/contribute/?pack=" + encodeURIComponent(pack.id) + "#suggest", text: "Know somewhere worth exploring? Send us your spot." }),
        " ", el("span", { "aria-hidden": "true", text: "·" }), " ",
        el("a", { href: "/packs/anywhere/", text: "Explore Amble Anywhere" })) : null);
  }

  // how a scripted scroll moves: "smooth", or "auto" (a jump) when the visitor asked for less motion. The stylesheet's
  // reduced-motion rule can't reach a scroll a script asks for with behavior: "smooth", so every such scroll uses this.
  function scrollHow() { return window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"; }

  // A request ID for each thing sent to Intake (WEB-35, WEB-39): sending the same words again, like a retry after a slow
  // answer that looked like a failure, reuses it, so Intake keeps one copy; changing anything makes a new one. Kept for
  // this tab, so a reload in between still counts as the same send. sent(kind) clears it once the send goes through.
  function newId() {
    var a = new Uint8Array(16);
    if (window.crypto && crypto.getRandomValues) crypto.getRandomValues(a);
    else for (var i = 0; i < a.length; i++) a[i] = Math.floor(Math.random() * 256);
    return btoa(String.fromCharCode.apply(null, a)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function requestId(kind, data) {
    var sig = JSON.stringify(data, function (k, v) { return k === "elapsed_ms" || k === "request_id" ? undefined : v; });
    var key = "amble.rid." + kind, was = null;
    try { was = JSON.parse(sessionStorage.getItem(key) || "null"); } catch (e) { /* private mode: this send only */ }
    if (was && was.id && was.sig === sig) return was.id;
    var id = newId();
    try { sessionStorage.setItem(key, JSON.stringify({ id: id, sig: sig })); } catch (e) { /* as above */ }
    return id;
  }
  function sent(kind) { try { sessionStorage.removeItem("amble.rid." + kind); } catch (e) { /* nothing kept */ } }

  // A sliding pill for a segmented toggle: the moods (Anything / A date / An adventure), the Filters tabs, mi / km.
  // One .seg-thumb inside the group glides to the picked segment, whatever the segments' widths. picked() returns the
  // element to sit under. Until this runs (or without it), the picked segment wears its own pill: .seg-live hands the
  // pill to the thumb. The slide is off with reduced motion (style.css). Returns place(), to call after a change made
  // in code (a link's ?mode=, Clear all) rather than by a tap.
  function slidePill(group, picked) {
    var thumb = el("span", { class: "seg-thumb", "aria-hidden": "true" }), shown = false;
    group.insertBefore(thumb, group.firstChild);
    function place() {
      var on = picked(), g = group.getBoundingClientRect();
      if (!on || !g.width) { shown = false; return; }   // hidden (a closed panel, the other tab): placed once it shows
      var r = on.getBoundingClientRect();
      if (!shown) group.classList.remove("seg-glide");   // the first showing jumps straight there, no slide in
      thumb.style.width = r.width + "px";
      thumb.style.height = r.height + "px";
      thumb.style.transform = "translate(" + (r.left - g.left - group.clientLeft) + "px, " + (r.top - g.top - group.clientTop) + "px)";
      group.classList.add("seg-live");
      if (!shown) { shown = true; void thumb.offsetWidth; group.classList.add("seg-glide"); }
    }
    group.addEventListener("change", place);
    group.addEventListener("click", function () { requestAnimationFrame(place); });
    if (window.ResizeObserver) {   // a font arriving, a phone turning, a panel opening
      // placed on the next frame, not inside the callback: moving the pill there can resize what's watched, which
      // WebKit reports as an error ("ResizeObserver loop completed with undelivered notifications")
      var queued = false;
      var ro = new ResizeObserver(function () {
        if (queued) return;
        queued = true;
        requestAnimationFrame(function () { queued = false; place(); });
      });
      ro.observe(group);
      Array.prototype.forEach.call(group.children, function (c) { if (c !== thumb) ro.observe(c); });
    }
    place();
    return place;
  }

  window.AmbleUtil = {
    API: API, tierOf: tierOf, tierCard: tierCard, scrollHow: scrollHow,
    add: add, el: el, slidePill: slidePill, pad: pad, requestId: requestId, sent: sent, ymd: ymd, today: today, load: load, save: save,
    placeState: placeState, foreignCity: foreignCity, US_ONLY: US_ONLY, trouble: trouble, savedLine: savedLine, noteHidden: noteHidden, hideNote: hideNote, noteTapped: noteTapped, noteFollowed: noteFollowed,
    notice: { ready: function () { return noticeReady; }, phase: function () { return noticePhase; }, blocking: blocking, message: noticeMessage, current: function () { return notice; } }
  };
})();
