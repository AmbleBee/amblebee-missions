/* The tabs across the top of Your profile (tools/build_pages.py profile_top): how many plans are coming up on
   Plans, how many missions are waiting on Saved for later, and a honey dot on Messages when a reply is waiting. Both read what's already on this device. */
"use strict";
(function () {
  var tabs = document.querySelector(".me-tabs");
  if (!tabs) return;
  function today() { var d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
  function count(tab, k, what) {
    var n = tabs.querySelector('[data-tab="' + tab + '"] .me-tab-n');
    if (n) { n.textContent = k ? String(k) : ""; n.hidden = !k; n.setAttribute("aria-label", k + what); }
  }
  function paint() {
    var D = window.AmbleDone, P = window.AmbleProfile;
    var all = D && D.plans ? D.plans() : [];
    var plans = all.filter(function (x) { return x.day && x.day >= today(); }).length, saved = all.filter(function (x) { return x.day === ""; }).length;
    count("plans", plans, plans === 1 ? " plan" : " plans");
    count("saved", saved, saved === 1 ? " saved mission" : " saved missions");
    var unread = P && P.state ? P.state().unread : 0;
    var dot = tabs.querySelector('[data-tab="messages"] .me-tab-dot');
    if (dot) dot.hidden = !unread;
  }
  // on phones the tabs scroll sideways: bring the page you're on into view, so a tab past the edge isn't cut off
  var here = tabs.querySelector('[aria-current="page"]');
  if (here) {
    var box = tabs.getBoundingClientRect(), r = here.getBoundingClientRect();
    if (r.right > box.right) tabs.scrollLeft += r.left - box.left - 6;
  }
  window.addEventListener("amble:done", paint);
  window.addEventListener("amble:profile", paint);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", paint); else paint();
})();
