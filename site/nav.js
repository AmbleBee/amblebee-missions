/* The header menu is a plain <details>, so it opens without any script. This adds the expected extras:
   Escape, a tap outside, or choosing a link closes it. */
(function () {
  var menu = document.querySelector(".top .menu");
  if (!menu) return;
  var close = function () { menu.open = false; };
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && menu.open) { close(); menu.querySelector("summary").focus(); }
  });
  document.addEventListener("click", function (e) { if (menu.open && !menu.contains(e.target)) close(); });
  menu.addEventListener("click", function (e) { if (e.target.closest("a")) close(); });
})();

/* The header stays on the logo's line: when the links don't fit beside it, the lowest-priority ones (data-fold, highest
   number first, set in tools/build_pages.py) move into More until they do. On phones every link is in Menu anyway. */
(function () {
  var top = document.querySelector(".top"), nav = top && top.querySelector("nav");
  var brand = top && top.querySelector(".brand");
  if (!nav || !brand) return;
  var links = Array.prototype.slice.call(nav.querySelectorAll(":scope > a[data-fold]"))
    .sort(function (a, b) { return +b.getAttribute("data-fold") - +a.getAttribute("data-fold"); });
  function copyOf(a) { return nav.querySelector('.menu-panel a.phone-only[data-fold="' + a.getAttribute("data-fold") + '"]'); }
  function oneLine() {
    var b = brand.getBoundingClientRect(), n = nav.getBoundingClientRect();
    return n.top < b.bottom && n.height < 64;                      // beside the logo, and not wrapped inside itself
  }
  function fold(a, on) { a.classList.toggle("is-folded", on); var c = copyOf(a); if (c) c.classList.toggle("is-folded", on); }
  function layout() {
    links.forEach(function (a) { fold(a, false); });
    if (window.innerWidth <= 860) return;                          // phones: Menu already has everything
    for (var i = 0; i < links.length && !oneLine(); i++) fold(links[i], true);
  }
  var t = null;
  window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(layout, 80); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(layout);   // widths change once the fonts load
  layout();
})();
/* "New to AmbleBee?" is for first-timers who land on a mission page from Google or a shared link. Once
   someone has opened a mission here or looked around a few pages, it's hidden. Only a page count and a
   yes/no are kept, in this browser; nothing is sent anywhere, and search engines always see the box. */
(function () {
  var visits = 0, used = false;
  try {
    visits = parseInt(localStorage.getItem("amble.visits") || "0", 10) || 0;
    used = localStorage.getItem("amble.used") === "1";
    localStorage.setItem("amble.visits", String(Math.min(visits + 1, 99)));
  } catch (e) { return; }      // storage blocked: everyone keeps seeing the box, which is fine
  if (used || visits >= 3) {
    var box = document.querySelector(".welcome");
    if (box) box.remove();
  }
})();

/* The Profile button in the header fills in when this browser has a profile (site/js/profile.js), so it's easy to
   see that your missions are being saved. Only reads this browser's own storage. */
(function () {
  var btn = document.querySelector(".top .nav-profile");
  if (!btn) return;
  function paint() {
    var on = false;
    try { var st = JSON.parse(localStorage.getItem("amble.profile") || "null"); on = !!(st && st.key && !st.gone); } catch (e) { on = false; }
    btn.classList.toggle("has-profile", on);
    btn.title = on ? "Profile (saved)" : "Profile";
    var sr = btn.querySelector(".sr");
    if (sr) sr.textContent = on ? "Profile, saved" : "Profile";
  }
  paint();
  window.addEventListener("amble:profile", paint);
  window.addEventListener("storage", function (e) { if (e.key === "amble.profile") paint(); });
})();

/* The profile button's dot (docs/systems/profiles.md): the button goes straight to Your profile, and a dot on it says
   something is waiting there. Honey: plans to check or ended votes; red: AmbleBee replied (the only red dots on the
   site). The same dots show on the Plans, Votes and Messages tabs (site/js/metabs.js). */
(function () {
  var btn = document.querySelector(".top nav > a.nav-profile");
  if (!btn) return;
  // plans whose day has passed, waiting on "Did you go?" (site/js/plans.js), and ended votes nobody's looked at yet
  // (site/js/votes.js keeps the list): a honey dot
  function votesWaiting() {
    try {
      var now = Date.now();
      return (JSON.parse(localStorage.getItem("amble.votes") || "[]") || []).filter(function (x) {
        return x && !x.seen && (x.ended || (x.closes_at && new Date(x.closes_at).getTime() < now)); }).length;
    } catch (e) { return 0; }
  }
  function waiting() {
    try {
      var d = JSON.parse(localStorage.getItem("amble.done") || "null"), t = new Date(), cut = new Date();
      cut.setDate(cut.getDate() - 60);
      var day = function (x) { return x.getFullYear() + "-" + ("0" + (x.getMonth() + 1)).slice(-2) + "-" + ("0" + x.getDate()).slice(-2); };
      var today = day(t), oldest = day(cut);
      return ((d && d.plans) || []).filter(function (x) { return x && x.day < today && x.day >= oldest; }).length;
    } catch (e) { return 0; }
  }
  // conversations with a reply from AmbleBee not yet read (site/js/profile.js keeps the count from each sync)
  function unread() {
    try { var st = JSON.parse(localStorage.getItem("amble.profile") || "null"); return st && st.key && !st.gone ? st.unread || 0 : 0; } catch (e) { return 0; }
  }
  var dot = document.createElement("span");
  dot.className = "nav-dot";
  dot.setAttribute("aria-hidden", "true");
  function paintDot() {
    var n = waiting() + votesWaiting(), r = unread();
    dot.hidden = !n && !r;
    dot.classList.toggle("is-reply", !!r);          // a reply wins: red
    if (!dot.parentNode) btn.appendChild(dot);
    var sr = btn.querySelector(".sr");
    if (sr) sr.textContent = sr.textContent.replace(/(, \d+ new repl(y|ies))?(, \d+ plans? to check)?$/, "") +
      (r ? ", " + r + (r === 1 ? " new reply" : " new replies") : "") + (n ? ", " + n + (n === 1 ? " plan" : " plans") + " to check" : "");
  }
  paintDot();
  window.addEventListener("amble:done", paintDot);
  window.addEventListener("amble:votes", paintDot);
  window.addEventListener("amble:profile", function () { setTimeout(paintDot, 0); });
  window.addEventListener("storage", function (e) { if (e.key === "amble.done" || e.key === "amble.profile") setTimeout(paintDot, 0); });
})();
