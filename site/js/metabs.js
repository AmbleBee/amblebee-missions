/* The tabs across the top of Your profile (tools/build_pages.py profile_top): how many plans are coming up on
   Plans, how many missions are waiting on Saved for later, and the same dots as the header's profile button
   (site/nav.js): honey on Plans for a plan to check ("Did you go?"), honey on Votes for an ended vote not looked at yet,
   red on Messages when AmbleBee replied. All read what's already on this device. */
"use strict";
(function () {
  var tabs = document.querySelector(".me-tabs");
  if (!tabs) return;
  function ymd(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
  function today() { return ymd(new Date()); }
  function count(tab, k, what) {
    var n = tabs.querySelector('[data-tab="' + tab + '"] .me-tab-n');
    if (n) { n.textContent = k ? String(k) : ""; n.hidden = !k; n.setAttribute("aria-label", k + what); }
  }
  function dot(tab, on, words) {
    var d = tabs.querySelector('[data-tab="' + tab + '"] .me-tab-dot');
    if (!d) return;
    d.hidden = !on;
    var sr = d.querySelector(".sr");
    if (sr && words) sr.textContent = words;
  }
  function votesWaiting() {
    try {
      var now = Date.now();
      return (JSON.parse(localStorage.getItem("amble.votes") || "[]") || []).filter(function (x) {
        return x && !x.seen && (x.ended || (x.closes_at && new Date(x.closes_at).getTime() < now)); }).length;
    } catch (e) { return 0; }
  }
  function paint() {
    var D = window.AmbleDone, P = window.AmbleProfile;
    var all = D && D.plans ? D.plans() : [], t = today(), cut = new Date();
    cut.setDate(cut.getDate() - 60);
    var oldest = ymd(cut);
    var plans = all.filter(function (x) { return x.day && x.day >= t; }).length, saved = all.filter(function (x) { return x.day === ""; }).length;
    var check = all.filter(function (x) { return x.day && x.day < t && x.day >= oldest; }).length;   // the same window as site/nav.js
    count("plans", plans, plans === 1 ? " plan" : " plans");
    count("saved", saved, saved === 1 ? " saved mission" : " saved missions");
    dot("plans", check, check === 1 ? "1 plan to check" : check + " plans to check");
    var v = votesWaiting();
    dot("votes", v, v === 1 ? "1 vote ended" : v + " votes ended");
    var unread = P && P.state ? P.state().unread : 0;
    dot("messages", unread);
  }
  // on phones the tabs scroll sideways: bring the page you're on into view, so a tab past the edge isn't cut off
  var here = tabs.querySelector('[aria-current="page"]');
  if (here) {
    var box = tabs.getBoundingClientRect(), r = here.getBoundingClientRect();
    if (r.right > box.right) tabs.scrollLeft += r.left - box.left - 6;
  }
  window.addEventListener("amble:done", paint);
  window.addEventListener("amble:profile", paint);
  window.addEventListener("amble:votes", paint);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", paint); else paint();
})();
