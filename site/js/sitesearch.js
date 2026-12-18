/* Search (/search/): the All and Field notes scopes of the tray's All | Missions | Field notes pill
   (site/js/packfilter.js switches it and keeps searching the mission cards; docs/systems/mission-discovery.md).
   Posts and FAQ answers are searched from the index tools/build_pages.py put in this page (#search-index, and the
   post cards in #fn-cards), with the same word rules as missions (site/js/search.js). Nothing typed leaves the page:
   no request goes to the Intake, and it works when the Intake is down. A post published since the last build isn't
   in it until the next build; /fieldnotes/ has the live list.
   All: once something is typed, the results are grouped (4 mission cards and "See all N missions", Field notes rows,
   FAQ answers) with jump chips in the tray's context row. Empty, it's the places and the full list, as on Missions.
   Field notes: topic chips and Newest / Oldest first in the context row, and the post cards. */
"use strict";
(function () {
  const box = document.querySelector(".pack-filters[data-scopes]");
  const out = document.getElementById("search-results");
  const dataEl = document.getElementById("search-index");
  const tpl = document.getElementById("fn-cards");
  if (!box || !out || !dataEl || !tpl || typeof searchScore !== "function") return;
  let data = { posts: [], faq: [] };
  try { data = JSON.parse(dataEl.textContent); } catch (e) { /* an empty index: no posts or answers to find */ }
  const places = document.querySelector(".search-places");
  const list = document.querySelector(".search-list");
  const stems = (t) => new Set(tokens(t).map(stem));
  // each post and answer, set up the way search.js reads a mission: the title counts most, then topics, then the rest
  const posts = (data.posts || []).map((p) => Object.assign(p, {
    _nameWords: stems(p.title), _tagWords: stems(`${(p.topics || []).join(" ")} ${p.series}`),
    _words: stems(`${p.title} ${p.summary} ${(p.topics || []).join(" ")} ${p.series}`) }));
  const faq = (data.faq || []).map((f) => Object.assign(f, {
    _nameWords: stems(f.q), _tagWords: stems(f.also), _words: stems(`${f.q} ${f.a} ${f.also}`) }));
  const cardOf = {};
  tpl.content.querySelectorAll("a.fn-card").forEach((a) => { cardOf[(/\/fieldnotes\/([^/]+)\//.exec(a.getAttribute("href")) || [])[1]] = a; });
  const topics = [...new Set(posts.flatMap((p) => p.topics || []))].sort((a, b) => a.localeCompare(b));
  let topic = "", oldest = false, shown = 0, words = [];

  // best matches first; nothing exact anywhere? then short word starts and small typos count, as for missions
  function find(docs, ws, loose) {
    return docs.map((d, i) => ({ d, i, s: searchScore(d, ws, loose) })).filter((r) => r.s)
      .sort((a, b) => b.s - a.s || a.i - b.i).map((r) => r.d);
  }
  function match(ws) {
    let p = find(posts, ws, false), f = find(faq, ws, false);
    if (!p.length && !f.length && !shown) { p = find(posts, ws, true); f = find(faq, ws, true); }
    return { posts: p, faq: f };
  }
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const query = () => (box.querySelector(".pf-search") || {}).value || "";
  const scopeTo = (v) => { const i = box.querySelector(`input[name="pf-in"][value="${v}"]`); if (i) i.click(); };
  const post = (p, wide) => {
    const a = cardOf[p.slug];
    if (!a) return null;
    const c = a.cloneNode(true);
    if (wide) c.classList.add("fn-row");
    return c;
  };
  const head = (id, title, n, link) => h("div", { class: "sr-head" }, h("h2", { id }, title, " ", h("span", { class: "sr-n" }, n)), link);
  const go = (label, onclick) => h("button", { type: "button", class: "linkish sr-go", onclick }, label, " →");

  // the tray's context row: what All searches (and jump chips once there are results), or the Field notes tools
  const ctx = box.querySelector(".pf-ctx");
  const allNote = h("p", { class: "ctx-note" }, "Searching ", h("b", {}, "missions"), ", ", h("b", {}, "Field notes"), " and ", h("b", {}, "the FAQ"), ".");
  const allHint = h("span", { class: "ctx-hint" }, " Pick ", h("b", {}, "Missions"), " for moods, distance and Filters.");
  const jumps = h("div", { class: "ctx-jumps" });
  const topicRow = h("div", { class: "ctx-topics", role: "radiogroup", "aria-label": "Topic" },
    ["", ...topics].map((t) => h("label", {}, h("input", { type: "radio", name: "sr-topic", value: t, checked: !t }), h("span", {}, t || "All topics"))));
  topicRow.addEventListener("change", (e) => { topic = e.target.value; draw(); });
  const order = h("button", { type: "button", class: "ctx-order", "aria-label": "Order: newest first. Tap for oldest first" },
    svg('<path d="M7 4v16M3 16l4 4 4-4M17 20V4M13 8l4-4 4 4"/>', 18), h("span", {}, "Newest first"));
  order.addEventListener("click", () => {
    oldest = !oldest;
    order.querySelector("span").textContent = oldest ? "Oldest first" : "Newest first";
    order.setAttribute("aria-label", `Order: ${oldest ? "oldest" : "newest"} first. Tap for ${oldest ? "newest" : "oldest"} first`);
    draw();
  });

  function drawAll() {
    const m = match(words);
    const q = query().trim();
    const parts = [];
    const chip = (href, label, n) => h("a", { class: "ctx-jump", href }, label, " ", h("b", {}, String(n)));
    jumps.replaceChildren(...[shown && chip("#sr-missions", "Missions", shown), m.posts.length && chip("#sr-posts", "Field notes", m.posts.length),
      m.faq.length && chip("#sr-faq", "FAQ", m.faq.length)].filter(Boolean));
    if (shown) {
      const cards = [...document.querySelectorAll(".search-list .pack-cards a.card:not([hidden])")].slice(0, 4).map((c) => c.cloneNode(true));
      parts.push(h("section", { class: "sr-group", "aria-labelledby": "sr-missions" },
        head("sr-missions", "Missions", `${shown} match “${q}”`, go(`See all ${plural(shown, "mission", "missions")}`, () => scopeTo("missions"))),
        h("div", { class: "cards" }, cards)));
    }
    if (m.posts.length) {
      parts.push(h("section", { class: "sr-group", "aria-labelledby": "sr-posts" },
        head("sr-posts", "Field notes", plural(m.posts.length, "post", "posts"), go("Search only Field notes", () => scopeTo("fieldnotes"))),
        h("div", { class: "sr-rows" }, m.posts.map((p) => post(p, true)))));
    }
    if (m.faq.length) {
      parts.push(h("section", { class: "sr-group", "aria-labelledby": "sr-faq" },
        head("sr-faq", "From the FAQ", plural(m.faq.length, "answer", "answers")),
        h("div", { class: "sr-faq" }, m.faq.slice(0, 6).map((f) => h("div", { class: "sr-answer" },
          h("h3", {}, f.q), h("p", {}, f.a.length > 260 ? `${f.a.slice(0, 250).replace(/\s+\S*$/, "")}…` : f.a),
          h("a", { href: `/faq/#${encodeURIComponent(f.id)}` }, "Read the answer →"))))));
    }
    if (!parts.length) {
      parts.push(h("div", { class: "sr-none" }, h("p", {}, `Nothing yet for “${q}”. `,
        go("Try Missions", () => scopeTo("missions")), " for the full list, with moods, distance and Filters.")));
    }
    out.replaceChildren(...parts);
  }

  function drawPosts() {
    let ps = words.length ? find(posts, words, false) : posts.slice();
    if (words.length && !ps.length) ps = find(posts, words, true);
    if (topic) ps = ps.filter((p) => (p.topics || []).includes(topic));
    if (!words.length) ps.sort((a, b) => (oldest ? 1 : -1) * (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
    const q = query().trim();
    out.replaceChildren(ps.length
      ? h("div", { class: "fn-grid sr-posts" }, ps.map((p) => post(p, false)))
      : h("div", { class: "sr-none" }, h("p", {}, posts.length ? (q ? `No posts match “${q}”${topic ? ` in ${topic}` : ""}. ` : `No posts in ${topic} yet. `)
        : "No Field notes yet. ", h("a", { href: "/fieldnotes/" }, "See Field notes"))));
  }

  function draw() {
    const scope = box.dataset.scope || "missions";
    words = searchWords(query());
    const typed = words.length > 0;
    const results = scope === "fieldnotes" || (scope === "all" && typed);
    if (places) places.hidden = scope === "fieldnotes" || typed;
    if (list) list.hidden = results;
    out.hidden = !results;
    if (ctx) {
      if (scope === "all") ctx.replaceChildren(allNote, typed ? jumps : allHint);
      else if (scope === "fieldnotes") ctx.replaceChildren(topics.length ? topicRow : "", order);
    }
    if (scope === "all" && typed) drawAll();
    else if (scope === "fieldnotes") drawPosts();
    else out.replaceChildren();
  }

  box.addEventListener("pf:applied", (e) => { shown = e.detail.shown; draw(); });
  box.addEventListener("pf:scope", draw);
  // Field notes doesn't need the catalog: search as you type there even before it arrives
  box.addEventListener("input", (e) => { if (e.target.classList.contains("pf-search") && box.dataset.scope === "fieldnotes") draw(); });
  draw();
})();
