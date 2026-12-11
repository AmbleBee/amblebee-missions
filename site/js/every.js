/* Every mission (/missions/): your home state on top, or a way to set one, and the state cards' Sort.
   The home state is the one in your profile's settings (done.js: settings().home_state, also used by the Home Sweet
   Home stamp), so it's the same on every device your profile is on. Without JavaScript the page is the plain list. */
(function () {
  "use strict";
  var slot = document.getElementById("home-slot"), grid = document.getElementById("state-grid");
  if (!slot || !grid) return;

  function el(tag, attrs) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (k === "text") n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]); });
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) n.append(arguments[i]);
    return n;
  }
  var SETTINGS = "/me/settings/#for-stamps";

  function homeCard(card) {
    var a = el("a", { class: "home-card", href: card.getAttribute("href") });
    var badge = card.querySelector(".badge").cloneNode(true);
    var pill = card.querySelector(".tier-pill");
    var head = el("span", { class: "home-name" }, el("b", { text: card.dataset.name }), pill ? pill.cloneNode(true) : null,
      el("span", { class: "state-n", text: card.dataset.count + (card.dataset.count === "1" ? " mission" : " missions") }));
    a.append(badge, el("span", { class: "state-text" },
      el("small", {}, "Your home state · ", el("span", { class: "home-change", text: "change" })), head,
      card.dataset.desc ? el("span", { class: "home-desc", text: card.dataset.desc }) : null));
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

  function draw() {
    var D = window.AmbleDone, P = window.AmbleProfile;
    var home = D && D.settings ? (D.settings() || {}).home_state : "";
    var card = home ? grid.querySelector('.state-card[data-pack="' + home.replace(/[^a-z-]/g, "") + '"]') : null;
    slot.replaceChildren(card ? homeCard(card) : ask(!!(P && P.has && P.has())));
  }

  // Sort: biggest first (as built), or A to Z
  var sel = document.getElementById("every-sort");
  if (sel) {
    sel.closest(".every-sort").hidden = false;
    var cards = Array.prototype.slice.call(grid.children);
    sel.addEventListener("change", function () {
      var list = cards.slice();
      if (sel.value === "az") list.sort(function (a, b) { return a.dataset.name.localeCompare(b.dataset.name); });
      grid.replaceChildren.apply(grid, list);
    });
  }

  draw();
  window.addEventListener("amble:done", draw);          // the profile synced, or a setting changed
  window.addEventListener("amble:profile", draw);       // a profile was started or opened on this device
  window.addEventListener("pageshow", function (e) { if (e.persisted) draw(); });   // back from Settings
})();
