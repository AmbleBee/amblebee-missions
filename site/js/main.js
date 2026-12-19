/* Near you and the start-up wiring. */
"use strict";

// ---- near me -------------------------------------------------------------------------------------
function renderWithin() {
  const sel = $("#within-select");
  const keep = sel.value;
  sel.replaceChildren(h("option", { value: "" }, "any distance"),
    ...WITHIN[S.unit].map((v) => h("option", { value: v }, `${v} ${S.unit}`)));
  sel.value = WITHIN[S.unit].includes(Number(keep)) ? keep : "";
  sel.disabled = !S.here;
  document.querySelectorAll(".units button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.unit === S.unit)));
  slideAll();
  rollLabel();
}
// the sliding toggles here (AmbleUtil.slidePill): the moods and mi / km. A tap moves the pill itself; a change made
// in code (a link's ?mode=, Clear all, a remembered unit) moves it here.
function slideAll() { (S.slides || []).forEach((place) => place()); }
// "Where are you?" stays short until a place is set (no distance or units yet), and the Near you button under
// the big one says where it's picking from: "Near 97201", a pack's name, or just "Near you" before anything is set
function rollLabel() {
  $("#near-you").classList.toggle("is-unset", !S.here);
  const pack = $("#pack-select").value, p = S.packById[pack];
  $("#near-label").textContent = S.here && pack === "all" ? `Near ${S.zip}` : pack !== "all" && pack !== "anywhere" && p ? p.name : "Near you";
  $("#near-toggle").classList.toggle("is-set", !!S.here || (pack !== "all" && pack !== "anywhere"));
}
function zipLine() {
  const canSave = !S.located && readPref("zip") !== S.zip;
  $("#zip-status").replaceChildren(...[h("span", { class: "zip-set" }, `Near ${S.zip}`),
    ": places close by plus missions you can do anywhere. Distances are as the bee flies.",
    h("button", { type: "button", class: "linkish zip-clear", onclick: clearZip }, "Clear"),
    canSave ? h("button", { type: "button", class: "linkish zip-clear",
      onclick: () => { writePref("zip", S.zip); zipLine(); } }, "Remember on this device") : null].filter(Boolean));   // the browser writes "null" for an empty slot
}
// which state a ZIP or city is in, counted once per state per visit (AmbleBee Intake, app/visits.py): the state only,
// never the ZIP, the city or the location. A ZIP set right after tapping the Anywhere note counts for the note too.
function countPlace(label) {
  const st = window.AmbleUtil.placeState(label);
  if (!window.ambleTrack) return;
  if (st && !(S.statesSent = S.statesSent || new Set()).has(st)) { S.statesSent.add(st); window.ambleTrack("zip_state", { item: st }); }
  if (label !== "your location" && window.AmbleUtil.noteFollowed()) window.ambleTrack("near_note", { item: "zip" });
}
function setPlace(lat, lon, label, located = false) {
  countPlace(label);
  const first = !S.here;
  S.here = { lat, lon }; S.zip = label; S.located = located;
  if (first && $("#pack-select").value === "anywhere") { $("#pack-select").value = "all"; S.packWidened = true; }
  renderWithin();
  if ((first || located) && !$("#within-select").value) $("#within-select").value = String(WITHIN[S.unit][2]);
  zipLine();
  renderWithin(); refresh();
  rerenderReveal();
}
async function loadList(url, key) {
  const r = await fetch(`${HOME}${url}`);
  if (!r.ok) throw new Error(r.status);
  return (await r.json())[key];
}
// a ZIP goes straight to its point; anything with letters is a city
async function setZip(e) {
  if (e) e.preventDefault();
  const status = $("#zip-status");
  const text = ($("#zip-input").value || "").trim();
  if (!text) { status.textContent = "Type a ZIP code or a city, like 97201 or Portland, OR."; return; }
  if (/[a-z]/i.test(text)) { findCity(text); return; }
  if (!/^\d{5}$/.test(text)) { status.textContent = "A ZIP code is 5 numbers, like 97201."; return; }
  if (!S.zips) {
    status.textContent = "Looking it up…";
    try { S.zips = (await loadList("zips.json", "zips")) || {}; }
    catch (err) { status.textContent = "ZIP lookup isn't available right now. You can still browse everything."; return; }
  }
  const c = S.zips[text];
  if (!c) { status.textContent = `Couldn't find ${text}. Double-check the number? (US ZIP codes only for now.)`; return; }
  setPlace(c[0], c[1], text);
}
// cities: [name, state, lat, lon], biggest first. "Portland, OR" or "Portland OR" settles it;
// "Portland" alone offers the choices
async function findCity(text) {
  const status = $("#zip-status");
  if (!S.cities) {
    status.textContent = "Looking it up…";
    try { S.cities = (await loadList("cities.json", "cities")) || []; }
    catch (err) { status.textContent = "City lookup isn't available right now. A ZIP code should still work."; return; }
  }
  const named = /^(.*?)[,\s]+([a-z]{2})$/i.exec(text);
  const state = named && S.cities.some((c) => c[1] === named[2].toUpperCase()) ? named[2].toUpperCase() : null;
  const name = fold(state ? named[1] : text.replace(/,\s*$/, "")).replace(/\bsaint\b/g, "st.").trim();
  const inState = (c) => !state || c[1] === state;
  let found = S.cities.filter((c) => fold(c[0]) === name && inState(c));
  if (!found.length) found = S.cities.filter((c) => fold(c[0]).startsWith(name) && inState(c));
  // a well-known city outside the US ("London") with no state: say plainly that missions are US-only for now
  const abroad = !state && window.AmbleUtil.foreignCity(text);
  const usOnly = () => abroad ? h("span", { class: "zip-us-only" }, ` ${window.AmbleUtil.US_ONLY}`) : "";
  const use = (c) => { $("#zip-input").value = `${c[0]}, ${c[1]}`; setPlace(c[2], c[3], `${c[0]}, ${c[1]}`); if (abroad) status.append(usOnly()); };
  if (!found.length) {
    status.textContent = abroad ? `Couldn't find ${text} in the US. ${window.AmbleUtil.US_ONLY}`
      : `Couldn't find ${text}. Try adding the state, like Portland, OR, or use a ZIP code.`;
    return;
  }
  if (found.length === 1 || state) { use(found[0]); return; }
  status.replaceChildren(abroad ? "US towns with that name: " : "Which one? ", ...found.slice(0, 6).map((c) =>
    h("button", { type: "button", class: "linkish zip-clear", onclick: () => use(c) }, `${c[0]}, ${c[1]}`)),
  found.length > 6 ? h("span", { class: "zip-more" }, `Not listed? Add the state, like ${found[0][0]}, ${found[0][1]}.`) : "", usOnly());
}
// after "Use my location": the closest ZIP goes in the box and names the spot, already set, so it's easy to
// see it looks right. Distances keep using the exact location. Worked out here in the browser.
// Nothing changes if no ZIP is close, like outside the US
async function showNearestZip(lat, lon) {
  try { S.zips = S.zips || (await loadList("zips.json", "zips")) || {}; }
  catch (err) { return; }
  let nearest = null, least = NEAREST_ZIP_M;
  for (const [zip, c] of Object.entries(S.zips)) {
    const d = meters([lat, lon], c);
    if (d < least) { least = d; nearest = zip; }
  }
  if (nearest && S.zip === "your location" && !$("#zip-input").value) {
    $("#zip-input").value = nearest;
    setPlace(lat, lon, nearest, true);
  }
}
function useLocation() {
  const status = $("#zip-status");
  if (!navigator.geolocation) { status.textContent = "This browser can't share a location. Try a ZIP code or city."; return; }
  status.textContent = "Asking your browser…";
  navigator.geolocation.getCurrentPosition((p) => {
    $("#zip-input").value = "";
    setPlace(p.coords.latitude, p.coords.longitude, "your location", true);
    showNearestZip(p.coords.latitude, p.coords.longitude);
  }, () => { status.textContent = "Couldn't get your location. Try a ZIP code or city instead."; },
  { timeout: 10000, maximumAge: 600000 });
}
function clearZip() {
  S.here = null; S.zip = null; $("#zip-input").value = "";
  dropPref("zip");
  if (S.packWidened && $("#pack-select").value === "all") $("#pack-select").value = "anywhere";
  S.packWidened = false;
  $("#within-select").value = "";
  $("#zip-status").textContent = "Add your ZIP or city for real places near you, or skip it for ideas you can do anywhere. Only its state is ever counted, never the ZIP or city.";
  renderWithin(); refresh();
  rerenderReveal();
}

// ---- shareable links: picks live in the address, so a copied link or a refresh keeps them ------------
// Where you are never goes in the address, so sharing a link can't share your location.
const QUERY_LISTS = ["who", "duration", "effort", "cost", "setting", "time", "themes"];
function filterQuery() {
  const f = readFilters(), q = new URLSearchParams();
  if (f.mode !== "any") q.set("mode", f.mode);
  if (f.pack !== "anywhere") q.set("pack", f.pack);
  QUERY_LISTS.forEach((k) => { if (f[k].length) q.set(k, f[k].join(",")); });
  if (f.inSeason) q.set("season", "now");
  if (f.goNow) q.set("go", "now");
  if (f.hideDone) q.set("new", "1");
  const text = q.toString();
  return text ? `?${text}` : "";
}
function syncUrl() {
  if (location.pathname !== HOME) return;   // a mission pop-up has its own address
  const url = `${HOME}${filterQuery()}${location.hash}`;
  if (url !== location.pathname + location.search + location.hash) history.replaceState(history.state, "", url);
}
function readQuery() {
  const q = new URLSearchParams(location.search);
  const mode = document.querySelector(`input[name="mode"][value="${CSS.escape(q.get("mode") || "any")}"]`);
  if (mode) mode.checked = true;
  if (q.has("pack") && [...$("#pack-select").options].some((o) => o.value === q.get("pack"))) $("#pack-select").value = q.get("pack");
  for (const k of QUERY_LISTS) {
    const picks = (q.get(k) || "").split(",");
    document.querySelectorAll(`[data-filter="${k}"] input`).forEach((i) => { i.checked = picks.includes(i.value); });
  }
  $("#f-season").checked = q.get("season") === "now";
  $("#f-gonow").checked = q.get("go") === "now";
  $("#f-new").checked = q.get("new") === "1";
}
// the list and search moved off the home page: an old link with a search or a pack list goes to where they live now
function movedList() {
  const q = new URLSearchParams(location.search);
  if (location.hash === "#search" || q.get("q")) {
    location.replace(`${HOME}search/${q.get("q") ? `?q=${encodeURIComponent(q.get("q").slice(0, 80))}` : ""}#search`);
    return true;
  }
  if (S.packById[q.get("list")]) { location.replace(`${HOME}packs/${encodeURIComponent(q.get("list"))}/`); return true; }
  return false;
}

// ---- the sheet: Where are you? and the filters, from Near you, Filters, or the first tap of the big button ----
// The first tap asks once (per device), so someone new gets missions near them instead of only the anywhere ones
function openSheet({ first = false, focus = null } = {}) {
  const d = $("#pick-sheet");
  $("#sheet-first").hidden = !first;
  $("#sheet-skip").hidden = !first;
  $("#filters-done").hidden = first;
  if (first) writePref("asked", "1");
  renderBrowse();
  if (!d.open) d.showModal();
  $("#near-toggle").setAttribute("aria-expanded", "true");
  if (focus === "zip" || first) $("#zip-input").focus();
  else if (focus) focus.focus();
}
const closeSheet = () => { if ($("#pick-sheet").open) $("#pick-sheet").close(); };
// "Rather browse?": three packs on the Every mission card, picked at random on each visit, each with how far
// along it is (the tiers in catalog.json), so the card shows something different every time
function packPills(data) {
  const box = $("#pack-pills");
  if (!box) return;
  const tiers = data.tiers || [];
  const tierOf = (n) => tiers.find((t) => n >= t.min && (t.max == null || n <= t.max));
  const pool = (data.packs || []).filter((p) => p.id !== "anywhere" && p.count > 0 && tierOf(p.count));
  for (let i = pool.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [pool[i], pool[j]] = [pool[j], pool[i]]; }
  const picks = pool.slice(0, 3);
  box.replaceChildren(...picks.map((p) => {
    const t = tierOf(p.count);
    return h("span", { class: "pack-pill", style: `--tier-fill:${t.fill};--tier-text:${t.text}` }, `${p.region || p.name} · ${t.name}`);
  }));
  $("#pack-pills-note").hidden = picks.length < 2;
}
// "browse by vibe" with more than 4: < and > slide the row about a screenful, and stop at each end
function vibeSlider() {
  const row = $("#vibe-row");
  if (!row) return;
  const prev = $(".vibe-nav.prev"), next = $(".vibe-nav.next");
  const ends = () => {
    prev.disabled = row.scrollLeft <= 2;
    next.disabled = row.scrollLeft + row.clientWidth >= row.scrollWidth - 2;
  };
  const step = (dir) => row.scrollBy({ left: dir * row.clientWidth * 0.75, behavior: REDUCED() ? "auto" : "smooth" });
  prev.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));
  row.addEventListener("scroll", ends, { passive: true });
  window.addEventListener("resize", ends);
  ends();
}
function tapRoll() {
  if (!revealing() && !S.here && !readPref("asked") && !readPref("zip")) { openSheet({ first: true }); return; }
  roll();
}

