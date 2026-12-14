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
      t.scrollIntoView({ behavior: "smooth", block: "start" });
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

  // seasons: spring Mar–May, summer Jun–Aug, fall Sep–Nov, winter Dec–Feb
  var want = (page.getAttribute("data-season") || "").split(" ").filter(Boolean);
  if (want.length) {
    var m = new Date().getMonth();
    var now = m >= 2 && m <= 4 ? "spring" : m >= 5 && m <= 7 ? "summer" : m >= 8 && m <= 10 ? "fall" : "winter";
    var note = page.querySelector("[data-season-note]");
    if (note && want.indexOf(now) < 0) note.hidden = false;
  }
})();
