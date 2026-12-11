/* The envelope, the reveal view and the page routing. */
"use strict";

// ---- home teaser + the reveal view ---------------------------------------------------------------
const revealing = () => document.body.classList.contains("revealing");
// ---- the sealed letter: flips over, the flap lifts, the mission card slides out ------------------
const REDUCED = () => window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
const LOST = {
  gone: "That mission isn't available right now. Open one of your own?",
  cut: "The link may have been cut off when it was copied. Ask them to send it again, or open your own.",
};
const BEE = '<path d="M6 21 h14" stroke="#7A5A42" stroke-width="2" stroke-linecap="round"/><path d="M8 21 C8 15 9 11 13 7 C17 11 18 15 18 21z" fill="#D8A65A"/><path d="M9.5 17 h7 M9 19 h8 M10.5 14.5 h5" stroke="#B5853F" stroke-width="1.3" stroke-linecap="round"/><path d="M11.5 21 v-2 a1.5 1.5 0 0 1 3 0 v2z" fill="#5A3E2B"/><ellipse cx="20" cy="6" rx="2.6" ry="1.8" fill="#FFFDF8" stroke="#7A5A42" stroke-width=".9" transform="rotate(-25 20 6)"/><ellipse cx="21.3" cy="9" rx="3.4" ry="2.5" fill="#E8B54A"/><path d="M20.6 6.8 v4.4 M22.4 7 v4" stroke="#5A3E2B" stroke-width="1"/><circle cx="24.4" cy="8.7" r="1.5" fill="#5A3E2B"/>';
function envelope({ title, sub, from, to, button, onOpen, card }) {
  const stamp = h("span", { class: "env-stamp", "aria-hidden": "true" });
  stamp.innerHTML = `<svg viewBox="0 0 28 26" width="46" height="43">${BEE}</svg><b>AmbleBee</b>`;
  const mark = h("span", { class: "env-postmark", "aria-hidden": "true" }, h("span", {}, "Hive"), h("span", {}, "Post"));
  const front = h("div", { class: "env-face env-front" }, stamp, mark,
    h("p", { class: "env-addr" }, h("span", {}, `To: ${to || "you"}`), h("span", {}, `From: ${from || "AmbleBee"}`)),
    h("p", { class: "hand env-title" }, title),
    sub ? h("p", { class: "env-sub" }, sub) : null,
    button ? h("button", { type: "button", class: "btn primary env-open", onclick: (e) => { e.stopPropagation(); onOpen(); } }, button) : null);
  const inner = h("div", { class: "env-card" }, card ? miniTicket(card) : null);
  const back = h("div", { class: "env-face env-back", "aria-hidden": "true" },
    inner, h("div", { class: "env-pocket" }), h("div", { class: "env-flap" }, h("span", { class: "env-seal" })));
  return h("div", { class: "env" }, h("div", { class: "env-body" }, front, back));
}
// The real ticket, laid out at its final width and shrunk to fit inside the envelope,
// so the card that slides out is the same ticket that then grows to full size.
const ticketWidth = () => Math.min(860, document.documentElement.clientWidth - (window.innerWidth <= 560 ? 32 : 40));
function miniTicket(m) {
  const w = h("div", { class: "env-ticket" }, ticket(m));
  w.style.width = `${ticketWidth()}px`;
  w.inert = true;
  return w;
}
function fitMini(env) {
  const card = env.querySelector(".env-card"), mini = card && card.firstChild;
  if (mini) mini.style.transform = `scale(${card.clientWidth / ticketWidth()})`;
}
// play the open animation, then call done(). A tap during the animation skips to the end.
function playOpen(env, done) {
  if (env.dataset.playing) return;
  env.dataset.playing = "1";
  let finished = false;
  const timers = [];
  const finish = () => { if (finished) return; finished = true; timers.forEach(clearTimeout); env.removeEventListener("click", finish); done(); };
  if (REDUCED()) { env.classList.add("fade"); timers.push(setTimeout(finish, 180)); return; }
  env.addEventListener("click", finish);
  env.classList.add("flip");
  timers.push(setTimeout(() => env.classList.add("flap"), 520));
  timers.push(setTimeout(() => env.classList.add("card-out"), 860));
  timers.push(setTimeout(finish, 1500));
}
// Missions are dealt like a shuffled deck: nothing comes up twice until every match has come up once,
// then it reshuffles. The deck lives in sessionStorage (this tab only, gone when it closes, never sent
// anywhere) and starts fresh when the filters, ZIP or who's coming change.
const DECK_KEY = "amble-deck";
const shuffled = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
function deckFor(f) {
  const { hour, doneIds, ...rest } = f;     // the hour (and what's been done) only matter through the pool itself
  return JSON.stringify([rest, S.zip || "", S.unit]);
}
function dealOrder(p, f) {
  if (!S.here) return shuffled(p.map((m) => m.full_id));
  // with a ZIP set, most cards are real places nearby; the rest are do-anywhere ideas
  const reach = f.within != null ? f.within * M_PER[S.unit] : NEARBY_M;
  const near = shuffled(p.filter((m) => { const d = distM(m); return d != null && d <= reach; }).map((m) => m.full_id));
  const nearSet = new Set(near);
  const rest = shuffled(p.filter((m) => !nearSet.has(m.full_id)).map((m) => m.full_id));
  const out = [];
  while (near.length || rest.length) out.push((near.length && (!rest.length || Math.random() < NEARBY_SHARE) ? near : rest).shift());
  return out;
}
let memDeck = null;      // used when the browser won't keep sessionStorage
function loadDeck() { try { return JSON.parse(sessionStorage.getItem(DECK_KEY)) || memDeck; } catch (e) { return memDeck; } }
function saveDeck(d) { memDeck = d; try { sessionStorage.setItem(DECK_KEY, JSON.stringify(d)); } catch (e) { /* in-memory it is */ } }
// Something new: rolls skip missions already marked done, unless that leaves nothing or someone asked to include them.
// "Include them too" under the picked mission switches it, and this browser remembers.
const REPEATS_KEY = "amble.roll.repeats";
function rollRepeats() { try { return localStorage.getItem(REPEATS_KEY) === "1"; } catch (e) { return false; } }
function setRollRepeats(on) { try { if (on) localStorage.setItem(REPEATS_KEY, "1"); else localStorage.removeItem(REPEATS_KEY); } catch (e) { /* fine */ } }
// Too alike to roll back to back (Adam rolled the Oregon Symphony, then Dress-Up Orchestra Night): three or more
// uncommon words shared between their names and tags, or two plus a shared theme. "Uncommon" means in at most 3% of
// missions, so places and words like "park" or "sunset" don't count. Checked across the catalog: no mission has more
// than 9 look-alikes out of 300, so skipping them never empties a roll.
const ALIKE_SKIP = new Set("and the for with from your our its you out".split(" "));
let wordCache = null;
function missionWords(m) {
  if (!wordCache) {
    wordCache = { words: new Map(), seen: new Map() };
    S.missions.forEach((x) => {
      const ws = new Set();
      [x.name, ...(x.tags || [])].join(" ").toLowerCase().match(/[a-z]+/g)?.forEach((w) => {
        if (w.length < 3 || ALIKE_SKIP.has(w)) return;
        ws.add(w.length > 4 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w);
      });
      wordCache.words.set(x.full_id, ws);
      ws.forEach((w) => wordCache.seen.set(w, (wordCache.seen.get(w) || 0) + 1));
    });
    wordCache.rare = Math.max(2, 0.03 * S.missions.length);
  }
  return wordCache.words.get(m.full_id) || new Set();
}
function tooAlike(a, b) {
  if (!a || !b || a.full_id === b.full_id) return false;
  const wb = missionWords(b);
  let shared = 0;
  missionWords(a).forEach((w) => { if (wb.has(w) && wordCache.seen.get(w) <= wordCache.rare) shared++; });
  const theme = (a.themes || []).some((t) => (b.themes || []).includes(t));
  return shared >= 3 || (shared >= 2 && theme);
}
function pickMission() {
  // "Not for us" missions (site/js/done.js) are never dealt, unless they're all that's left
  const hidden = window.AmbleDone ? window.AmbleDone.hidden() : new Set();
  const all = pool();
  const kept = all.filter((m) => !hidden.has(m.full_id));
  let p = kept.length ? kept : all;
  const done = doneIds();
  if (!rollRepeats() && done.size) { const fresh = p.filter((m) => !done.has(m.full_id)); if (fresh.length) p = fresh; }
  if (!p.length) return null;
  const f = readFilters(), key = deckFor(f);
  const byId = new Map(p.map((m) => [m.full_id, m]));
  let d = loadDeck();
  if (!d || d.key !== key || !Array.isArray(d.order)) d = { key, order: dealOrder(p, f), pos: 0 };
  else {      // missions that joined the pool since the deal (a "go now" hour ticking over) go in at the bottom
    const dealt = new Set(d.order);
    d.order.push(...shuffled(p.map((m) => m.full_id).filter((id) => !dealt.has(id))));
  }
  let m = null, lookalike = null;
  for (let tries = 0; tries < 2 && !m; tries++) {
    while (d.pos < d.order.length && !m) {
      const id = d.order[d.pos++], next = byId.get(id);
      if (!next || (p.length > 1 && S.current && next.full_id === S.current.full_id)) continue;
      if (S.current && tooAlike(next, S.current)) {   // too close to the one just shown: back to the bottom of the deck
        lookalike = lookalike || next;
        d.order.push(id);
        if (d.order.length > 4 * p.length + 8) break;  // only look-alikes left: stop going round
        continue;
      }
      m = next;
    }
    if (!m) d = { key, order: dealOrder(p, f), pos: 0 };      // went through them all: reshuffle
  }
  saveDeck(d);
  return m || lookalike || p[0];
}
function renderTeaser() {
  const n = pool().length;
  const f = readFilters();
  const to = f.mode === "date" ? "the two of you" : f.mode === "adventure" ? "whoever's coming" : "you";
  if (!n) {
    const best = bestRelax(f);
    const env = envelope({ title: "Nothing matches, yet.", to, button: "Clear all", onOpen: clearAll,
      sub: best ? `Changing "${best.label}" would open up ${best.n} ${best.n === 1 ? "mission" : "missions"}.` : "Try clearing your filters." });
    env.classList.add("nothing");
    $("#ticket-slot").replaceChildren(env, h("div", { class: "zero-ask" }, zeroAsk()));   // site/js/browse.js
    return;
  }
  const env = envelope({ title: "Your next mission is sealed inside.", to,
    sub: activeFilters(f) || f.mode !== "any" || f.within != null ? `${n} ${n === 1 ? "mission fits" : "missions fit"} what you picked.`
      : `${n} ${n === 1 ? "mission" : "missions"}, each one checked by hand.` });
  // no Open button of its own: Give me a mission opens it, so the page has one way in, and this note says so
  // (pointing left beside it on a computer, up at it on a phone)
  const hint = h("p", { class: "env-hint hand" });
  hint.innerHTML = '<svg aria-hidden="true" width="56" height="36" viewBox="0 0 70 44" fill="none" stroke="currentColor" stroke-width="2.6" '
    + 'stroke-linecap="round" stroke-linejoin="round"><path d="M66 6C50 30 28 36 8 30"/><path d="M18 22 8 30l12 6"/></svg>'
    + "<span>Tap <b>Give me a mission</b> to open it</span>";
  $("#ticket-slot").replaceChildren(env, hint);
}
function openFromHome() {
  const env = $("#ticket-slot .env");
  const m = pickMission();
  if (!env || !m) return;
  const card = env.querySelector(".env-card");
  card.replaceChildren(miniTicket(m));
  fitMini(env);
  const r = env.getBoundingClientRect();
  const offscreen = r.top < 0 || r.bottom > window.innerHeight;
  if (offscreen && !REDUCED()) env.scrollIntoView({ behavior: "smooth", block: "center" });
  setTimeout(() => playOpen(env, () => goReveal(m, { growFrom: card.getBoundingClientRect() })), offscreen && !REDUCED() ? 380 : 0);
}
function goReveal(m, { replace = false, growFrom = null } = {}) {
  S.rolledId = m.full_id;
  const url = `#mission=${encodeURIComponent(m.full_id)}`;
  // "rolled" stays with this history entry, so a refresh still knows this mission is yours, not a shared one
  if (replace || revealing()) history.replaceState({ ...history.state, rolled: m.full_id }, "", url);
  else history.pushState({ amble: "reveal", rolled: m.full_id }, "", url);
  showReveal(m, { from: "roll", growFrom });
}
function rollSummary() {
  // e.g. "Picked for you from 46 missions in Amble Anywhere", "A date, picked from 31 missions within 30 mi of 97201"
  const f = readFilters();
  const p = pool().length;
  const lead = f.mode === "date" ? "A date, picked" : f.mode === "adventure" ? "An adventure, picked" : "Picked for you";
  let line = `${lead} from ${p} ${p === 1 ? "mission" : "missions"}`;
  if (f.pack !== "all") line += ` in ${(S.packById[f.pack] || {}).name || f.pack}`;
  if (S.here && f.within != null) line += ` within ${f.within} ${S.unit} of ${S.zip}`;
  else if (S.here) line += ` near ${S.zip}`;
  const n = activeFilters(f);
  if (n) line += ` with ${n} ${n === 1 ? "filter" : "filters"}`;
  return line;
}
function showReveal(m, { from = "roll", sealed = false, animate = false, growFrom = null } = {}) {
  S.current = m; S.revealFrom = from;
  // counted once, when the mission itself is on screen (not the sealed envelope, not a redraw)
  if (!sealed && !animate && S.countedOpen !== m.full_id) {
    S.countedOpen = m.full_id;
    writePref("used", "1");    // a returning visitor: mission pages skip the "New to AmbleBee?" box
    if (window.ambleTrack) window.ambleTrack("mission_open", { mission_id: m.full_id, pack: m.pack, how: from });
  }
  document.body.classList.add("revealing");
  $("#reveal").hidden = false;
  const gift = from === "gift" ? S.gift : null;
  const linked = from === "link" || !!gift;
  $("#reveal-kicker").textContent = gift ? `A mission from ${gift.f || "a friend"}` : linked ? "A mission, shared with you" : "Your mission";
  $("#reveal-summary").textContent = gift ? `Sealed just for ${gift.t || "you"}. Open your own any time.`
    : linked ? "Someone sent you this one. Open your own any time." : rollSummary();
  $("#reveal-summary").hidden = sealed || from === "mine";   // "mine": reopened, so the old picks are gone
  // an Anywhere mission and no ZIP yet: say there are real places too, and offer the step that brings them in.
  // Closed once, it stays closed (site/js/util.js keeps that in this browser).
  $("#reveal-near").hidden = sealed || animate || !!S.here || m.pack !== "anywhere" || window.AmbleUtil.noteHidden();
  freshLine(sealed || animate ? null : from);
  window.scrollTo({ top: 0 });
  const slot = $("#reveal-slot");
  if (sealed || animate) {
    document.title = `A sealed mission · ${SITE_NAME}`;
    $("#reveal-actions").replaceChildren(); $("#reveal-adjust").hidden = true; $("#reveal-done").replaceChildren();
    const env = envelope({
      title: gift ? `${gift.f || "Someone"} sent you a mission.` : sealed ? "Someone sent you a mission." : "Your next mission is sealed inside.",
      sub: gift && gift.n ? "There's a note tucked inside." : null,
      to: gift ? gift.t || "you" : "you", from: gift ? gift.f || "a friend" : sealed ? "a friend" : "AmbleBee", card: m,
      button: sealed ? "Open" : null, onOpen: () => open() });
    const open = () => playOpen(env, () => showReveal(m, { from, growFrom: env.querySelector(".env-card").getBoundingClientRect() }));
    env.classList.add("in-reveal");
    slot.replaceChildren(env);
    fitMini(env);
    if (animate) setTimeout(open, REDUCED() ? 0 : 260);
    return;
  }
  document.title = `${m.name} · ${SITE_NAME}`;
  const t = ticket(m, { titleId: "reveal-title", heading: "h1" });
  slot.replaceChildren(...(gift && gift.n ? [giftNote(gift), t] : [t]));
  const replyTo = gift && gift.f ? gift : null;
  $("#reveal-actions").replaceChildren(...[   // replaceChildren would print a null as the word "null", so drop it
    replyTo ? h("button", { type: "button", class: "btn primary", onclick: () => openGiftForm(m, { reply: replyTo }) }, svg(ICON.mail, 22), `Write back to ${replyTo.f}`) : null,
    h("button", { type: "button", class: replyTo ? "btn" : "btn primary", onclick: roll }, replyTo ? null : svg(ICON.mail, 22), linked ? "Open your own" : "Open another"),
    ...shareButtons(m),
    saveButton(m, gift),
    h("button", { type: "button", class: "btn", onclick: () => startOver() }, "Start over"),
  ].filter(Boolean));
  $("#reveal-adjust").hidden = linked;
  $("#reveal-done").replaceChildren(...[doneBox(m)].filter(Boolean));   // "Mark done" (site/js/done.js)
  if (growFrom && growFrom.width && !REDUCED()) growTicket(t, growFrom); else t.classList.add("pop");
  const title = $("#reveal-title"); if (title) { title.tabIndex = -1; title.focus({ preventScroll: true }); }
}
// under a rolled mission: whether ones already done were left out, and the switch
function freshLine(from) {
  const line = $("#reveal-fresh");
  const done = doneIds();
  const inPool = from === "roll" ? pool().filter((m) => done.has(m.full_id)).length : 0;
  line.hidden = !inPool;
  if (!inPool) return;
  const repeats = rollRepeats();
  const allDone = !repeats && pool().every((m) => done.has(m.full_id));
  const flip = h("button", { type: "button", class: "linkish", onclick: () => {
    setRollRepeats(!repeats); freshLine("roll");
    const b = $("#reveal-fresh button"); if (b) b.focus();
  } }, repeats ? "Only ones we haven't done" : "Include them too");
  line.replaceChildren(
    allDone ? "You've done every mission that fits, so here's one to do again. "
      : repeats ? "Picking from every mission, including ones you've done. "
      : `Picking ones you haven't done yet (${inPool === 1 ? "1 you've done is" : inPool + " you've done are"} left out). `,
    allDone ? null : flip);
}
// FLIP: start the full ticket at the envelope card's spot and size, then let it grow into place.
function growTicket(t, from) {
  const to = t.getBoundingClientRect();
  if (!to.width) { t.classList.add("pop"); return; }
  const s = from.width / to.width;
  const cut = Math.max(0, to.height - from.height / s);
  const rest = [$("#reveal-actions"), $("#reveal-adjust"), $("#reveal-done"), $(".reveal-head")];
  rest.forEach((e) => e && e.classList.add("grow-wait"));
  t.style.transformOrigin = "0 0";
  t.style.transform = `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${s})`;
  t.style.clipPath = `inset(0 0 ${cut}px 0 round 24px)`;
  t.getBoundingClientRect();
  requestAnimationFrame(() => {
    t.style.transition = "transform .6s cubic-bezier(.2,.8,.2,1), clip-path .6s cubic-bezier(.2,.8,.2,1)";
    t.style.transform = "";
    t.style.clipPath = "inset(0 0 0 0 round 24px)";
    setTimeout(() => {
      t.style.transition = ""; t.style.clipPath = ""; t.style.transformOrigin = "";
      rest.forEach((e) => e && e.classList.remove("grow-wait"));
    }, 640);
  });
}
function showHome() {
  S.countedOpen = null;
  document.body.classList.remove("revealing");
  $("#reveal").hidden = true;
  S.current = null;
  document.title = HOME_TITLE;
  renderTeaser();
}
// a link that can't be delivered: says so in the reveal view, where it can't be missed on a phone
function showLost(sub) {
  S.current = null;
  document.title = `Lost in the mail · ${SITE_NAME}`;
  document.body.classList.add("revealing");
  $("#reveal").hidden = false;
  $("#reveal-kicker").textContent = "Return to sender";
  $("#reveal-summary").hidden = true;
  $("#reveal-actions").replaceChildren(); $("#reveal-adjust").hidden = true; $("#reveal-done").replaceChildren();
  const env = envelope({ title: "This letter got lost in the mail.", sub, to: "you", button: "Open your own",
    onOpen: () => {
      history.replaceState(null, "", location.pathname + location.search);
      S.shownGift = null; S.shownLost = null; S.giftKey = null; S.giftP = Promise.resolve(null);
      showHome(); openFromHome();
    } });
  env.classList.add("in-reveal");
  $("#reveal-slot").replaceChildren(env);
  window.scrollTo({ top: 0 });
}
// Back from the reveal goes home. A reveal opened from the home page pushes one history entry;
// re-rolls replace it, so Back always lands on the home page.
function startOver({ filters = false, then = null } = {}) {
  S.afterHome = filters ? "filters" : then;   // then: {id, search} = scroll to a section once home is showing
  if (history.state && history.state.amble === "reveal") { history.back(); return; }
  history.replaceState(null, "", location.pathname + location.search);
  route();
}
async function route() {
  // gift links: decode (async), show the sealed envelope once per link, then the ticket + note
  const code = giftCode();
  if (code !== S.giftKey) { S.giftKey = code; S.giftP = code ? unpackGift(code) : Promise.resolve(null); }
  const gift = await S.giftP;
  if (code !== giftCode()) return;   // the link changed while we were decoding
  S.gift = gift;
  if (code) {
    const gm = gift && S.missions.find((x) => x.full_id === gift.m);
    if (gm) {
      if (S.shownGift !== code) { S.shownGift = code; showReveal(gm, { from: "gift", sealed: true }); }
    } else if (S.shownGift !== code) {
      S.shownGift = code;
      showLost(gift ? LOST.gone : LOST.cut);
    }
    S.booted = true; return;
  }
  S.shownGift = null;
  const m = fromHash();
  if (m) {
    if (!revealing() || m !== S.current) {
      // your own pick after a refresh, or arriving from the mission's own page: no envelope from "a friend"
      const mine = (history.state && history.state.rolled === m.full_id) || /(?:^#|&)from=page(?:&|$)/.test(location.hash);
      const from = S.rolledId === m.full_id ? "roll" : mine ? "mine" : "link";
      showReveal(m, { from, sealed: from === "link" && !S.booted });
      // from a mission page's Share or Save button: straight to the card writer or the saved image, once
      const act = /(?:^#|&)do=(card|save)(?:&|$)/.exec(location.hash);
      if (act && from === "mine") {
        history.replaceState(history.state, "", location.pathname + location.search + location.hash.replace(/&do=(card|save)/, ""));
        if (act[1] === "card") openGiftForm(m, { fresh: true });
        else [...$("#reveal-actions").querySelectorAll("button")].find((b) => /Save as image/.test(b.textContent))?.click();
      }
    }
    S.booted = true; return;
  }
  const wanted = hashMission();
  if (wanted != null) {
    if (S.shownLost !== location.hash) { S.shownLost = location.hash; showLost(wanted ? LOST.gone : LOST.cut); }
    S.booted = true; return;
  }
  S.shownLost = null;
  S.booted = true;
  if (revealing() || !$("#ticket-slot").firstChild) showHome();
  const after = S.afterHome; S.afterHome = null;
  if (after === "filters") {
    openSheet();
  } else if (after && after.zip) {
    openSheet({ focus: "zip" });
  } else if (after === "top") {
    window.scrollTo({ top: 0 });
  } else if (after && after.id) {
    const el = document.getElementById(after.id);
    requestAnimationFrame(() => {
      if (el) el.scrollIntoView({ behavior: REDUCED() ? "auto" : "smooth" });
    });
  }
}
function roll() {
  if (!revealing()) { if (!pool().length) { startOver(); return; } openFromHome(); return; }
  const m = pickMission();
  if (!m) { startOver(); return; }
  S.rolledId = m.full_id;
  history.replaceState({ ...history.state, rolled: m.full_id }, "", `#mission=${encodeURIComponent(m.full_id)}`);
  showReveal(m, { from: "roll", animate: true });
}
