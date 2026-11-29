/* The mission map (amblebee.com/map/, from pages/map.html): every state as one honeycomb cell, shaded by how many live
   missions it has. Tap a state and it becomes its own honeycomb: the faint cells are where people live (the ZIP codes in
   /zips.json, the same file "Distance from" uses), the colored ones hold missions, each with its count. Tap one of those
   to list its missions. Reads only catalog.json and zips.json; sends nothing anywhere. #oregon in the address opens a state. */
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
  // where each state sits in the honeycomb (column, row); odd rows shift right by half a cell
  var TILES = { ak: [0, 0], me: [11, 0], vt: [10, 1], nh: [11, 1],
    wa: [1, 2], id: [2, 2], mt: [3, 2], nd: [4, 2], mn: [5, 2], il: [6, 2], wi: [7, 2], mi: [8, 2], ny: [9, 2], ri: [10, 2], ma: [11, 2],
    or: [1, 3], nv: [2, 3], wy: [3, 3], sd: [4, 3], ia: [5, 3], in: [6, 3], oh: [7, 3], pa: [8, 3], nj: [9, 3], ct: [10, 3],
    ca: [1, 4], ut: [2, 4], co: [3, 4], ne: [4, 4], mo: [5, 4], ky: [6, 4], wv: [7, 4], va: [8, 4], md: [9, 4], de: [10, 4],
    az: [2, 5], nm: [3, 5], ks: [4, 5], ar: [5, 5], tn: [6, 5], nc: [7, 5], sc: [8, 5],
    ok: [4, 6], la: [5, 6], ms: [6, 6], al: [7, 6], ga: [8, 6], hi: [0, 7], tx: [4, 7], fl: [9, 7] };
  // shades: none yet, then more missions = deeper green (fill, edge, text)
  var US_STEPS = [[0, "#F8E9C8", "#D8A65A", "#7A5A42", "None yet"], [1, "#E3EAD6", "#A9BE8F", "#3F5235", "1–9"],
    [10, "#B9CBA2", "#8FA678", "#2F3D29", "10–24"], [25, "#7A9363", "#62794F", "#FFFDF8", "25–49"], [50, "#566B48", "#455A39", "#FFFDF8", "50+"]];
  var CELL_STEPS = [[1, "#E3EAD6", "#A9BE8F", "#3F5235", "1"], [2, "#B9CBA2", "#8FA678", "#2F3D29", "2–3"],
    [4, "#7A9363", "#62794F", "#FFFDF8", "4–6"], [7, "#566B48", "#455A39", "#FFFDF8", "7+"]];
  var slug = function (code) { return NAMES[code].toLowerCase().replace(/[^a-z0-9]+/g, "-"); };
  var bySlug = {}; Object.keys(NAMES).forEach(function (c) { bySlug[slug(c)] = c; });
  var $ = function (id) { return document.getElementById(id); };
  var missions = [], counts = {}, zips = null;

  function el(name, attrs, kids) {
    var e = document.createElementNS(SVGNS, name);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    (kids || []).forEach(function (k) { e.appendChild(k); });
    return e;
  }
  function text(x, y, s, size, fill, weight) {
    var t = el("text", { x: x, y: y, "text-anchor": "middle", "font-size": size, "font-weight": weight || 900, fill: fill,
      "font-family": "Nunito, system-ui, sans-serif" });
    t.textContent = s; return t;
  }
  function hexPoints(cx, cy, r) {
    var p = [];
    for (var k = 0; k < 6; k++) { var a = Math.PI / 180 * (60 * k - 30); p.push((cx + r * Math.cos(a)).toFixed(1) + "," + (cy + r * Math.sin(a)).toFixed(1)); }
    return p.join(" ");
  }
  function step(steps, n) { var s = steps[0]; steps.forEach(function (x) { if (n >= x[0]) s = x; }); return s; }
  function key(steps) {
    $("map-key").replaceChildren.apply($("map-key"), steps.map(function (s) {
      var span = document.createElement("span"), i = document.createElement("i");
      i.style.background = s[1]; span.append(i, s[4]); return span;
    }));
  }
  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  // ---------- the whole country ----------
  function drawUS() {
    var R = 36, W = Math.sqrt(3) * R, g = el("g");
    Object.keys(TILES).forEach(function (c) {
      var col = TILES[c][0], row = TILES[c][1], n = counts[c] || 0, s = step(US_STEPS, n);
      var cx = col * W + (row % 2 ? W / 2 : 0) + W / 2 + 4, cy = row * R * 1.5 + R + 4;
      var a = el("a", { href: "#" + slug(c), "aria-label": NAMES[c] + ": " + plural(n, "mission") });
      a.append(el("polygon", { points: hexPoints(cx, cy, R - 2.5), fill: s[1], stroke: s[2], "stroke-width": 2.5 }),
        text(cx, cy + (n ? -1 : 6), c.toUpperCase(), 19, s[3]), n ? text(cx, cy + 17, String(n), 14, s[3], 800) : el("g"));
      var t = el("title"); t.textContent = NAMES[c] + ": " + plural(n, "mission"); a.append(t);
      g.append(a);
    });
    var svg = el("svg", { viewBox: "0 0 " + Math.ceil(12 * W + 8) + " " + Math.ceil(7 * R * 1.5 + 2 * R + 8), role: "group", "aria-label": "Mission count by state" }, [g]);
    $("map-svg").replaceChildren(svg);
    $("map-top").replaceChildren();
    $("map-hand").textContent = "Every state, by how many missions it has";
    key(US_STEPS);
    $("map-list").replaceChildren();
    var total = Object.keys(counts).reduce(function (t, c) { return t + counts[c]; }, 0);
    $("map-foot").textContent = plural(total, "mission") + " with a place, in " + Object.keys(counts).length + " states. Tap a state to see where they are.";
  }

  // ---------- one state ----------
  function drawState(code) {
    var name = NAMES[code], mine = missions.filter(function (m) { return m.st === code; });
    var back = document.createElement("a"); back.href = "#"; back.className = "map-back"; back.textContent = "← All states";
    var h = document.createElement("h2"); h.textContent = name;
    $("map-top").replaceChildren(back, h);
    $("map-hand").textContent = plural(mine.length, "mission") + " in " + name;
    $("map-list").replaceChildren();
    var land = zips ? Object.keys(zips).filter(function (z) { return window.AmbleUtil && AmbleUtil.placeState(z) === code; })
      .map(function (z) { return zips[z]; }) : [];
    var pts = land.concat(mine.map(function (m) { return m.at; }));
    if (!pts.length) { $("map-svg").replaceChildren(); $("map-foot").textContent = "No missions here yet. Know one? Suggest it on the Contribute page."; key([]); return; }
    // flat projection, squeezed by latitude so the state keeps its shape
    var lat0 = pts.reduce(function (t, p) { return t + p[0]; }, 0) / pts.length, k = Math.cos(lat0 * Math.PI / 180);
    var xy = function (p) { return [p[1] * k, -p[0]]; };
    var xs = pts.map(function (p) { return xy(p)[0]; }), ys = pts.map(function (p) { return xy(p)[1]; });
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    var span = Math.max(x1 - x0, (y1 - y0) * 1.4, 0.05), WIDTH = 760, scale = WIDTH / span;
    var R = Math.max(14, WIDTH / (15 * Math.sqrt(3)));        // about 15 cells across
    var HW = Math.sqrt(3) * R;
    function cell(p) {                                        // which honeycomb cell a place falls in (axial, rounded)
      var q = xy(p), px = (q[0] - x0) * scale, py = (q[1] - y0) * scale;
      var fq = (Math.sqrt(3) / 3 * px - py / 3) / R, fr = (2 / 3 * py) / R, fs = -fq - fr;
      var rq = Math.round(fq), rr = Math.round(fr), rs = Math.round(fs);
      var dq = Math.abs(rq - fq), dr = Math.abs(rr - fr), ds = Math.abs(rs - fs);
      if (dq > dr && dq > ds) rq = -rr - rs; else if (dr > ds) rr = -rq - rs;
      return rq + "," + rr;
    }
    var center = function (key) { var a = key.split(",").map(Number); return [HW * (a[0] + a[1] / 2), R * 1.5 * a[1]]; };
    var bg = {}, hits = {};
    land.forEach(function (p) { bg[cell(p)] = 1; });
    mine.forEach(function (m) { var c = cell(m.at); (hits[c] = hits[c] || []).push(m); });
    var all = Object.keys(bg).concat(Object.keys(hits)), cs = all.map(center);
    var minX = Math.min.apply(null, cs.map(function (c) { return c[0]; })) - R, minY = Math.min.apply(null, cs.map(function (c) { return c[1]; })) - R;
    var maxX = Math.max.apply(null, cs.map(function (c) { return c[0]; })) + R, maxY = Math.max.apply(null, cs.map(function (c) { return c[1]; })) + R;
    var g = el("g");
    Object.keys(bg).forEach(function (kk) { if (hits[kk]) return; var c = center(kk);
      g.append(el("polygon", { points: hexPoints(c[0], c[1], R - 1.5), fill: "#F3E8D3", stroke: "#E6D7BC", "stroke-width": 1.5 })); });
    Object.keys(hits).forEach(function (kk) {
      var c = center(kk), list = hits[kk], s = step(CELL_STEPS, list.length);
      var a = el("a", { href: "#" + slug(code), "aria-label": plural(list.length, "mission") + " here" });
      a.append(el("polygon", { points: hexPoints(c[0], c[1], R - 1.5), fill: s[1], stroke: s[2], "stroke-width": 2 }),
        text(c[0], c[1] + R * 0.28, String(list.length), Math.round(R * 0.8), s[3]));
      var t = el("title"); t.textContent = list.map(function (m) { return m.name; }).join("\n"); a.append(t);
      a.addEventListener("click", function (e) { e.preventDefault(); showList(list, name); });
      g.append(a);
    });
    $("map-svg").replaceChildren(el("svg", { viewBox: [minX, minY, maxX - minX, maxY - minY].map(function (v) { return v.toFixed(0); }).join(" "),
      role: "group", "aria-label": "Missions in " + name + ", grouped into areas" }, [g]));
    key([["", "#F3E8D3", "", "", "No missions yet"]].concat(CELL_STEPS.map(function (s) { return s.slice(0, 4).concat([s[4] + " here"]); })));
    $("map-foot").textContent = zips ? "Each cell is about " + Math.round(span / 15 * 69 * 1.2) + " miles across. Tap one to see its missions." :
      "Tap a cell to see its missions.";
  }
  function showList(list, where) {
    var box = document.createElement("div"); box.className = "map-list";
    var h = document.createElement("h3"); h.textContent = plural(list.length, "mission") + " here";
    var ul = document.createElement("ul");
    list.slice().sort(function (a, b) { return a.name.localeCompare(b.name); }).forEach(function (m) {
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = "/missions/" + encodeURIComponent(m.id) + "/"; a.textContent = m.name; li.append(a); ul.append(li);
    });
    box.append(h, ul); $("map-list").replaceChildren(box);
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function route() {
    var code = bySlug[location.hash.slice(1)];
    if (!code) return drawUS();
    if (zips) return drawState(code);
    $("map-svg").replaceChildren(Object.assign(document.createElement("p"), { className: "map-note", textContent: "Loading " + NAMES[code] + "…" }));
    fetch("/zips.json", { cache: "force-cache" }).then(function (r) { return r.json(); })
      .then(function (j) { zips = j.zips || {}; }).catch(function () { zips = {}; }).then(function () { drawState(code); });
  }

  fetch("/catalog.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (cat) {
    (cat.missions || []).forEach(function (m) {
      var code = bySlug[m.pack], at = m.place && m.place.coords;
      if (!code || !at || at.length < 2) return;
      missions.push({ id: m.id, name: m.name, st: code, at: [Number(at[0]), Number(at[1])] });
      counts[code] = (counts[code] || 0) + 1;
    });
    window.addEventListener("hashchange", route);
    route();
  }).catch(function () { $("map-svg").replaceChildren(Object.assign(document.createElement("p"), { className: "map-note", textContent: "The map couldn't load. Try again in a moment." })); });
})();
