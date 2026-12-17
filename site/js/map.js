/* The mission map (amblebee.com/map/, from pages/map.html), three levels deep:
     US     every state in its real shape, as a group of small honeycomb cells (site/usmap.json), shaded by how many live
            missions it has; the smallest states get a tag off the coast
     state  the state as its own honeycomb: faint cells where people live (the ZIP codes in /zips.json, the file
            "Distance from" uses, with gaps filled in), green cells holding missions with their count
     area   one cell and the six around it, drawn large; the picked one has a dark edge and its missions are listed beside
            the map. Tap a neighbour to move over to it.
   Resting the mouse on a cell shows a list of its missions to scroll through. The address keeps the place (#oregon,
   #oregon/3,-2), so Back works and a link opens it. Reads only catalog.json, usmap.json and zips.json; sends nothing anywhere. */
(function () {
  "use strict";
  var SVGNS = "http://www.w3.org/2000/svg";
  var NAMES = { al: "Alabama", ak: "Alaska", az: "Arizona", ar: "Arkansas", ca: "California", co: "Colorado", ct: "Connecticut",
    de: "Delaware", fl: "Florida", ga: "Georgia", hi: "Hawaii", id: "Idaho", il: "Illinois", in: "Indiana", ia: "Iowa", ks: "Kansas",
    ky: "Kentucky", la: "Louisiana", me: "Maine", md: "Maryland", ma: "Massachusetts", mi: "Michigan", mn: "Minnesota",
    ms: "Mississippi", mo: "Missouri", mt: "Montana", ne: "Nebraska", nv: "Nevada", nh: "New Hampshire", nj: "New Jersey",
    nm: "New Mexico", ny: "New York", nc: "North Carolina", nd: "North Dakota", oh: "Ohio", ok: "Oklahoma", or: "Oregon",
    pa: "Pennsylvania", ri: "Rhode Island", sc: "South Carolina", sd: "South Dakota", tn: "Tennessee", tx: "Texas", ut: "Utah",
    vt: "Vermont", va: "Virginia", wa: "Washington", wv: "West Virginia", wi: "Wisconsin", wy: "Wyoming" };
  // shades (from, fill, edge, text, label): more missions, deeper green
  var US_STEPS = [[0, "#F8E9C8", "#D8A65A", "#7A5A42", "None yet"], [1, "#E3EAD6", "#A9BE8F", "#3F5235", "1–9"],
    [10, "#B9CBA2", "#8FA678", "#2F3D29", "10–24"], [25, "#7A9363", "#62794F", "#FFFDF8", "25–49"], [50, "#566B48", "#455A39", "#FFFDF8", "50+"]];
  var CELL_STEPS = [[1, "#E3EAD6", "#A9BE8F", "#3F5235", "1"], [2, "#B9CBA2", "#8FA678", "#2F3D29", "2–3"],
    [4, "#7A9363", "#62794F", "#FFFDF8", "4–6"], [7, "#566B48", "#455A39", "#FFFDF8", "7+"]];
  var LAND = ["#F8E9C8", "#E5C78F"], AROUND = [[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]];
  // LAND: open land in a state, the same honey as "None yet" on the US map
  var slug = function (c) { return NAMES[c].toLowerCase().replace(/[^a-z0-9]+/g, "-"); };
  var bySlug = {}; Object.keys(NAMES).forEach(function (c) { bySlug[slug(c)] = c; });
  var $ = function (id) { return document.getElementById(id); };
  var missions = [], counts = {}, zips = null, grids = {}, themeNames = {}, anywhere = [];   // anywhere: Amble Anywhere, no place to pin
  var MODES = { date: "Date", adventure: "Adventure", both: "Date or adventure" }, COSTS = { free: "Free", "$": "$", "$$": "$$", "$$$": "$$$" };

  function el(name, attrs, kids) {
    var e = document.createElementNS(SVGNS, name);
    Object.keys(attrs || {}).forEach(function (k) { if (attrs[k] != null) e.setAttribute(k, attrs[k]); });
    (kids || []).forEach(function (k) { if (k) e.appendChild(k); });
    return e;
  }
  function h(tag, props, kids) {
    var e = document.createElement(tag);
    Object.keys(props || {}).forEach(function (k) { if (k === "text") e.textContent = props[k]; else e.setAttribute(k, props[k]); });
    (kids || []).forEach(function (k) { if (k) e.append(k); });
    return e;
  }
  function label(x, y, s, size, fill, weight) {
    var t = el("text", { x: x, y: y, "text-anchor": "middle", "font-size": size, "font-weight": weight || 900, fill: fill,
      "font-family": "Nunito, system-ui, sans-serif", "pointer-events": "none" });
    t.textContent = s; return t;
  }
  function hexPoints(cx, cy, r) {
    var p = [];
    for (var k = 0; k < 6; k++) { var a = Math.PI / 180 * (60 * k - 30); p.push((cx + r * Math.cos(a)).toFixed(3) + "," + (cy + r * Math.sin(a)).toFixed(3)); }
    return p.join(" ");
  }
  function hex(cx, cy, r, fill, edge, width, cls) {
    return el("polygon", { points: hexPoints(cx, cy, r), fill: fill, stroke: edge, "stroke-width": width, "vector-effect": "non-scaling-stroke", class: cls || "" });
  }
  function step(steps, n) { var s = steps[0]; steps.forEach(function (x) { if (n >= x[0]) s = x; }); return s; }
  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }
  function key(steps) {
    $("map-key").replaceChildren.apply($("map-key"), steps.map(function (s) {
      var i = h("i"); i.style.background = s[1]; return h("span", {}, [i, s[4]]);
    }));
  }
  function stage(svg) { $("map-svg").replaceChildren(svg); size(); }
  // the map takes the room left on the screen below it (with its key underneath), so it never needs scrolling
  function size() {
    var st = $("map-svg"), top = st.getBoundingClientRect().top + window.scrollY;
    var room = window.innerHeight - top - 78;
    var area = $("map-main").classList.contains("area"), svg = st.querySelector("svg"), cap = Math.min(area ? 400 : 640, room);
    var vb = svg && svg.viewBox && svg.viewBox.baseVal, natural = vb && vb.width ? st.clientWidth * vb.height / vb.width : cap;
    // no taller than the map itself needs at this width (a wide map on a phone doesn't float in a tall box)
    st.style.height = Math.round(Math.min(Math.max(280, cap), Math.max(Math.min(natural, 280), Math.min(natural, cap)))) + "px";
    $("map-side").style.maxHeight = Math.max(280, Math.min(area ? 720 : 640, room + 40)) + "px";
  }
  window.addEventListener("resize", size);
  function side(kids) { var s = $("map-side"); $("map-main").classList.remove("area"); s.hidden = !kids; $("map-main").classList.toggle("two", !!kids); if (kids) s.replaceChildren.apply(s, kids); }
  // ---------- pack maturity (docs/systems/mission-packs.md): each state is colored by its pack's tier, from catalog.json ----------
  var TIERS = null, PACKS = {};
  function range(t) { return t.max === null ? t.min + "+" : t.min === t.max ? String(t.min) : t.min + "–" + t.max; }
  function tierSteps() { return TIERS.map(function (t) { return [t.min, t.fill, t.edge, t.text, t.name + " (" + range(t) + ")"]; }); }
  // a state's pack as the catalog has it; a state with no live missions isn't in the catalog, so it's 0 (On the Horizon)
  function packOf(code) {
    var p = PACKS[slug(code)];
    if (p) return p;
    var t0 = TIERS && TIERS.filter(function (t) { return t.min === 0; })[0];
    return { id: slug(code), name: "Amble " + NAMES[code], count: 0, location: NAMES[code], tier: t0 ? t0.id : null };
  }
  function tierName(code) { var p = packOf(code), t = AmbleUtil.tierOf(p, TIERS); return t ? t.name : ""; }
  function stateWords(code) {   // "Nebraska · First Footsteps · 3 missions"
    var n = TIERS ? packOf(code).count : counts[code] || 0, t = TIERS ? tierName(code) : "";
    return NAMES[code] + (t ? " · " + t : "") + " · " + plural(n, "mission");
  }
  function tierBox(code) {   // the state's card, in the header to the right of the title (under it on a phone); none elsewhere
    var box = $("map-tier"), card = code && TIERS ? AmbleUtil.tierCard(packOf(code), TIERS) : null;
    box.hidden = !card;
    box.replaceChildren.apply(box, card ? [card] : []);
    $("map-top").classList.toggle("with-tier", !!card);   // set before the map sizes itself, however the state was opened
  }
  function crumbs(parts) {   // [[text, href]], the last one plain
    $("map-crumbs").replaceChildren.apply($("map-crumbs"), parts.map(function (p, i) {
      return i < parts.length - 1 ? [h("a", { href: p[1], text: (i === 0 ? "← " : "") + p[0] }), h("span", { text: "›", "aria-hidden": "true" })] : [h("b", { text: p[0] })];
    }).reduce(function (a, b) { return a.concat(b); }, []));
  }
  function fit(boxes, pad) {   // a viewBox around [x, y] centers
    var xs = boxes.map(function (b) { return b[0]; }), ys = boxes.map(function (b) { return b[1]; });
    var x0 = Math.min.apply(null, xs) - pad, y0 = Math.min.apply(null, ys) - pad;
    return [x0, y0, Math.max.apply(null, xs) + pad - x0, Math.max.apply(null, ys) + pad - y0].map(function (v) { return v.toFixed(3); }).join(" ");
  }
  function svgFor(viewBox, aria, g) {
    return el("svg", { viewBox: viewBox, preserveAspectRatio: "xMidYMid meet", role: "group", "aria-label": aria }, [g]);
  }

  // ---------- resting the mouse on a cell: its missions in a little list to scroll through ----------
  var pop = null, popTimer = null, hideTimer = null, canHover = window.matchMedia && matchMedia("(hover: hover)").matches;
  function hidePop() { clearTimeout(popTimer); if (pop) { pop.remove(); pop = null; } }
  // beside what it's about (to the right, or the left when there's no room), never under the mouse, so the state or
  // cell stays in reach. It stays while the mouse is on that state or cell, or on the list itself.
  var POP_WAIT = 650;
  function hoverList(a, title, list, hint, anchor) {
    if (!canHover) return;
    a.addEventListener("mouseenter", function () {
      clearTimeout(hideTimer); clearTimeout(popTimer);
      popTimer = setTimeout(function () {
        hidePop();
        pop = h("div", { class: "map-pop", role: "dialog", "aria-label": title }, [h("h3", { text: title }),
          h("ul", {}, list.map(function (m) { return h("li", {}, [h("a", { href: "/missions/" + encodeURIComponent(m.id) + "/", text: m.name })]); })),
          h("p", { class: "hint", text: hint || "Click the cell to see this area up close." })]);
        document.body.append(pop);
        var w = pop.offsetWidth, ht = pop.offsetHeight, r = (anchor || a).getBoundingClientRect(), gap = 12, m = 12;
        var vw = window.innerWidth, vh = window.innerHeight, clamp = function (v, lo, hi) { return Math.max(lo, Math.min(hi, v)); };
        var midY = clamp(r.top + r.height / 2 - ht / 2, m, vh - ht - m), midX = clamp(r.left + r.width / 2 - w / 2, m, vw - w - m);
        // to the right, the left, below, then above: never on top of what the mouse is on, so it can still be clicked
        var spots = [[r.right + gap, midY], [r.left - w - gap, midY], [midX, r.bottom + gap], [midX, r.top - ht - gap]];
        var spot = spots.filter(function (p) { return p[0] >= m && p[0] + w <= vw - m && p[1] >= m && p[1] + ht <= vh - m; })[0];
        if (!spot) { hidePop(); return; }   // nowhere it fits without covering it (a narrow window): no list this time
        pop.style.left = spot[0] + "px";
        pop.style.top = spot[1] + "px";
        pop.addEventListener("mouseenter", function () { clearTimeout(hideTimer); clearTimeout(popTimer); });
        pop.addEventListener("mouseleave", function () { hideTimer = setTimeout(hidePop, 300); });
      }, POP_WAIT);
    });
    a.addEventListener("mouseleave", function () { clearTimeout(popTimer); hideTimer = setTimeout(hidePop, 300); });
  }

  // ---------- the whole country ----------
  // every state as a group of small cells in its real shape (site/usmap.json, made by tools/build_usmap.py), with an
  // outline around each. States too small to tap get a label just off the coast that's a link too.
  var usmap = null, SMALL = 5, EDGE_TO = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];   // the side of a cell each neighbor is on
  var f2 = function (v) { return v.toFixed(2); };
  function corners(x, y, R) { var p = []; for (var k = 0; k < 7; k++) { var a = Math.PI / 180 * (60 * k - 30); p.push([x + R * Math.cos(a), y + R * Math.sin(a)]); } return p; }
  // cells [[q, r], ...] with their centers -> {fill, edge}: the cells as one shape, and its outline (every side whose
  // neighbor isn't in same(q, r))
  function shape(cells, at, R, same) {
    var fill = "", edge = "";
    cells.forEach(function (c) {
      var xy = at(c[0], c[1]), p = corners(xy[0], xy[1], R);
      fill += "M" + p.slice(0, 6).map(function (v) { return f2(v[0]) + "," + f2(v[1]); }).join("L") + "Z";
      EDGE_TO.forEach(function (d, k) {
        if (!same(c[0] + d[0], c[1] + d[1])) edge += "M" + f2(p[k][0]) + "," + f2(p[k][1]) + "L" + f2(p[k + 1][0]) + "," + f2(p[k + 1][1]);
      });
    });
    return { fill: fill, edge: edge };
  }
  // a border that shows on any color: a light line under a dark one, so two neighbors the same green still read apart
  function border(d, layer) {
    layer.append(el("path", { d: d, fill: "none", stroke: "#FFFDF8", "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke", opacity: 0.9 }),
      el("path", { d: d, fill: "none", stroke: "#3E2A1B", "stroke-width": 1.1, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke", opacity: 0.7 }));
  }
  // A state's label where it really fits: every spot in the state (cell centers, and the points between two or three
  // of its cells) is tried, deepest first, and the label goes at the first spot where the whole of it sits inside the
  // state. Two lines (KY over 2) when there's room, else one line (KY 2), else one smaller line.
  function placeLabel(code, cells, n, big, color, at, R, own) {
    var W = Math.sqrt(3) * R;
    var inside = function (x, y) {
      var fq = (Math.sqrt(3) / 3 * x - y / 3) / R, fr = (2 / 3 * y) / R, fs = -fq - fr;
      var q = Math.round(fq), r = Math.round(fr), s = Math.round(fs);
      var dq = Math.abs(q - fq), dr = Math.abs(r - fr), ds = Math.abs(s - fs);
      if (dq > dr && dq > ds) q = -r - s; else if (dr > ds) r = -q - s;
      return own[q + "," + r] === code;
    };
    var PAD = 3.5;   // clear of the border line too
    var fits = function (x, y, w, h) {
      w += PAD * 2; h += PAD * 2;
      for (var i = 0; i <= 8; i++) for (var j = 0; j <= 4; j++) if (!inside(x - w / 2 + w * i / 8, y - h / 2 + h * j / 4)) return false;
      return true;
    };
    var pts = [], mine = {};
    cells.forEach(function (c) { mine[c[0] + "," + c[1]] = 1; });
    cells.forEach(function (c) {
      var p = at(c[0], c[1]); pts.push(p);
      EDGE_TO.forEach(function (d, k) {
        var nb = (c[0] + d[0]) + "," + (c[1] + d[1]);
        if (!mine[nb]) return;
        var p2 = at(c[0] + d[0], c[1] + d[1]); pts.push([(p[0] + p2[0]) / 2, (p[1] + p2[1]) / 2]);
        var d2 = EDGE_TO[(k + 1) % 6], nb2 = (c[0] + d2[0]) + "," + (c[1] + d2[1]);
        if (mine[nb2]) { var p3 = at(c[0] + d2[0], c[1] + d2[1]); pts.push([(p[0] + p2[0] + p3[0]) / 3, (p[1] + p2[1] + p3[1]) / 3]); }
      });
    });
    var mx = pts.reduce(function (t, p) { return t + p[0]; }, 0) / pts.length, my = pts.reduce(function (t, p) { return t + p[1]; }, 0) / pts.length;
    var room = function (p) {   // how far a spot can grow before it leaves the state, checked on rings around it
      for (var rr = R * 0.5; rr < R * 6; rr += R * 0.5) for (var a = 0; a < 12; a++) {
        if (!inside(p[0] + rr * Math.cos(a * Math.PI / 6), p[1] + rr * Math.sin(a * Math.PI / 6))) return rr;
      }
      return R * 6;
    };
    pts.forEach(function (p) { p.room = room(p); p.mid = Math.hypot(p[0] - mx, p[1] - my); });
    pts.sort(function (a, b) { return b.room - a.room || a.mid - b.mid; });
    // widths in Nunito Black, as a share of the font size: M and W are wide, I is narrow, digits about 0.62
    var em = function (t) { return t.split("").reduce(function (w, ch) { return w + (/[MW]/.test(ch) ? 0.98 : ch === "I" ? 0.36 : /\d/.test(ch) ? 0.62 : ch === " " ? 0.28 : 0.78); }, 0); };
    var ab = code.toUpperCase(), one = ab + " " + n;
    var tries = n ? [
      { lines: 2, fs: 11, w: Math.max(em(ab) * 11, em(String(n)) * 9), h: 20 },
      { lines: 1, fs: 10.5, w: em(one) * 10.5, h: 9 },
      { lines: 1, fs: 8.5, w: em(one) * 8.5, h: 7 }] : [
      { lines: 1, fs: 11, w: em(ab) * 11, h: 9 },
      { lines: 1, fs: 8.5, w: em(ab) * 8.5, h: 7 }];
    var pick = null, spot = pts[0];
    for (var t = 0; t < tries.length && !pick; t++) {
      var tr = tries[t], w = tr.w * big, h = tr.h * big;
      for (var i = 0; i < pts.length; i++) if (fits(pts[i][0], pts[i][1], w, h)) { pick = tr; spot = pts[i]; break; }
    }
    pick = pick || tries[tries.length - 1];
    var fs = pick.fs * big, x = spot[0], y = spot[1], g = el("g");
    if (pick.lines === 2) {
      g.append(label(x, y - 1, ab, fs, color), label(x, y + 9.5, String(n), 9, color, 800));
    } else {
      var t1 = label(x, y + fs * 0.36, ab + (n ? " " : ""), fs, color);
      if (n) { var sp = document.createElementNS(SVGNS, "tspan"); sp.setAttribute("font-weight", 800); sp.textContent = String(n); t1.append(sp); }
      g.append(t1);
    }
    return g;
  }

  // the outline of whatever the mouse is on (or the keyboard is on), drawn above everything so neighbors never hide it
  function highlighter(layer) {
    var line = el("path", { d: "", fill: "none", stroke: "#2B1D12", "stroke-width": 3.2, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" });
    layer.append(line);
    return function (a, d) {
      var on = function () { line.setAttribute("d", d); }, off = function () { if (line.getAttribute("d") === d) line.setAttribute("d", ""); };
      a.addEventListener("mouseenter", on); a.addEventListener("focus", on);
      a.addEventListener("mouseleave", off); a.addEventListener("blur", off);
    };
  }
  function drawUS() {
    if (!usmap) { stage(h("p", { class: "map-note", role: "alert", text: "The map couldn't load. Try again in a moment." })); return; }
    var R = 10, W = Math.sqrt(3) * R, boxes = [], own = {}, by = {}, narrow = $("map-svg").clientWidth < 600, big = narrow ? 1.6 : 1;
    var at = function (q, r) { return [W * (q + r / 2), R * 1.5 * r]; }, f = f2;
    // layers, bottom to top: the states (what you tap), their borders, the hover outline, the labels, the coast tags
    var g = el("g"), fills = el("g"), borders = el("g", { "pointer-events": "none" }), over = el("g", { "pointer-events": "none" }),
      labels = el("g", { "pointer-events": "none" });
    g.append(fills, borders, over, labels);
    var mark = highlighter(over);
    usmap.cells.forEach(function (c) { own[c[0] + "," + c[1]] = c[2]; (by[c[2]] = by[c[2]] || []).push(c); });
    var small = [];
    Object.keys(by).forEach(function (code) {
      if (!NAMES[code]) return;
      var n = TIERS ? packOf(code).count : counts[code] || 0, s = step(TIERS ? tierSteps() : US_STEPS, n), cells = by[code];
      var sh = shape(cells, at, R, function (q, r) { return own[q + "," + r] === code; });
      cells.forEach(function (c) { boxes.push(at(c[0], c[1])); });
      var lab = usmap.labels[code], lxy = at(lab[0], lab[1]), tiny = cells.length < SMALL;
      var body = el("path", { d: sh.fill, fill: s[1], stroke: s[1], "stroke-width": 0.6, class: "st" });
      var a = el("a", { href: "#" + slug(code), "aria-label": stateWords(code), class: "us-st" }, [body]);
      fills.append(a); border(sh.edge, borders); mark(a, sh.edge);
      if (!tiny) labels.append(placeLabel(code, cells, n && !narrow ? n : 0, big, s[3], at, R, own));
      hoverList(a, stateWords(code), missions.filter(function (m) { return m.st === code; }).slice(0, 60), "Click to see where they are.", body);
      if (tiny) small.push({ code: code, n: n, s: s, xy: lxy, edge: sh.edge });
    });
    // the little ones: a tag out in the Atlantic, in the same order as up the coast, with a line to the state
    var right = Math.max.apply(null, boxes.map(function (b) { return b[0]; })) + W * 1.6;
    small.sort(function (a, b) { return a.xy[1] - b.xy[1]; });
    function slots() { var last = -Infinity; small.forEach(function (t) { t.y = Math.max(t.xy[1], last + 20 * big); last = t.y; }); }
    function crosses(a, b) {   // do the lines from two states to their tags cross?
      var d = function (p, q, r) { return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]); };
      var p1 = a.xy, p2 = [right, a.y], p3 = b.xy, p4 = [right, b.y];
      return d(p3, p4, p1) * d(p3, p4, p2) < 0 && d(p1, p2, p3) * d(p1, p2, p4) < 0;
    }
    slots();
    for (var pass = 0; pass < small.length; pass++) {   // two states close together (Delaware and New Jersey): swap tags if their lines cross
      var swapped = false;
      for (var i = 0; i + 1 < small.length; i++) {
        if (crosses(small[i], small[i + 1])) { var t0 = small[i]; small[i] = small[i + 1]; small[i + 1] = t0; slots(); swapped = true; }
      }
      if (!swapped) break;
    }
    // Amble Anywhere: a little island out in the Gulf, between Texas and Florida, for the missions that work wherever you
    // are. Two rows of cells, wider than tall, so its name fits; it opens like a state (route: #anywhere)
    if (anywhere.length) {
      var gulfCells = (by.la || []).concat(by.ms || [], by.al || []);
      var r0 = Math.max.apply(null, gulfCells.map(function (c) { return c[1]; })) + 3;
      var gx = (at(usmap.labels.la[0], usmap.labels.la[1])[0] + at(usmap.labels.al[0], usmap.labels.al[1])[0]) / 2;
      var q0 = Math.round(gx / W - r0 / 2), isle = [], mine = {};
      for (var dq = -3; dq <= 3; dq++) isle.push([q0 + dq, r0]);
      for (dq = -3; dq <= 2; dq++) isle.push([q0 + dq, r0 + 1]);
      isle.forEach(function (c) { mine[c[0] + "," + c[1]] = 1; });
      var gs = step(US_STEPS, anywhere.length);
      var ish = shape(isle, at, R, function (q, r) { return !!mine[q + "," + r]; });
      var ibody = el("path", { d: ish.fill, fill: gs[1], stroke: gs[1], "stroke-width": 0.6, class: "st" });
      var any = el("a", { href: "#anywhere", "aria-label": "Amble Anywhere: " + plural(anywhere.length, "mission") + " you can do anywhere", class: "us-st any" }, [ibody]);
      fills.append(any); border(ish.edge, borders); mark(any, ish.edge);
      var mid = [W * (q0 + r0 / 2 + 0.25), R * 1.5 * (r0 + 0.5)];
      labels.append(label(mid[0], mid[1] - (narrow ? -3 : 1.5) * big, "ANYWHERE", (narrow ? 7.5 : 10) * big, gs[3]));
      if (!narrow) labels.append(label(mid[0], mid[1] + 9.5, String(anywhere.length), 9, gs[3], 800));
      isle.forEach(function (c) { boxes.push(at(c[0], c[1])); });
      hoverList(any, "Amble Anywhere: " + plural(anywhere.length, "mission"), anywhere.slice().sort(function (a, b) { return a.name.localeCompare(b.name); }).slice(0, 60),
        "Click to see them all.", ibody);
    }
    small.forEach(function (t) {
      var y = t.y;
      var w = (t.n && !narrow ? 44 : 30) * big, txt = t.code.toUpperCase() + (t.n && !narrow ? " " + t.n : "");
      var pill;
      var a = el("a", { href: "#" + slug(t.code), "aria-label": stateWords(t.code), class: "us-st tag" }, [
        el("path", { d: "M" + f(t.xy[0]) + "," + f(t.xy[1]) + "L" + f(right) + "," + f(y), stroke: "var(--walnut-soft)", "stroke-width": 1, "vector-effect": "non-scaling-stroke", fill: "none" }),
        el("circle", { cx: f(t.xy[0]), cy: f(t.xy[1]), r: 2, fill: "var(--walnut-soft)" }),
        pill = el("rect", { x: f(right), y: f(y - 8.5 * big), width: f(w), height: f(17 * big), rx: f(8.5 * big), fill: t.s[1], stroke: "#3E2A1B", "stroke-opacity": 0.55, "stroke-width": 1.2, "vector-effect": "non-scaling-stroke", class: "edge" }),
        label(right + w / 2, y + 3.8 * big, txt, 10.5 * big, t.s[3])]);
      g.append(a); boxes.push([right + w, y]); mark(a, t.edge);
      hoverList(a, stateWords(t.code), missions.filter(function (m) { return m.st === t.code; }).slice(0, 60), "Click to see where they are.", pill);
    });
    // Tab goes through the states A to Z (the coast tags among them, Amble Anywhere last), not in the map file's
    // order. Shapes never overlap, so moving the links around changes nothing you see.
    Array.prototype.slice.call(g.querySelectorAll("a.us-st")).sort(function (a, b) {
      return (a.classList.contains("any") - b.classList.contains("any")) || a.getAttribute("aria-label").localeCompare(b.getAttribute("aria-label"));
    }).forEach(function (a) { fills.append(a); });
    stage(svgFor(fit(boxes, R + 4), TIERS ? "Every state by how far along its pack is" : "Mission count by state", g));
    crumbs([]); tierBox(null); side(null); key(TIERS ? tierSteps() : US_STEPS); ask(""); jump(true); size();
    $("map-hand").textContent = TIERS ? "Every state, by how far along its pack is" : "Every state, by how many missions it has";
    var total = Object.keys(counts).reduce(function (t, c) { return t + counts[c]; }, 0);
    $("map-foot").textContent = plural(total, "mission") + " with a place, in " + Object.keys(counts).length + " states" +
      (anywhere.length ? ", and " + anywhere.length + " you can do anywhere" : "") + ". Tap a state to see where they are.";
  }

  // on a phone, a menu of states under the US map: the small ones are too small to tap
  function jump(show) {
    var box = $("map-jump");
    if (!show) { box.replaceChildren(); return; }
    var sel = h("select", { id: "map-jump-sel", "aria-label": "Jump to a state" }, [h("option", { value: "", text: "Jump to a state…" })].concat(
      Object.keys(NAMES).sort(function (a, b) { return NAMES[a].localeCompare(NAMES[b]); }).map(function (c) {
        return h("option", { value: slug(c), text: NAMES[c] + " (" + (TIERS ? packOf(c).count : counts[c] || 0) + ")" });
      })).concat(anywhere.length ? [h("option", { value: "anywhere", text: "Amble Anywhere (" + anywhere.length + ")" })] : []));
    sel.addEventListener("change", function () { if (sel.value) location.hash = sel.value; });
    box.replaceChildren(sel);
  }

  // ---------- one state's honeycomb, worked out once ----------
  // The town an area is named after: "north of Fields" is Fields, "about 7 mi southwest of Spearfish" is Spearfish,
  // "Central Park at E 64th St" is Central Park. Real names that start with a direction (North Platte) are left alone,
  // and whatever's left starts with a capital.
  var DIR = "(?:north|south|east|west|northeast|northwest|southeast|southwest)";
  var LEAD = new RegExp("^(?:about [\\d.]+ ?(?:mi|miles|km)\\s+)?(?:" + DIR + "(?:\\s+(?:tip|side|end|edge|shore|coast))?\\s+of(?:\\s+the)?|" +
    "(?:just\\s+)?outside(?:\\s+of)?|near(?:\\s+the)?|downtown|uptown|above|below|by(?:\\s+the)?|on(?:\\s+the)?|at(?:\\s+the)?|off(?:\\s+the)?)\\s+", "i");
  function town(name) {
    var n = (name || "").replace(/\s*\([^)]*\)/g, "").trim();
    for (var i = 0; i < 3 && LEAD.test(n); i++) n = n.replace(LEAD, "");
    n = n.replace(/\s+(?:at|near|by)\s+.*$/i, "").trim();
    return n;
  }
  function cityOf(m) {
    var a = (m.address || "").split(",").map(function (s) { return s.trim(); });
    var b = (m.area || "").split(",").map(function (s) { return s.trim(); }).filter(Boolean);
    var tries = (a.length >= 3 ? [a[a.length - 2]] : []).concat(b.slice().reverse()).map(town).filter(Boolean);
    var best = tries.filter(function (t) { return /^[A-Z0-9]/.test(t); })[0] || tries[0] || "";
    return best ? best.charAt(0).toUpperCase() + best.slice(1) : "";
  }
  function grid(code) {
    if (grids[code]) return grids[code];
    var mine = missions.filter(function (m) { return m.st === code; });
    var land = Object.keys(zips || {}).filter(function (z) { return AmbleUtil.placeState(z) === code; }).map(function (z) { return zips[z]; });
    // a stray place far from the rest of the state (a ZIP filed under the wrong state, an island chain's far end) would
    // stretch the map to fit the empty miles between and shrink every cell, so places over 900 miles from the middle
    // of the state's places are left off. Missions are always drawn.
    if (land.length > 3) {
      var mid = function (i) { var v = land.map(function (p) { return p[i]; }).sort(function (a, b) { return a - b; }); return v[v.length >> 1]; };
      var mLat = mid(0), mLon = mid(1), kc = Math.cos(mLat * Math.PI / 180);
      land = land.filter(function (p) { return Math.hypot((p[0] - mLat) * 69, (p[1] - mLon) * 69 * kc) <= 900; });
    }
    var pts = land.concat(mine.map(function (m) { return m.at; }));
    if (!pts.length) return (grids[code] = { mine: mine, empty: true });
    var lat0 = pts.reduce(function (t, p) { return t + p[0]; }, 0) / pts.length, k = Math.cos(lat0 * Math.PI / 180);
    var xy = function (p) { return [p[1] * k * 69, -p[0] * 69]; };   // in miles
    var xs = pts.map(function (p) { return xy(p)[0]; }), ys = pts.map(function (p) { return xy(p)[1]; });
    var spanMi = Math.max(Math.max.apply(null, xs) - Math.min.apply(null, xs), Math.max.apply(null, ys) - Math.min.apply(null, ys), 1);
    var across = Math.min(45, Math.max(4, spanMi / 22));   // a cell's width in miles: about 22 across the state, 4 to 45 miles
    var R = across / Math.sqrt(3);
    function cell(p) {
      var q = xy(p), fq = (Math.sqrt(3) / 3 * q[0] - q[1] / 3) / R, fr = (2 / 3 * q[1]) / R, fs = -fq - fr;
      var rq = Math.round(fq), rr = Math.round(fr), rs = Math.round(fs);
      var dq = Math.abs(rq - fq), dr = Math.abs(rr - fr), ds = Math.abs(rs - fs);
      if (dq > dr && dq > ds) rq = -rr - rs; else if (dr > ds) rr = -rq - rs;
      return rq + "," + rr;
    }
    var land0 = {}, hits = {};
    land.forEach(function (p) { land0[cell(p)] = 1; });
    // the state's shape from the US map (site/usmap.json): every fine cell inside one of its cells is land too, so empty
    // country (a desert, a forest) fills in and the state keeps its real outline.
    // Skipped for Hawaii (islands) and small states (under 12 US cells), where one US cell is bigger than whole
    // stretches of the state and the ZIP codes already draw it well.
    var coarse = usmap ? usmap.cells.filter(function (u) { return u[2] === code && u.length >= 5; }) : [];
    if (code !== "hi" && coarse.length >= 12) {
      var reach = (usmap.km[code] || usmap.km["*"]) * 0.92 / 1.609, stepMi = across / 2;   // km to miles
      coarse.forEach(function (u) {
        var o = xy([u[3], u[4]]);
        for (var dx = -reach; dx <= reach; dx += stepMi) for (var dy = -reach; dy <= reach; dy += stepMi) {
          if (dx * dx + dy * dy > reach * reach) continue;
          land0[cell([-(o[1] + dy) / 69, (o[0] + dx) / (k * 69)])] = 1;
        }
      });
    }
    mine.forEach(function (m) { var c = cell(m.at); (hits[c] = hits[c] || []).push(m); });
    // fill the gaps where few people live: close small gaps, then fill anything walled in
    var nb = function (kk) { var a = kk.split(",").map(Number); return AROUND.map(function (d) { return (a[0] + d[0]) + "," + (a[1] + d[1]); }); };
    var dil = {}; Object.keys(land0).forEach(function (kk) { dil[kk] = 1; nb(kk).forEach(function (n) { dil[n] = 1; }); });
    var filled = {}; Object.keys(land0).forEach(function (kk) { filled[kk] = 1; });
    Object.keys(dil).forEach(function (kk) { if (nb(kk).every(function (n) { return dil[n]; })) filled[kk] = 1; });
    var qs = [], rs2 = [];
    Object.keys(filled).forEach(function (kk) { var a = kk.split(",").map(Number); qs.push(a[0]); rs2.push(a[1]); });
    if (qs.length) {
      var q0 = Math.min.apply(null, qs) - 1, q1 = Math.max.apply(null, qs) + 1, r0 = Math.min.apply(null, rs2) - 1, r1 = Math.max.apply(null, rs2) + 1;
      var out = {}, todo = [];
      for (var q = q0; q <= q1; q++) for (var r = r0; r <= r1; r++) if (q === q0 || q === q1 || r === r0 || r === r1) { var kk = q + "," + r; if (!filled[kk]) { out[kk] = 1; todo.push(kk); } }
      while (todo.length) nb(todo.pop()).forEach(function (n) {
        var a = n.split(",").map(Number);
        if (a[0] < q0 || a[0] > q1 || a[1] < r0 || a[1] > r1 || out[n] || filled[n]) return;
        out[n] = 1; todo.push(n);
      });
      for (q = q0; q <= q1; q++) for (r = r0; r <= r1; r++) { kk = q + "," + r; if (!out[kk]) filled[kk] = 1; }
    }
    var center = function (kk) { var a = kk.split(",").map(Number); return [R * Math.sqrt(3) * (a[0] + a[1] / 2), R * 1.5 * a[1]]; };
    var names = {}, base = {};
    Object.keys(hits).forEach(function (kk) {
      var tally = {}; hits[kk].forEach(function (m) { var c = cityOf(m); if (c) tally[c] = (tally[c] || 0) + 1; });
      var best = Object.keys(tally).sort(function (a, b) { return tally[b] - tally[a]; })[0];
      base[kk] = best || "";
      names[kk] = best ? best + " area" : "This area";
    });
    // two areas named after the same town: the one with the most missions keeps the name, the others say which side
    var same = {};
    Object.keys(names).forEach(function (kk) { if (base[kk]) (same[base[kk]] = same[base[kk]] || []).push(kk); });
    Object.keys(same).forEach(function (town) {
      var ks = same[town].sort(function (a, b) { return hits[b].length - hits[a].length; });
      var c0 = center(ks[0]);
      ks.slice(1).forEach(function (kk) {
        var c = center(kk), dx = c[0] - c0[0], dy = c[1] - c0[1];
        var side = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "east" : "west") : (dy > 0 ? "south" : "north");
        names[kk] = town + " area (" + side + ")";
      });
    });
    function nameOf(kk) {
      if (names[kk]) return names[kk];
      var c = center(kk), best = null, bd = Infinity;
      Object.keys(hits).forEach(function (h2) { var d = center(h2); d = Math.hypot(d[0] - c[0], d[1] - c[1]); if (d < bd && base[h2]) { bd = d; best = h2; } });
      return best ? "Near " + base[best] : "An open area";
    }
    return (grids[code] = { mine: mine, R: R, across: across, land: filled, hits: hits, center: center, nameOf: nameOf, nb: nb });
  }

  // ---------- one state ----------
  function drawState(code) {
    var G = grid(code), name = NAMES[code];
    crumbs([["All states", "#"], [name]]);
    $("map-hand").textContent = plural(G.mine.length, "mission") + " in " + name;
    tierBox(code);
    if (G.empty) { stage(h("p", { class: "map-note", text: "No missions here yet." })); side(null); key([]); ask(name); return; }
    // the state in its real shape, like the US map: cells edge to edge, faint lines between them, the state's outline,
    // and the counts on top where nothing can cover them
    var centers = [], R = G.R, inState = function (q, r) { var k = q + "," + r; return !!(G.land[k] || G.hits[k]); };
    var g = el("g"), fills = el("g"), lines = el("g", { "pointer-events": "none" }), borders = el("g", { "pointer-events": "none" }),
      over = el("g", { "pointer-events": "none" }), labels = el("g", { "pointer-events": "none" });
    g.append(fills, lines, borders, over, labels);
    var mark = highlighter(over), at = function (q, r) { return G.center(q + "," + r); }, cellsOf = [];
    var one = function (kk, fill, aria, kids) {
      var qr = kk.split(",").map(Number), c = G.center(kk), sh = shape([qr], at, R, function () { return false; });
      centers.push(c); cellsOf.push(qr);
      var body = el("path", { d: sh.fill, fill: fill, stroke: fill, "stroke-width": 0.6, "vector-effect": "non-scaling-stroke" });
      var a = el("a", { href: "#" + slug(code) + "/" + kk, "aria-label": aria }, [body].concat(kids || []));
      a.addEventListener("click", hidePop);
      fills.append(a); mark(a, sh.edge);
      lines.append(el("path", { d: sh.edge, fill: "none", stroke: "#3E2A1B", "stroke-opacity": 0.13, "stroke-width": 1, "vector-effect": "non-scaling-stroke" }));
      return { a: a, body: body, c: c };
    };
    // open land: tap it to see the area, and send us a spot there
    Object.keys(G.land).forEach(function (kk) {
      if (G.hits[kk]) return;
      var where = G.nameOf(kk).replace(/^An open area$/, "Open area"), t = el("title");
      t.textContent = where + ": no missions yet. Tap to send us a spot here.";
      one(kk, LAND[0], where + ": no missions yet", [t]).a.setAttribute("tabindex", "-1");   // a mouse can still open it; Tab skips the empty land
    });
    // areas with missions, top to bottom and left to right, as you'd read them
    Object.keys(G.hits).sort(function (a, b) { var p = G.center(a), q = G.center(b); return (p[1] - q[1]) || (p[0] - q[0]); }).forEach(function (kk) {
      var list = G.hits[kk], s = step(CELL_STEPS, list.length);
      var cell = one(kk, s[1], G.nameOf(kk) + ": " + plural(list.length, "mission"));
      labels.append(label(cell.c[0], cell.c[1] + R * 0.3, String(list.length), R * 0.85, s[3]));
      hoverList(cell.a, G.nameOf(kk) + ": " + plural(list.length, "mission"), list, null, cell.body);
    });
    border(shape(cellsOf, at, R, inState).edge, borders);
    stage(svgFor(fit(centers, R * 1.1), "Missions in " + name + ", by area", g));
    key([["", LAND[0], "", "", "No missions yet"]].concat(CELL_STEPS.map(function (s) { return s.slice(0, 4).concat([s[4] + " here"]); })));
    $("map-foot").textContent = "Each cell is about " + Math.round(G.across) + " miles across. Tap any cell to see that area up close.";
    ask(name); size();
    var top = Object.keys(G.hits).sort(function (a, b) { return G.hits[b].length - G.hits[a].length; });
    side([h("h2", { text: name }), h("p", { class: "sub", text: plural(G.mine.length, "mission") + " in " + plural(top.length, "area") }),
      h("ul", {}, top.slice(0, 12).map(function (kk) {
        return h("li", {}, [h("span", { class: "n", text: String(G.hits[kk].length) }), h("a", { href: "#" + slug(code) + "/" + kk, text: G.nameOf(kk) })]);
      }))]);
  }

  // ---------- one area: the cell and the six around it ----------
  function drawArea(code, kk) {
    var G = grid(code), name = NAMES[code];
    if (G.empty) return drawState(code);
    tierBox(null);   // up close it's about one area: the pack's card stays on the state's own view
    var R = G.R, here = G.hits[kk] || [], g = el("g"), centers = [];
    var cells = [kk].concat(G.nb(kk));
    cells.forEach(function (c2, i) {
      var c = G.center(c2), list = G.hits[c2] || [], inState = G.land[c2] || list.length;
      centers.push(c);
      if (!inState) { g.append(hex(c[0], c[1], R * 0.94, "none", "#E6D7BC", 1.5)); return; }
      var s = list.length ? step(CELL_STEPS, list.length) : [0, LAND[0], LAND[1], "#7A5A42"];
      var now = i === 0;
      var a = el("a", { href: "#" + slug(code) + "/" + c2, "aria-label": G.nameOf(c2) + ": " + plural(list.length, "mission") + (now ? " (showing)" : ""), "aria-current": now ? "true" : null },
        [hex(c[0], c[1], R * 0.94, s[1], now ? "#3E2A1B" : s[2], now ? 4 : 1.5, now ? "" : "c"),
          label(c[0], c[1] + (list.length ? R * 0.12 : R * 0.08), list.length ? String(list.length) : "0", R * (list.length ? 0.62 : 0.42), s[3]),
          label(c[0], c[1] + R * 0.45, G.nameOf(c2).replace(/ area$/, "").slice(0, 16), R * 0.15, s[3], 800)]);
      if (!now) hoverList(a, G.nameOf(c2) + ": " + plural(list.length, "mission"), list);
      a.addEventListener("click", hidePop);
      g.append(a);
    });
    stage(svgFor(fit(centers, R * 1.05), G.nameOf(kk) + " and the areas around it", g));
    var area = G.nameOf(kk);
    crumbs([["All states", "#"], [name, "#" + slug(code)], [area]]);
    $("map-hand").textContent = area + ", " + name;
    key([]); ask(placeFor(G, kk, name)); size();
    $("map-foot").textContent = "Each cell is about " + Math.round(G.across) + " miles across. Tap a cell around it to move over.";
    side([h("h2", { text: area }), h("p", { class: "sub", text: here.length ? plural(here.length, "mission") + " here" : "No missions here yet" }),
      here.length ? h("ul", {}, here.slice().sort(function (a, b) { return a.name.localeCompare(b.name); }).map(function (m) {
        return h("li", { class: "mi" }, [h("a", { href: "/missions/" + encodeURIComponent(m.id) + "/", text: m.name }),
          m.short ? h("small", { text: m.short }) : null, tags(m)]);
      })) : h("p", { class: "empty", text: "Nothing here yet, so this is a great place to start." }),
      h("p", { class: "ask" }, [here.length ? "Know another spot around here? " : "Know a spot around here? ",
        h("a", { href: suggestLink(placeFor(G, kk, name)), text: "Send it to us" }), here.length ? "" : " and it could become a mission."])]);
    $("map-main").classList.add("area"); size();   // up close, the list is the point: a smaller map, a wider list
  }

  // a mission's little tags in the area list: its themes, then date or adventure, the cost, and indoors or out
  function tags(m) {
    var t = m.themes.slice(0, 2).map(function (id) { return [themeNames[id] || id, "th"]; });
    if (MODES[m.mode]) t.push([MODES[m.mode], "md"]);
    if (COSTS[m.cost]) t.push([COSTS[m.cost], "co"]);
    if (m.setting === "indoor" || m.setting === "outdoor") t.push([m.setting === "indoor" ? "Indoors" : "Outdoors", "se"]);
    return t.length ? h("span", { class: "tags" }, t.map(function (x) { return h("i", { class: x[1], text: x[0] }); })) : null;
  }

  // "Send us your spot": the idea form, started with the place (site/js/intake.js, prefillNear)
  function suggestLink(near) { return "/suggest/idea/" + (near ? "?near=" + encodeURIComponent(near) : ""); }
  function placeFor(G, kk, state) {
    var n = G.nameOf(kk);
    if (/^An open area$/.test(n)) return state;
    return n.replace(/^Near /, "").replace(/ \((north|south|east|west)\)$/, "").replace(/ area$/, "") + ", " + state;
  }
  function ask(near) {
    $("map-ask").replaceChildren("Not seeing what you're looking for? ", h("a", { href: suggestLink(near), text: "Send us your spot ›" }));
  }

  // Amble Anywhere: the one honeycomb on its own, with every mission in the list beside it
  function drawAnywhere() {
    var R = 60, g = el("g"), n = anywhere.length, s = n ? step(CELL_STEPS, n) : [0, LAND[0], LAND[1], "#7A5A42"];
    g.append(el("g", {}, [hex(0, 0, R * 0.94, s[1], "#3E2A1B", 4), label(0, R * 0.12, String(n), R * 0.62, s[3]),
      label(0, R * 0.45, "Anywhere", R * 0.15, s[3], 800)]));
    stage(svgFor(fit([[0, 0]], R * 1.05), "Amble Anywhere: " + plural(n, "mission"), g));
    crumbs([["All states", "#"], ["Amble Anywhere"]]); tierBox(null);
    $("map-hand").textContent = "Missions you can do anywhere";
    key([]); ask("");
    $("map-foot").textContent = "These work wherever you are, so they don't have a spot on the map.";
    side([h("h2", { text: "Amble Anywhere" }), h("p", { class: "sub", text: plural(n, "mission") + ", from home or wherever you are" }),
      h("ul", {}, anywhere.slice().sort(function (a, b) { return a.name.localeCompare(b.name); }).map(function (m) {
        return h("li", { class: "mi" }, [h("a", { href: "/missions/" + encodeURIComponent(m.id) + "/", text: m.name }),
          m.short ? h("small", { text: m.short }) : null, tags(m)]);
      })),
      h("p", { class: "ask" }, ["Have an idea that works anywhere? ", h("a", { href: suggestLink(""), text: "Send it to us" })])]);
    $("map-main").classList.add("area"); size();
    window.scrollTo({ top: 0 });
  }

  // Opening a state or area from the keyboard redraws the map, and the link that had focus goes with it: focus moves
  // to the new heading instead of falling back to the top of the page.
  function route() {
    var a = document.activeElement, fromMap = !!(a && a !== document.body && $("map-page").contains(a));
    route2();
    var to = $("map-hand");
    if (fromMap && to && !$("map-page").contains(document.activeElement)) {
      to.setAttribute("tabindex", "-1");
      to.focus({ preventScroll: true });
    }
  }
  function route2() {
    hidePop(); jump(false);
    $("map-main").classList.remove("area");   // the close-up's smaller map: only the close-up turns it back on
    var parts = location.hash.slice(1).split("/"), code = bySlug[parts[0]];
    if (parts[0] === "anywhere") return drawAnywhere();
    if (!code) return drawUS();
    var go = function () { if (parts[1] && /^-?\d+,-?\d+$/.test(parts[1])) drawArea(code, parts[1]); else drawState(code); window.scrollTo({ top: 0 }); };
    if (zips) return go();
    stage(h("p", { class: "map-note", text: "Loading " + NAMES[code] + "…" }));
    fetch("/zips.json", { cache: "force-cache" }).then(function (r) { return r.json(); })
      .then(function (j) { zips = j.zips || {}; }).catch(function () { zips = {}; }).then(go);
  }

  var gotMap = fetch("/usmap.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { usmap = j; }).catch(function () { /* the note says so */ });
  fetch("/catalog.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (cat) {
    (cat.themes || []).forEach(function (t) { themeNames[t.id] = t.label; });
    if (Array.isArray(cat.tiers) && cat.tiers.length && window.AmbleUtil && AmbleUtil.tierOf) {   // an older catalog: the old shading
      TIERS = cat.tiers;
      (cat.packs || []).forEach(function (p) { PACKS[p.id] = p; });
    }
    (cat.missions || []).forEach(function (m) {
      if (m.pack === "anywhere") {
        anywhere.push({ id: m.id, name: m.name, short: m.short || "", themes: m.themes || [], mode: m.mode || "", cost: m.cost || "", setting: m.setting || "" });
        return;
      }
      var code = bySlug[m.pack], p = m.place || {}, at = p.coords;
      if (!code || !at || at.length < 2) return;
      missions.push({ id: m.id, name: m.name, short: m.short || "", st: code, themes: m.themes || [], mode: m.mode || "", cost: m.cost || "",
        setting: m.setting || "", at: [Number(at[0]), Number(at[1])], address: p.address || "", area: p.area || "" });
      counts[code] = (counts[code] || 0) + 1;
    });
    missions.sort(function (a, b) { return a.name.localeCompare(b.name); });
    window.addEventListener("hashchange", route);
    return gotMap.then(route);
  }).catch(function () { stage(h("p", { class: "map-note", role: "alert", text: "The map couldn't load. Try again in a moment." })); });
})();
