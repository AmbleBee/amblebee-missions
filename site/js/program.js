/* A program page (/programs/<id>/, tools/build_programs.py): three tabs, each with its own link (#program, #missions,
   #read-more; a link to a section of the page, like #why-it-matters, opens the Program tab there), the section list that
   follows along as you read, and the "out of season" note. Without JavaScript every tab's content is on the page. */
"use strict";
(function () {
  var page = document.querySelector(".program-page");
  if (!page) return;
  var tabs = [].slice.call(page.querySelectorAll('[role="tab"]'));
  var panels = tabs.map(function (t) { return document.getElementById(t.getAttribute("aria-controls")); });

  function show(id, focus) {
    tabs.forEach(function (t, i) {
      var on = t.getAttribute("aria-controls") === id;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      panels[i].hidden = !on;
      if (on && focus) t.focus();
    });
  }
  function fromHash(scroll) {
    var h = decodeURIComponent(location.hash.slice(1));
    var tab = tabs.filter(function (t) { return t.getAttribute("aria-controls") === h; })[0];
    if (tab) { show(h); if (scroll) page.querySelector(".prog-tabline").scrollIntoView({ block: "start" }); return; }
    var target = h && document.getElementById(h);
    if (target && target.closest("#program")) {   // a section of the page
      show("program");
      target.scrollIntoView({ block: "start" });
      return;
    }
    show("program");
  }
  tabs.forEach(function (t, i) {
    t.addEventListener("click", function (e) {
      e.preventDefault();
      var id = t.getAttribute("aria-controls");
      history.replaceState(null, "", id === "program" ? location.pathname + location.search : "#" + id);
      show(id);
    });
    t.addEventListener("keydown", function (e) {
      var n = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!n) return;
      e.preventDefault();
      var next = tabs[(i + n + tabs.length) % tabs.length];
      next.click();
      next.focus();
    });
  });
  window.addEventListener("hashchange", function () { fromHash(true); });
  fromHash(false);

  // the section list: the section you're reading is marked as you scroll; a tap jumps there (and closes the phone list)
  var links = [].slice.call(page.querySelectorAll(".pg-toc a, .prog-jump a"));
  var heads = [].slice.call(page.querySelectorAll(".prog-text h2[id], .prog-text h3[id]"));
  links.forEach(function (a) {
    a.addEventListener("click", function (e) {
      var t = document.getElementById(a.getAttribute("href").slice(1));
      if (!t) return;
      e.preventDefault();
      history.replaceState(null, "", a.getAttribute("href"));
      t.scrollIntoView({ behavior: (window.AmbleUtil ? AmbleUtil.scrollHow() : "auto"), block: "start" });
      var d = a.closest("details");
      if (d) d.open = false;
    });
  });
  if (heads.length && "IntersectionObserver" in window) {
    var mark = function (id) {
      links.forEach(function (a) { a.classList.toggle("on", a.getAttribute("href") === "#" + id); });
    };
    var seen = {};
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { seen[e.target.id] = e.isIntersecting; });
      var first = heads.filter(function (h) { return seen[h.id]; })[0];
      if (first) mark(first.id);
    }, { rootMargin: "0px 0px -70% 0px" });
    heads.forEach(function (h) { io.observe(h); });
  }

  // Missions: a ZIP (or "City, ST") puts the closest first, "as the bee flies", with each card's distance. The same
  // lookup files as the homepage (zips.json, cities.json; data-geo points elsewhere in AmbleBee Intake's Preview). The
  // ZIP you chose to remember on the homepage fills it in. Clearing the box goes back to A to Z.
  var zip = page.querySelector("[data-zip]"), grid = page.querySelector(".prog-cards"), zmsg = page.querySelector("[data-zipmsg]");
  if (zip && grid) {
    var geo = page.getAttribute("data-geo") || "/", zips = null, cities = null;
    var cards = [].slice.call(grid.querySelectorAll("a.card"));
    var load = function (f, key) { return fetch(geo + f, { cache: "force-cache" }).then(function (r) { return r.json(); }).then(function (j) { return j[key]; }); };
    var fold = function (t) { return String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").trim(); };
    var find = function (text) {
      if (/^\d{5}$/.test(text)) return (zips ? Promise.resolve(zips) : load("zips.json", "zips")).then(function (z) {
        zips = z; var c = z[text]; return c ? { lat: c[0], lon: c[1], label: text } : null; });
      return (cities ? Promise.resolve(cities) : load("cities.json", "cities")).then(function (cs) {
        cities = cs; var m = /^(.*?)[,\s]+([a-z]{2})$/i.exec(text), st = m ? m[2].toUpperCase() : null, name = fold(m ? m[1] : text);
        var c = cs.filter(function (x) { return fold(x[0]) === name && (!st || x[1] === st); })[0]
          || cs.filter(function (x) { return fold(x[0]).indexOf(name) === 0 && (!st || x[1] === st); })[0];
        return c ? { lat: c[2], lon: c[3], label: c[0] + ", " + c[1] } : null; });
    };
    var miles = function (a, b) {
      var r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
      var x = Math.pow(Math.sin(dLat / 2), 2) + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.pow(Math.sin(dLon / 2), 2);
      return 2 * 3958.76 * Math.asin(Math.sqrt(x));
    };
    var clear = function () {
      cards.forEach(function (c) { var d = c.querySelector(".prog-dist"); if (d) d.remove(); grid.appendChild(c); });   // back to A to Z
      zmsg.textContent = "";
    };
    var place = function (text) {
      text = String(text || "").trim();
      if (!text) { clear(); return; }
      zmsg.textContent = "Looking it up…";
      find(text).then(function (p) {
        if (!p) { zmsg.textContent = /^\d+$/.test(text) ? "Couldn't find " + text + ". A ZIP code is 5 numbers, like 97201." : "Couldn't find " + text + ". Try adding the state, like Portland, OR."; return; }
        zip.querySelector("input").value = p.label;
        var rows = cards.map(function (c) {
          var at = (c.getAttribute("data-coords") || "").split(",").map(Number);
          return { c: c, d: at.length === 2 && !isNaN(at[0]) ? miles([p.lat, p.lon], at) : null };
        });
        rows.sort(function (a, b) { return (a.d === null) - (b.d === null) || (a.d || 0) - (b.d || 0); });
        rows.forEach(function (r) {
          var d = r.c.querySelector(".prog-dist");
          if (r.d !== null) {
            if (!d) { d = document.createElement("span"); d.className = "prog-dist"; (r.c.querySelector(".meta") || r.c).appendChild(d); }
            d.textContent = (r.d < 10 ? r.d.toFixed(1) : Math.round(r.d)) + " mi";
          } else if (d) d.remove();
          grid.appendChild(r.c);
        });
        zmsg.textContent = "Closest to " + p.label + " first, as the bee flies.";
      }, function () { zmsg.textContent = "Distance lookup isn't available right now."; });
    };
    zip.addEventListener("submit", function (e) { e.preventDefault(); place(zip.querySelector("input").value); });
    zip.querySelector("input").addEventListener("input", function (e) { if (!e.target.value.trim()) clear(); });
    var saved = null;
    try { saved = localStorage.getItem("amble.zip"); } catch (e) { /* private mode */ }
    if (saved) place(saved);
  }

  // seasons: spring Mar–May, summer Jun–Aug, fall Sep–Nov, winter Dec–Feb
  var want = (page.getAttribute("data-season") || "").split(" ").filter(Boolean);
  if (want.length) {
    var m = new Date().getMonth();
    var now = m >= 2 && m <= 4 ? "spring" : m >= 5 && m <= 7 ? "summer" : m >= 8 && m <= 10 ? "fall" : "winter";
    var note = page.querySelector("[data-season-note]");
    if (note && want.indexOf(now) < 0) note.hidden = false;
  }
})();