// ---- wiring --------------------------------------------------------------------------------------
function refresh() {
  renderBrowse();
  slideAll();
  if (!revealing()) renderTeaser();
}
// a sealed letter stays sealed: it picks up the new distance when it's opened
const rerenderReveal = () => { if (revealing() && S.current && !$("#reveal-slot .env")) showReveal(S.current, { from: S.revealFrom }); };
// the mission named in the address: null = none, "" = there but unreadable (a link cut off partway)
function hashMission() {
  const m = /(?:^#|&)mission=([^&]*)/.exec(location.hash);
  if (!m) return null;
  try { return decodeURIComponent(m[1]); } catch (e) { return ""; }
}
function fromHash() {
  const id = hashMission();
  return id ? S.missions.find((x) => x.full_id === id) : null;
}

async function start() {
  let data;
  // the icon pack loads alongside the catalog; if it fails, every pack just shows the compass
  const iconsP = fetch("icons.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  try {
    const r = await fetch("catalog.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    data = await r.json();
  } catch (e) {
    $("#ticket-slot").replaceChildren(h("div", { class: "empty", role: "alert" }, h("p", { class: "hand" }, "The missions didn't load."), "Try refreshing the page."));
    document.documentElement.classList.remove("arriving");
    return;
  }
  S.catalog = data;
  const iconSets = (await iconsP) || {};
  S.icons = iconSets.packs || {};
  S.siteIcons = iconSets.site || {};
  S.missions = data.missions || [];
  const order = (p) => (p.id === "anywhere" ? "0" : p.id === "general" ? "2" : "1") + (p.name || p.id);
  S.packs = (data.packs || []).filter((p) => p.count).sort((a, b) => order(a).localeCompare(order(b)));
  S.packById = Object.fromEntries(S.packs.map((p) => [p.id, p]));
  // theme chips (Kinds of mission): only themes some published mission has, each with its count, in their families. The whole
  // group stays hidden until missions have themes, so the site looks the same during the backfill.
  S.themeLabel = Object.fromEntries((data.themes || []).map((t) => [t.id, t.label]));
  const themeChips = (data.themes || [])
    .map((t) => [t, S.missions.filter((m) => (m.themes || []).includes(t.id)).length])
    .filter(([, n]) => n > 0)
    .map(([t, n]) => h("label", {}, h("input", { type: "checkbox", value: t.id }),
      h("span", {}, t.label, h("small", { class: "count" }, String(n)))));
  // With themes, the sheet's filters get their two tabs (core.js filterTabs, shared with the Filters panel): The basics
  // and Kinds of mission, which has Find a kind. Without, The basics is all there is and no tabs show.
  if (themeChips.length) {
    $('[data-filter="themes"]').replaceChildren(...themeFamilyGroups(data, themeChips, "tf"));
    $(".sheet-tabs").hidden = false;
    filterTabs($(".sheet-tabs [role=tablist]"), $("#filters"));
    S.findKind = findKinds($("#find-kind"), $('[data-filter="themes"]'), $("#no-kind"));
  }
  S.slides = [window.AmbleUtil.slidePill($(".mood-track"), () => $(".mood-track input:checked + span")),
    window.AmbleUtil.slidePill($(".units"), () => $('.units [aria-pressed="true"]'))];

  const sel = $("#pack-select");
  S.packs.forEach((p) => sel.append(h("option", { value: p.id }, p.name)));
  if (S.packById.anywhere) sel.value = "anywhere";

  const form = $("#form-link");
  if (FORM_URL) form.href = FORM_URL;
  else { form.href = REPO_URL; $("#form-note").textContent = "The submission form opens soon. Until then, a pull request on GitHub works, or check back."; }

  document.querySelectorAll('input[name="mode"], #filters input[type="checkbox"], #pack-select, #within-select')
    .forEach((el) => el.addEventListener("change", () => refresh()));
  $("#pack-select").addEventListener("change", () => { S.packWidened = false; rollLabel(); });
  $("#roll-btn").addEventListener("click", tapRoll);
  $("#zip-form").addEventListener("submit", setZip);
  $("#use-location").addEventListener("click", useLocation);
  document.querySelectorAll(".units button").forEach((b) => b.addEventListener("click", () => {
    const sel = $("#within-select"), at = WITHIN[S.unit].indexOf(Number(sel.value));   // keep the same step: 30 mi becomes 50 km
    S.unit = b.dataset.unit; writePref("unit", S.unit); renderWithin();
    if (at >= 0) sel.value = String(WITHIN[S.unit][at]);
    refresh(); rerenderReveal();
  }));
  // one line under the big button: where you are and the filters, both in the same sheet
  $("#near-toggle").addEventListener("click", () => openSheet({ focus: "zip" }));
  $("#pick-sheet").addEventListener("close", () => $("#near-toggle").setAttribute("aria-expanded", "false"));
  packPills(data);
  $("#filters-done").addEventListener("click", closeSheet);
  $("#sheet-open").addEventListener("click", () => { closeSheet(); roll(); });
  $("#sheet-skip").addEventListener("click", () => { closeSheet(); roll(); });
  ["#filters-reset", "#match-clear"].forEach((id) => $(id).addEventListener("click", clearAll));
  // a tap on the dim area closes a pop-up, but only if the press began there (dragging out of a text box doesn't count)
  const closeOnBackdrop = (d, keepOpen) => {
    let began = false;
    d.addEventListener("pointerdown", (e) => { began = e.target === d; });
    d.addEventListener("click", (e) => { if (e.target === d && began && !(keepOpen && keepOpen())) d.close(); });
  };
  closeOnBackdrop($("#pick-sheet"));
  // a card with writing on it stays open; X, Cancel and Escape still close it, and the draft is kept
  closeOnBackdrop($("#gift-dialog"), () => [...document.querySelectorAll("#gift-body .gc-to, #gift-body .gc-note")].some((el) => el.value.trim()));
  window.addEventListener("popstate", () => {
    if ($("#gift-dialog").open) $("#gift-dialog").close();   // the draft is kept
    closeSheet();
    route();
  });
  window.addEventListener("hashchange", route);
  $("#reveal-adjust").addEventListener("click", () => startOver({ filters: true }));
  $("#reveal-near-btn").addEventListener("click", () => { window.AmbleUtil.noteTapped(); startOver({ then: { id: "near-you", zip: true } }); });
  $("#reveal-near-x").addEventListener("click", () => { window.AmbleUtil.hideNote(); $("#reveal-near").hidden = true; });
  // skip link: move focus without touching the address, which would close an open mission
  $(".skip").addEventListener("click", (e) => {
    e.preventDefault();
    const m = $("#main");
    m.tabIndex = -1;
    m.focus();
  });
  // header links to sections of this page: stay here, so filters in the address survive
  document.querySelectorAll('.top a[href^="/#"]').forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault();
    const id = a.getAttribute("href").slice(2);
    if (!document.getElementById(id)) { location.href = a.href; return; }
    if (revealing()) { startOver({ then: { id } }); return; }
    $(`#${id}`).scrollIntoView({ behavior: REDUCED() ? "auto" : "smooth" });
  }));

  if (movedList()) return;
  vibeSlider();
  readQuery();
  syncNewFilter();
  // marking something done changes what "Hide ones we've done" hides, and whether it shows at all
  window.addEventListener("amble:done", () => { syncNewFilter(); if ($("#f-new").checked) refresh(); });
  renderWithin();
  renderBrowse();
  renderTeaser();
  // from the Anywhere note on a mission's own page (/#where): straight to "Where are you?"
  const where = location.hash === "#where";
  if (where) history.replaceState(null, "", location.pathname + location.search);
  try { await route(); }
  finally { document.documentElement.classList.remove("arriving"); }   // the letter (or home page) is ready; see arrive.js
  if (where) openSheet({ focus: "zip" });
  const zip = readPref("zip");
  if (zip) { $("#zip-input").value = zip; setZip(); }
}
start();
