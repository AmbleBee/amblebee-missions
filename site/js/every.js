/* Search (/search/), "Start with a place": your home state on top, or a way to set one, and the Every state card.
   The home state is the one in your profile's settings (done.js: settings().home_state, also used by the Home Sweet
   Home stamp), so it's the same on every device your profile is on.
   The Every state card (docs/systems/mission-discovery.md) follows the tray's Distance from (site/js/packfilter.js
   says so with an "amble:place" event; nothing leaves the page): your state first, then the states that border it,
   then the closest others, up to six, each with how far its nearest mission is. With no place set but a home state,
   it's that state and its neighbors; with neither, the six biggest states, as built. The borders table is
   tools/state_borders.py, put on the card by tools/build_pages.py. Without JavaScript the page is the plain list. */
(function () {
  "use strict";
  var slot = document.getElementById("home-slot"), card = document.getElementById("st-card");
  var bank = document.getElementById("st-all-chips");
  if (!slot || !card || !bank) return;

  function el(tag, attrs) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (k === "text") n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]); });
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) n.append(arguments[i]);
    return n;
  }
  var SETTINGS = "/me/settings/#for-stamps";
  var SHOWN = 6;
  var borders = {};
  try { borders = JSON.parse(card.getAttribute("data-borders") || "{}"); } catch (e) { borders = {}; }
  // every state with missions, biggest first (as built): its chip, code and where its missions are
  var states = Array.prototype.map.call(bank.content.querySelectorAll(".st-chip"), function (a) {
    return { a: a, pack: a.dataset.pack, st: a.dataset.st, name: a.dataset.name, count: a.dataset.count, desc: a.dataset.desc,
      pts: (a.dataset.pts || "").split(";").filter(Boolean).map(function (p) { return p.split(",").map(Number); }) };
  });
  var byPack = {};
  states.forEach(function (s) { byPack[s.pack] = s; });
  var chips = document.getElementById("st-chips"), title = document.getElementById("st-title"), sub = document.getElementById("st-sub");
  var place = null;   // the tray's Distance from: { lat, lon, label, state }

  function homeCard(s) {
    var a = el("a", { class: "home-card", href: "/packs/" + s.pack + "/" });
    // the name on its own line, then the tier and the count on one line under it. The tier pill's own colors are
    // for paper cards; on the solid sage card it's a light pill (style.css), so its inline colors go
    var pill = s.a.querySelector("template").content.querySelector(".tier-pill");
    if (pill) { pill = pill.cloneNode(true); pill.removeAttribute("style"); }
    var head = el("b", { class: "home-name", text: s.name });
    var meta = el("span", { class: "home-meta" }, pill,
      el("span", { class: "state-n", text: s.count + (s.count === "1" ? " mission" : " missions") }));
    var badge = s.a.querySelector(".badge").cloneNode(true);
    badge.querySelector("svg").setAttribute("width", "32");
    badge.querySelector("svg").setAttribute("height", "32");
    a.append(badge, el("span", { class: "state-text" },
      el("small", {}, "Your home state · ", el("span", { class: "home-change", text: "change" })), head, meta,
      s.desc ? el("span", { class: "home-desc", text: s.desc }) : null));
    // "change" goes to the setting, the rest of the card to the pack
    a.querySelector(".home-change").addEventListener("click", function (e) { e.preventDefault(); location.href = SETTINGS; });
    return a;
  }

  function ask(hasProfile) {
    var box = el("div", { class: "home-ask" },
      el("span", { class: "badge", "aria-hidden": "true" }),
      el("div", {},
        el("h2", { text: "Set your home state" }),
        el("p", { text: "Your state shows up first here, and it counts toward the Home Sweet Home stamp." }),
        hasProfile
          ? el("p", {}, el("a", { class: "btn small primary", href: SETTINGS, text: "Set it in your profile" }))
          : el("p", { class: "home-ask-btns" },
              el("a", { class: "btn small primary", href: "/me/", text: "Sign up" }),
              el("a", { class: "btn small", href: "/me/#me-open", text: "Sign in" }),
              el("span", { text: "to set your home state" }))));
    box.querySelector(".badge").innerHTML = '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/></svg>';
    return box;
  }

  // as the bee flies, in meters (the same sum as core.js meters())
  function meters(a, b) {
    var R = 6371000, r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
    var x = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(x));
  }
  function nearest(s, from) {
    var best = Infinity;
    s.pts.forEach(function (p) { best = Math.min(best, meters(from, p)); });
    return best;
  }
  function middle(s) {   // a state with no ZIP set: measure from the middle of its missions
    if (!s.pts.length) return null;
    var lat = 0, lon = 0;
    s.pts.forEach(function (p) { lat += p[0]; lon += p[1]; });
    return [lat / s.pts.length, lon / s.pts.length];
  }
  function far(m) {
    if (typeof fmtDist === "function") return fmtDist(m);   // core.js: mi or km, as picked on the homepage
    return Math.round(m / 1609.344) + " mi";
  }

  // your state, its neighbors closest first, then the closest others, up to six
  function nearList(code, from) {
    var near = (borders[code] || "").split(" ").filter(Boolean);
    var d = {};
    states.forEach(function (s) { d[s.pack] = from ? nearest(s, from) : Infinity; });
    var by = function (a, b) { return d[a.pack] - d[b.pack] || +b.count - +a.count; };
    var mine = states.filter(function (s) { return s.st === code; });
    var next = states.filter(function (s) { return near.indexOf(s.st) >= 0; }).sort(by);
    var rest = states.filter(function (s) { return s.st !== code && near.indexOf(s.st) < 0; }).sort(by);
    return { list: mine.concat(next, rest).slice(0, SHOWN), d: d };
  }

  function drawStates(home) {
    var list, d = {}, mine = "", miles = false;
    if (place && place.lat != null) {
      var code = place.state || "";
      var r = nearList(code, [place.lat, place.lon]);
      list = r.list; d = r.d; mine = code; miles = true;
      title.textContent = "States near " + place.label;
      sub.textContent = byCode(code) ? "Your state, then its neighbors, closest first." : "The closest states, closest first.";
    } else if (home) {
      var r2 = nearList(home.st, middle(home));
      list = r2.list; mine = home.st;
      title.textContent = "Near your home state";
      sub.textContent = home.name + " and its neighbors. Set a ZIP to see what's near you.";
    } else {
      list = states.slice(0, SHOWN);
      title.textContent = "The biggest states";
      sub.textContent = "The six with the most missions. Set a ZIP or your home state to see what's near you.";
    }
    chips.replaceChildren.apply(chips, list.map(function (s) {
      var a = s.a.cloneNode(true);
      a.querySelector("template").remove();
      var here = s.st && s.st === mine;
      a.classList.toggle("is-here", !!here);
      if (here) a.setAttribute("aria-label", s.name + ", " + s.count + " missions, your state");
      if (miles && !here && isFinite(d[s.pack])) a.querySelector(".st-mi").textContent = " · " + far(d[s.pack]);
      return a;
    }));
  }
  function byCode(code) {
    for (var i = 0; i < states.length; i++) if (states[i].st === code) return states[i];
    return null;
  }

  function draw() {
    var D = window.AmbleDone, P = window.AmbleProfile;
    var id = D && D.settings ? (D.settings() || {}).home_state : "";
    var home = id ? byPack[String(id).replace(/[^a-z-]/g, "")] : null;
    slot.replaceChildren(home ? homeCard(home) : ask(!!(P && P.has && P.has())));
    drawStates(home);
  }

  document.addEventListener("amble:place", function (e) { place = e.detail; draw(); });
  draw();
  window.addEventListener("amble:done", draw);          // the profile synced, or a setting changed
  window.addEventListener("amble:profile", draw);       // a profile was started or opened on this device
  window.addEventListener("pageshow", function (e) { if (e.persisted) draw(); });   // back from Settings

  // "All N states…" opens a pop-up list (a bottom sheet on phones) instead of opening under the card, which stretched
  // all three place cards (Max, Dec 2026). As built it's a <details>, so without JavaScript the list still opens in
  // place. The pop-up is a modal <dialog>: the page behind it is out of reach (focus stays inside), Esc or the X or a
  // click outside closes it, and focus goes back to the button. "Find a state" narrows the list as you type.
  var all = card.querySelector(".st-all");
  if (!all || typeof HTMLDialogElement !== "function") return;
  var list = all.querySelector(".st-all-list"), horizon = all.querySelector(".st-horizon");
  var label = all.querySelector("summary").textContent.replace(/…$/, "").trim();
  var open = el("button", { type: "button", class: "st-all-btn", "aria-haspopup": "dialog", "aria-controls": "st-dialog", text: label + "…" });
  var find = el("input", { type: "search", class: "st-find", id: "st-find", placeholder: "Find a state", autocomplete: "off",
    "aria-label": "Find a state", "aria-controls": "st-dialog-list" });
  var note = el("p", { class: "st-find-note", id: "st-find-note", role: "status", "aria-live": "polite" });
  var close = el("button", { type: "button", class: "x-close", "aria-label": "Close" });
  close.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  var glass = el("span", { class: "st-find-row" }, find);
  glass.insertAdjacentHTML("afterbegin", '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5l5 5"/></svg>');
  list.id = "st-dialog-list";
  list.setAttribute("aria-label", label);
  var dlg = el("dialog", { class: "st-dialog", id: "st-dialog", "aria-labelledby": "st-dialog-title" },
    el("div", { class: "dialog-body st-dialog-body" },
      el("div", { class: "st-dialog-head" },
        el("div", {}, el("small", { text: "Every state" }), el("h2", { id: "st-dialog-title", text: label })), close),
      glass, note, list, horizon));
  all.replaceWith(open);
  document.body.append(dlg);

  var rows = Array.prototype.slice.call(list.querySelectorAll("a"));
  function narrow() {
    var q = find.value.trim().toLowerCase(), shown = [];
    rows.forEach(function (a) {
      var hit = !q || a.firstChild.textContent.toLowerCase().indexOf(q) >= 0;
      a.hidden = !hit;
      if (hit) shown.push(a);
    });
    note.textContent = !q ? "" : shown.length ? shown.length + (shown.length === 1 ? " state" : " states") : "No state with missions by that name.";
    return shown;
  }
  find.addEventListener("input", narrow);
  find.addEventListener("keydown", function (e) {
    // Esc clears what's typed first, then closes; Enter with one state left goes to it
    if (e.key === "Escape" && find.value) { e.preventDefault(); e.stopPropagation(); find.value = ""; narrow(); }
    if (e.key === "Enter") { var s = narrow(); if (s.length === 1) { e.preventDefault(); location.href = s[0].href; } }
  });
  open.addEventListener("click", function () {
    if (dlg.open) return;
    dlg.showModal();
    find.focus();
  });
  close.addEventListener("click", function () { dlg.close(); });
  dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });   // the backdrop
  dlg.addEventListener("close", function () {
    find.value = ""; narrow(); list.scrollTop = 0;
    if (open.isConnected) open.focus();
  });
})();
