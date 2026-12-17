/* "Make a photo card" (BETA): after a mission, put your own photo in an AmbleBee card to keep or share.
   docs/systems/photo-cards.md has the design; docs/standards/privacy.md the promise.

   The photo never leaves this device. It's read from the file you pick, drawn on a canvas right here (the way Save as
   image works, site/js/image.js) and handed back as a download, a copy or the share sheet. Nothing is uploaded, nothing
   is stored: not on this device, not with a profile, not by Intake. Re-drawing the pixels also drops the photo's
   location data. The card never shows an address or coordinates.

   AmblePhotoCard.button(c) makes the button for one completion c (a record from site/js/done.js). It's on each time
   you did a mission (the Mark done box) and on each one in Your missions (site/js/me.js). The only thing it can
   change is that completion's day, and only if you say Yes when asked. */
(function () {
  "use strict";
  if (window.AmblePhotoCard) return;
  var U = window.AmbleUtil, el = U.el;

  // ---- the four shapes; each keeps its own look ---------------------------------------------------------
  // photo: where the photo goes on the card (what the crop is about), in card pixels
  var SHAPES = {
    portrait: { label: "Portrait", ratio: "4:5", w: 1080, h: 1350, photo: { x: 0, y: 0, w: 1080, h: 1000 } },
    landscape: { label: "Landscape", ratio: "3:2", w: 1620, h: 1080, photo: { x: 56, y: 56, w: 1508, h: 772 } },
    square: { label: "Square", ratio: "1:1", w: 1080, h: 1080, photo: { x: 0, y: 0, w: 1080, h: 1080 } },
    // Stories: the top 250 and bottom 300 pixels stay clear for Instagram's own buttons
    story: { label: "Story", ratio: "9:16", w: 1080, h: 1920, photo: { x: 196, y: 432, w: 688, h: 720 } },
  };
  var ORDER = ["portrait", "landscape", "square", "story"];
  var ZMAX = 4;          // zoom: 1 = the photo just covers its frame; it never goes below that except with Fit whole photo
  var LINE_MAX = 80;
  var BAND = "rgba(90, 62, 43, .78)";   // walnut under text on a photo: white text stays above 4.5:1 even over pure white
  var C = {   // always the light palette, so cards look the same everywhere (as in image.js)
    oat: "#EFE7D8", paper: "#FFFDF8", linen: "#FAF5EC", lineStrong: "#D9CDB6", sage: "#A3B18A", sageDeep: "#566B48",
    honey: "#D8A65A", honeyTint: "#F6E6C6", honeyDeep: "#885E25", walnut: "#5A3E2B", walnutSoft: "#7A5A42", ink: "#4A3323",
  };
  var F = {
    display: function (w, px) { return w + " " + px + 'px "Fraunces Variable", "Fraunces", Georgia, serif'; },
    body: function (w, px) { return w + " " + px + 'px "Nunito Variable", "Nunito", "Segoe UI", system-ui, sans-serif'; },
    hand: function (px) { return "700 " + px + 'px "Caveat", "Segoe Print", "Bradley Hand", cursive'; },
  };
  // the hive-and-bee mark (the same artwork as BEE in site/js/reveal.js), only ever in the wordmark
  var HIVE = '<path d="M6 21 h14" stroke="#7A5A42" stroke-width="2" stroke-linecap="round"/><path d="M8 21 C8 15 9 11 13 7 C17 11 18 15 18 21z" fill="#D8A65A"/><path d="M9.5 17 h7 M9 19 h8 M10.5 14.5 h5" stroke="#B5853F" stroke-width="1.3" stroke-linecap="round"/><path d="M11.5 21 v-2 a1.5 1.5 0 0 1 3 0 v2z" fill="#5A3E2B"/><ellipse cx="20" cy="6" rx="2.6" ry="1.8" fill="#FFFDF8" stroke="#7A5A42" stroke-width=".9" transform="rotate(-25 20 6)"/><ellipse cx="21.3" cy="9" rx="3.4" ry="2.5" fill="#E8B54A"/><path d="M20.6 6.8 v4.4 M22.4 7 v4" stroke="#5A3E2B" stroke-width="1"/><circle cx="24.4" cy="8.7" r="1.5" fill="#5A3E2B"/>';
  var COMPASS = '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>';   // a pack without an icon
  var UI = {
    camera: '<path d="M4 8h3l2-2.5h6L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="3.5"/>',
    x: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    minus: '<path d="M6 12h12"/>',
    plus: '<path d="M6 12h12M12 6v12"/>',
    download: '<path d="M12 4v11"/><path d="M7 10.5l5 5 5-5"/><path d="M5 20h14"/>',
    share: '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4"/>',
    copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
  };
  function icon(markup, size) {
    var t = document.createElement("template");
    t.innerHTML = '<svg aria-hidden="true" width="' + (size || 20) + '" height="' + (size || 20) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' + markup + "</svg>";
    return t.content.firstChild;
  }
  function svgImage(markup, size, stroke, viewBox) {
    var src = '<svg xmlns="http://www.w3.org/2000/svg" width="' + size + '" height="' + size + '" viewBox="' + (viewBox || "0 0 24 24") +
      '" fill="none" stroke="' + (stroke || "none") + '" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' + markup + "</svg>";
    return new Promise(function (res) { var i = new Image(); i.onload = function () { res(i); }; i.onerror = function () { res(null); }; i.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src); });
  }

  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function dayOf(v) { var p = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || ""); return p ? new Date(+p[1], +p[2] - 1, +p[3]) : null; }
  function prettyDay(v) { var t = dayOf(v); return t ? MONTHS[t.getMonth()] + " " + t.getDate() + ", " + t.getFullYear() : ""; }

  // ---- what the card needs about the mission: its number, its pack's name and icon (catalog.json, icons.json) ----
  var lookups = null;
  function lookup() {
    if (!lookups) {
      var get = function (url) { return fetch(url, { cache: "force-cache" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); };
      lookups = Promise.all([get("/catalog.json"), get("/icons.json")]);
    }
    return lookups;
  }
  function missionInfo(c) {
    return lookup().then(function (got) {
      var cat = got[0] || {}, icons = (got[1] && got[1].packs) || {};
      var m = (cat.missions || []).find(function (x) { return x.full_id === c.mission; }) || null;
      var packId = (m && m.pack) || (c.snapshot && c.snapshot.pack) || "";
      var pack = (cat.packs || []).find(function (p) { return p.id === packId; }) || null;
      return {
        name: (m && m.name) || c.name, number: m ? m.number : null, pack: pack ? pack.name : "",
        icon: pack && Object.prototype.hasOwnProperty.call(icons, pack.icon) ? icons[pack.icon] : COMPASS,
      };
    });
  }

  // ---- drawing helpers ------------------------------------------------------------------------------------
  function rrect(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  function wrap(ctx, text, width, maxLines) {
    var out = [], line = "";
    String(text || "").split(/\s+/).filter(Boolean).forEach(function (w) {
      var test = line ? line + " " + w : w;
      if (ctx.measureText(test).width <= width || !line) line = test; else { out.push(line); line = w; }
    });
    if (line) out.push(line);
    if (out.length > maxLines) {
      out = out.slice(0, maxLines);
      var last = out[maxLines - 1];
      while (last && ctx.measureText(last + "…").width > width) last = last.replace(/\s*\S+$/, "");
      out[maxLines - 1] = (last || "") + "…";
    }
    return out;
  }
  // the biggest size (down to min) that keeps text on one line; under min it wraps (up to maxLines)
  function fitText(ctx, font, text, width, max, min, maxLines) {
    for (var px = max; px >= min; px -= 2) { ctx.font = font(px); if (ctx.measureText(text).width <= width) return { px: px, lines: [text] }; }
    ctx.font = font(min);
    return { px: min, lines: wrap(ctx, text, width, maxLines) };
  }
  function spaced(ctx, text, x, y, gap, align) {   // letter-spaced capitals, drawn by hand (canvas letterSpacing isn't everywhere)
    var w = 0, i;
    for (i = 0; i < text.length; i++) w += ctx.measureText(text[i]).width + (i < text.length - 1 ? gap : 0);
    var cx = align === "center" ? x - w / 2 : align === "right" ? x - w : x;
    var keep = ctx.textAlign; ctx.textAlign = "left";
    for (i = 0; i < text.length; i++) { ctx.fillText(text[i], cx, y); cx += ctx.measureText(text[i]).width + gap; }
    ctx.textAlign = keep;
    return w;
  }
  function spacedWidth(ctx, text, gap) { var w = 0; for (var i = 0; i < text.length; i++) w += ctx.measureText(text[i]).width + (i < text.length - 1 ? gap : 0); return w; }

  // where the photo sits in its frame: scale s, and the photo pixel at the frame's middle (cx, cy)
  function placement(st, frame) {
    var img = st.photo, cover = Math.max(frame.w / img.width, frame.h / img.height);
    if (st.fit) return { s: Math.min(frame.w / img.width, frame.h / img.height), cx: img.width / 2, cy: img.height / 2 };
    var s = cover * st.zoom;
    var hw = frame.w / s / 2, hh = frame.h / s / 2;
    return { s: s, cx: Math.min(Math.max(st.fx * img.width, hw), img.width - hw), cy: Math.min(Math.max(st.fy * img.height, hh), img.height - hh) };
  }
  function drawPhoto(ctx, st, frame, radius) {
    ctx.save();
    if (radius) rrect(ctx, frame.x, frame.y, frame.w, frame.h, radius); else { ctx.beginPath(); ctx.rect(frame.x, frame.y, frame.w, frame.h); }
    ctx.clip();
    ctx.fillStyle = C.oat; ctx.fillRect(frame.x, frame.y, frame.w, frame.h);   // Fit whole photo: the gaps are oat paper
    if (st.photo) {
      var p = placement(st, frame), w = st.photo.width * p.s, h = st.photo.height * p.s;
      ctx.drawImage(st.photo, frame.x + frame.w / 2 - p.cx * p.s, frame.y + frame.h / 2 - p.cy * p.s, w, h);
    }
    ctx.restore();
  }
  // a see-through walnut band over the photo, with the photo softly blurred behind it where the browser can
  function band(ctx, st, frame, y, h, fast) {
    ctx.save();
    ctx.beginPath(); ctx.rect(frame.x, y, frame.w, h); ctx.clip();
    if (!fast && st.photo && "filter" in ctx) { ctx.filter = "blur(14px)"; drawPhoto(ctx, st, frame, 0); ctx.filter = "none"; }
    ctx.fillStyle = BAND; ctx.fillRect(frame.x, y, frame.w, h);
    ctx.restore();
  }
  function perforated(ctx, x, y, w, h, r, fill) {   // a postage stamp's edge: a rectangle with half-circles bitten out
    var k = 2, cv = document.createElement("canvas"), c2 = cv.getContext("2d");   // on its own canvas, so the bites don't cut the photo
    cv.width = (w + r * 2) * k; cv.height = (h + r * 2) * k;
    c2.scale(k, k); c2.translate(r, r);
    c2.fillStyle = fill; c2.fillRect(0, 0, w, h);
    c2.globalCompositeOperation = "destination-out";
    var step = r * 3.2, i;
    for (i = step / 2; i < w; i += step) { c2.beginPath(); c2.arc(i, 0, r, 0, 7); c2.arc(i, h, r, 0, 7); c2.fill(); }
    for (i = step / 2; i < h; i += step) { c2.beginPath(); c2.arc(0, i, r, 0, 7); c2.arc(w, i, r, 0, 7); c2.fill(); }
    ctx.drawImage(cv, x - r, y - r, w + r * 2, h + r * 2);
  }
  function wordmark(ctx, art, x, y, px, align, light) {   // "AmbleBee Missions" with the hive, baseline y
    ctx.font = F.display(600, px);
    var a = "AmbleBee ", b = "Missions", wa = ctx.measureText(a).width, w = wa + ctx.measureText(b).width + px * 1.3;
    var left = align === "right" ? x - w : align === "center" ? x - w / 2 : x;
    if (art.hive) ctx.drawImage(art.hive, left - px * 0.2, y - px * 1.3, px * 1.4, px * 1.3);
    ctx.textAlign = "left"; ctx.fillStyle = light ? C.paper : C.ink; ctx.fillText(a, left + px * 1.3, y);
    ctx.fillStyle = light ? C.honeyTint : C.sageDeep; ctx.fillText(b, left + px * 1.3 + wa, y);
  }

  // ---- the four looks ---------------------------------------------------------------------------------------
  // d: { name, number, pack, day ("" = hidden), line }; art: { packWhite, packSage, packHoney, hive }
  function doneText(d) { return d.day ? "Done " + prettyDay(d.day) : ""; }
  function missionNo(d) { return d.number ? "Mission " + d.number : "Mission"; }

  var LOOKS = {
    // a ticket: the photo on top, a paper stub below with a perforated edge
    portrait: function (ctx, st, d, art, fast) {
      var S = SHAPES.portrait, f = S.photo, P = 64;
      ctx.fillStyle = C.paper; ctx.fillRect(0, 0, S.w, S.h);
      drawPhoto(ctx, st, f);
      if (d.line) {   // the line on a walnut band at the photo's foot
        ctx.font = F.hand(54);
        var ll = wrap(ctx, d.line, f.w - P * 2, 2), bh = 40 + ll.length * 58;
        band(ctx, st, f, f.y + f.h - bh, bh, fast);
        ctx.fillStyle = C.paper; ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";
        ll.forEach(function (l, i) { ctx.fillText(l, P, f.y + f.h - bh + 66 + i * 58); });
      }
      // the tear line
      ctx.fillStyle = C.lineStrong;
      for (var x = 14; x < S.w; x += 28) { ctx.beginPath(); ctx.arc(x, f.y + f.h + 2, 5, 0, 7); ctx.fill(); }
      var y = f.y + f.h + 72;
      if (art.packSage) ctx.drawImage(art.packSage, P, y - 30, 36, 36);
      ctx.font = F.body(800, 26); ctx.fillStyle = C.sageDeep; ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";
      spaced(ctx, (missionNo(d) + (d.pack ? " · " + d.pack : "")).toUpperCase(), P + 48, y, 3);
      var t = fitText(ctx, function (px) { return F.display(600, px); }, d.name, S.w - P * 2, 70, 50, 2);
      ctx.fillStyle = C.ink;
      t.lines.forEach(function (l, i) { ctx.fillText(l, P, y + 22 + t.px + i * t.px * 1.08); });
      y += 22 + t.px + (t.lines.length - 1) * t.px * 1.08;
      if (d.day) { ctx.font = F.body(700, 30); ctx.fillStyle = C.walnutSoft; ctx.fillText(doneText(d), P, y + 52); }
      wordmark(ctx, art, S.w - P, S.h - 44, 34, "right");
    },
    // the photo in an oat paper frame, the name underneath and a round "mission done" seal with the pack icon
    landscape: function (ctx, st, d, art) {
      var S = SHAPES.landscape, f = S.photo, P = f.x;
      ctx.fillStyle = C.linen; ctx.fillRect(0, 0, S.w, S.h);
      ctx.save(); ctx.shadowColor = "rgba(90,62,43,.22)"; ctx.shadowBlur = 18; ctx.shadowOffsetY = 6;
      rrect(ctx, f.x, f.y, f.w, f.h, 20); ctx.fillStyle = C.oat; ctx.fill(); ctx.restore();
      drawPhoto(ctx, st, f, 20);
      // the seal
      var sx = S.w - P - 104, sy = f.y + f.h + 128, r = 100;
      ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.fillStyle = C.honeyTint; ctx.fill();
      ctx.lineWidth = 4; ctx.strokeStyle = C.honeyDeep; ctx.stroke();
      ctx.beginPath(); ctx.arc(sx, sy, r - 46, 0, 7); ctx.lineWidth = 2.5; ctx.stroke();
      if (art.packHoney) ctx.drawImage(art.packHoney, sx - 34, sy - 34, 68, 68);
      ctx.font = F.body(900, 19); ctx.fillStyle = C.honeyDeep; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      var ring = "AMBLEBEE MISSIONS · MISSION DONE · ", step = (Math.PI * 2) / ring.length;
      for (var i = 0; i < ring.length; i++) {
        ctx.save(); ctx.translate(sx, sy); ctx.rotate(-Math.PI / 2 + i * step); ctx.translate(0, -(r - 23)); ctx.fillText(ring[i], 0, 0); ctx.restore();
      }
      ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
      // the name, then mission · pack · day; the line goes beside them in handwriting
      var room = sx - r - 40 - P, nameW = d.line ? room * 0.6 : room;
      var t = fitText(ctx, function (px) { return F.display(600, px); }, d.name, nameW, 76, 52, 2);
      var y = f.y + f.h + 34 + t.px;
      ctx.fillStyle = C.ink; t.lines.forEach(function (l, k) { ctx.fillText(l, P, y + k * t.px * 1.06); });
      y += (t.lines.length - 1) * t.px * 1.06 + 50;
      ctx.font = F.body(800, 32); ctx.fillStyle = C.sageDeep;
      var one = [missionNo(d), d.pack, doneText(d)].filter(Boolean).join(" · ");   // one line if it fits, else the day goes under
      var meta = ctx.measureText(one).width <= nameW ? [one] : [[missionNo(d), d.pack].filter(Boolean).join(" · "), doneText(d)].filter(Boolean);
      meta.forEach(function (l, k) { ctx.fillText(l, P, y + k * 40); });
      if (d.line) {
        ctx.font = F.hand(50); ctx.fillStyle = C.honeyDeep; ctx.textAlign = "right";
        var ll = wrap(ctx, d.line, room * 0.38, 3);
        var ly = f.y + f.h + 130 - (ll.length - 1) * 27;
        ll.forEach(function (l, k) { ctx.fillText(l, sx - r - 36, ly + k * 54); });
        ctx.textAlign = "left";
      }
    },
    // the photo to the edges, a postage stamp in the corner and the words on a see-through walnut band
    square: function (ctx, st, d, art, fast) {
      var S = SHAPES.square, f = S.photo, P = 56;
      drawPhoto(ctx, st, f);
      ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";
      var t = fitText(ctx, function (px) { return F.display(600, px); }, d.name, S.w - P * 2, 72, 52, 2);
      ctx.font = F.hand(50);
      var ll = d.line ? wrap(ctx, d.line, S.w - P * 2, 2) : [];
      var bh = 40 + 30 + 22 + t.px + (t.lines.length - 1) * t.px * 1.06 + (ll.length ? 18 + ll.length * 54 : 0) + 30 + 34 + 40;
      var top = S.h - bh;
      band(ctx, st, f, top, bh, fast);
      var y = top + 40 + 26;
      ctx.font = F.body(800, 26); ctx.fillStyle = C.paper;
      spaced(ctx, [d.pack, doneText(d)].filter(Boolean).join(" · ").toUpperCase() || missionNo(d).toUpperCase(), P, y, 3);
      ctx.font = F.display(600, t.px);
      t.lines.forEach(function (l, k) { ctx.fillText(l, P, y + 22 + t.px + k * t.px * 1.06); });
      y += 22 + t.px + (t.lines.length - 1) * t.px * 1.06;
      if (ll.length) { ctx.font = F.hand(50); ll.forEach(function (l, k) { ctx.fillText(l, P, y + 18 + 50 + k * 54); }); y += 18 + ll.length * 54; }
      ctx.font = F.body(800, 28); ctx.fillText("AmbleBee Missions", P, S.h - 44);
      ctx.textAlign = "right"; ctx.fillText("amblebee.com", S.w - P, S.h - 44); ctx.textAlign = "left";
      // the stamp, tilted a little
      var sw = 200, sh = 236;
      ctx.save(); ctx.translate(S.w - P - sw / 2 - 8, P + sh / 2 + 8); ctx.rotate(4 * Math.PI / 180);
      ctx.shadowColor = "rgba(0,0,0,.28)"; ctx.shadowBlur = 16; ctx.shadowOffsetY = 6;
      perforated(ctx, -sw / 2, -sh / 2, sw, sh, 7, C.paper);
      ctx.shadowColor = "transparent";
      ctx.fillStyle = C.sageDeep; ctx.fillRect(-sw / 2 + 18, -sh / 2 + 18, sw - 36, sh - 36);
      if (art.packWhite) ctx.drawImage(art.packWhite, -36, -sh / 2 + 34, 72, 72);
      ctx.fillStyle = C.paper; ctx.textAlign = "center";
      ctx.font = F.body(900, 22); spaced(ctx, "MISSION", 0, 40, 3, "center");
      if (d.number) { ctx.font = F.display(600, 64); ctx.fillText(String(d.number), 0, 98); }
      ctx.restore();
    },
    // a polaroid taped to the page, and a ticket underneath like Save as image's
    story: function (ctx, st, d, art) {
      var S = SHAPES.story, f = S.photo;
      ctx.fillStyle = C.oat; ctx.fillRect(0, 0, S.w, S.h);
      // faint honeycomb
      ctx.strokeStyle = "rgba(216,166,90,.16)"; ctx.lineWidth = 2;
      for (var hy = 0, row = 0; hy < S.h + 60; hy += 52, row++) {
        for (var hx = (row % 2) * 45; hx < S.w + 90; hx += 90) {
          ctx.beginPath();
          for (var k = 0; k < 6; k++) { var a = Math.PI / 3 * k + Math.PI / 6; ctx[k ? "lineTo" : "moveTo"](hx + 30 * Math.cos(a), hy + 30 * Math.sin(a)); }
          ctx.closePath(); ctx.stroke();
        }
      }
      wordmark(ctx, art, S.w / 2, 318, 40, "center");
      // the polaroid
      var px = f.x - 40, py = f.y - 40, pw = f.w + 80, ph = f.h + 40 + 150;
      ctx.save(); ctx.translate(S.w / 2, py + ph / 2); ctx.rotate(-2 * Math.PI / 180); ctx.translate(-S.w / 2, -(py + ph / 2));
      ctx.save(); ctx.shadowColor = "rgba(90,62,43,.24)"; ctx.shadowBlur = 30; ctx.shadowOffsetY = 12;
      ctx.fillStyle = C.paper; ctx.fillRect(px, py, pw, ph); ctx.restore();
      drawPhoto(ctx, st, f);
      if (d.line) {
        ctx.font = F.hand(54); ctx.fillStyle = C.ink; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
        var ll = wrap(ctx, d.line, pw - 80, 2);
        ll.forEach(function (l, i) { ctx.fillText(l, S.w / 2, f.y + f.h + 84 - (ll.length - 1) * 26 + i * 54); });
        ctx.textAlign = "left";
      }
      ctx.fillStyle = "rgba(163,177,138,.7)"; ctx.save(); ctx.translate(px + 30, py - 6); ctx.rotate(-12 * Math.PI / 180); ctx.fillRect(-70, -22, 170, 50); ctx.restore();
      ctx.fillStyle = "rgba(216,166,90,.62)"; ctx.save(); ctx.translate(px + pw - 30, py - 6); ctx.rotate(10 * Math.PI / 180); ctx.fillRect(-100, -22, 170, 50); ctx.restore();
      ctx.restore();
      // the ticket: a sage stub with the pack icon and number, then the mission
      var tx = 120, ty = 1360, tw = S.w - 240, th = 236, stub = 196;
      ctx.save(); ctx.shadowColor = "rgba(90,62,43,.16)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 10;
      rrect(ctx, tx, ty, tw, th, 28); ctx.fillStyle = C.paper; ctx.fill(); ctx.restore();
      ctx.save(); rrect(ctx, tx, ty, tw, th, 28); ctx.clip(); ctx.fillStyle = C.sageDeep; ctx.fillRect(tx, ty, stub, th); ctx.restore();
      ctx.setLineDash([8, 8]); ctx.strokeStyle = C.lineStrong; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(tx + stub + 2, ty + 14); ctx.lineTo(tx + stub + 2, ty + th - 14); ctx.stroke(); ctx.setLineDash([]);
      if (art.packWhite) ctx.drawImage(art.packWhite, tx + stub / 2 - 30, ty + 30, 60, 60);
      ctx.fillStyle = C.paper; ctx.textBaseline = "alphabetic";
      ctx.font = F.body(900, 22); spaced(ctx, "MISSION", tx + stub / 2, ty + 132, 3, "center");
      if (d.number) { ctx.font = F.display(600, 64); ctx.textAlign = "center"; ctx.fillText(String(d.number), tx + stub / 2, ty + 198); ctx.textAlign = "left"; }
      var ix = tx + stub + 36, iw = tw - stub - 64, y = ty + 62;
      ctx.font = F.body(800, 24); ctx.fillStyle = C.sageDeep;
      if (d.pack) spaced(ctx, d.pack.toUpperCase(), ix, y, 3);
      var t = fitText(ctx, function (px2) { return F.display(600, px2); }, d.name, iw, 56, 40, 2);
      ctx.fillStyle = C.ink;
      t.lines.forEach(function (l, i) { ctx.fillText(l, ix, y + 14 + t.px + i * t.px * 1.05); });
      y += 14 + t.px + (t.lines.length - 1) * t.px * 1.05;
      ctx.font = F.body(700, 26); ctx.fillStyle = C.walnutSoft;
      ctx.fillText([doneText(d), "amblebee.com"].filter(Boolean).join(" · "), ix, Math.min(y + 46, ty + th - 26));
    },
  };

  function paintCard(canvas, st, d, art, scale, fast) {
    var S = SHAPES[st.shape];
    canvas.width = Math.round(S.w * scale); canvas.height = Math.round(S.h * scale);
    var ctx = canvas.getContext("2d");
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.imageSmoothingQuality = "high";
    LOOKS[st.shape](ctx, st, d, art, fast);
    return canvas;
  }

  // ---- reading the photo: shrunk to a working size, so a 48-megapixel photo doesn't fill the phone's memory ----
  var WORK = 3200;
  function readPhoto(file) {
    return new Promise(function (res, rej) {
      if (!file || !/^image\//.test(file.type || "image/")) { rej(new Error("type")); return; }
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        var k = Math.min(1, WORK / Math.max(img.naturalWidth, img.naturalHeight));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url); res(c);
      };
      img.onerror = function () { URL.revokeObjectURL(url); rej(new Error("read")); };
      img.src = url;
    });
  }

  // ---- the dialog --------------------------------------------------------------------------------------------
  var uid = 0;
  function open(c, from) {
    var id = "pc" + (++uid);
    var st = { shape: "portrait", photo: null, zoom: 1, fx: 0.5, fy: 0.5, fit: false };
    var art = {}, info = { name: c.name, number: null, pack: "" };
    var doneDay = U.ymd(new Date(c.done_at));
    var day = doneDay, showDay = true, line = "";

    var touch = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    var live = el("p", { class: "sr", "aria-live": "polite" });
    function say(t) { live.textContent = ""; setTimeout(function () { live.textContent = t; }, 40); }

    var preview = el("canvas", { class: "pc-canvas", tabindex: "0", role: "img", "aria-describedby": id + "-hint" });
    var zoomOut = el("span", { class: "pc-zoom", "aria-hidden": "true" });
    var picker = el("input", { type: "file", accept: "image/*", class: "pc-file", tabindex: "-1", "aria-hidden": "true" });
    var choose = el("button", { type: "button", class: "btn primary pc-choose" }, icon(UI.camera, 22), "Choose a photo");
    var empty = el("div", { class: "pc-empty" }, choose,
      el("p", { text: "It stays on this device. Nothing is uploaded." }));
    var stage = el("div", { class: "pc-stage" }, zoomOut, preview, empty,
      el("p", { class: "pc-hint", id: id + "-hint", text: touch ? "Drag to move · pinch or use the slider to zoom" : "Drag to move · scroll to zoom · arrow keys nudge" }));

    // shapes: a radio group, so arrow keys move between them
    var shapeRow = el("div", { class: "pc-shape-row" });
    var shapes = el("fieldset", { class: "pc-shapes" }, el("legend", { text: "Shape" }), shapeRow);
    ORDER.forEach(function (k) {
      var S = SHAPES[k], r = el("input", { type: "radio", name: id + "-shape", value: k, checked: k === st.shape, onchange: function () { setShape(k); } });
      var box = el("span", { class: "pc-ratio pc-ratio-" + k, "aria-hidden": "true" });
      shapeRow.append(el("label", { class: "pc-shape" }, r, box, el("span", {}, S.label, el("small", { text: " " + S.ratio }))));
    });

    var slider = el("input", { type: "range", min: "100", max: String(ZMAX * 100), step: "1", value: "100", id: id + "-zoom", class: "pc-slider",
      oninput: function () { st.fit = false; st.zoom = +slider.value / 100; changed(true); } });
    var zoomRow = el("div", { class: "pc-zoomrow" },
      el("button", { type: "button", class: "pc-round", "aria-label": "Zoom out", onclick: function () { zoomBy(1 / 1.15); } }, icon(UI.minus, 20)),
      slider,
      el("button", { type: "button", class: "pc-round", "aria-label": "Zoom in", onclick: function () { zoomBy(1.15); } }, icon(UI.plus, 20)));
    var fitBtn = el("button", { type: "button", class: "linkish", "aria-pressed": "false", text: "Fit whole photo", onclick: function () {
      st.fit = !st.fit; if (!st.fit) st.zoom = 1; changed(); say(st.fit ? "The whole photo fits, with paper around it." : "The photo fills the frame again."); } });
    var tools = el("div", { class: "pc-tools" }, fitBtn,
      el("button", { type: "button", class: "linkish", text: "Center", onclick: function () { st.fx = 0.5; st.fy = 0.5; changed(); say("Centered."); } }),
      el("button", { type: "button", class: "linkish", text: "Reset", onclick: function () { st.zoom = 1; st.fx = 0.5; st.fy = 0.5; st.fit = false; changed(); say("Back to the start."); } }),
      el("button", { type: "button", class: "linkish", text: "Change photo", onclick: function () { picker.click(); } }));
    var position = el("fieldset", { class: "pc-position" }, el("legend", {}, el("label", { for: id + "-zoom", text: "Zoom and position" })), zoomRow, tools);

    var count = el("span", { class: "pc-count", "aria-hidden": "true", text: "0 / " + LINE_MAX });
    var lineIn = el("input", { type: "text", id: id + "-line", maxlength: String(LINE_MAX), class: "pc-line", autocomplete: "off",
      placeholder: "the best part of the day", "aria-describedby": id + "-count",
      oninput: function () { line = lineIn.value.trim(); count.textContent = lineIn.value.length + " / " + LINE_MAX; changed(); } });
    var countSr = el("span", { class: "sr", id: id + "-count", text: "Up to " + LINE_MAX + " characters." });

    var dateIn = el("input", { type: "date", id: id + "-date", value: day, max: U.today(), onchange: function () { setDay(dateIn.value); } });
    var sw = el("button", { type: "button", role: "switch", class: "pc-switch", "aria-checked": "true", "aria-labelledby": id + "-sw",
      onclick: function () { showDay = !showDay; sw.setAttribute("aria-checked", showDay ? "true" : "false"); changed(); } }, el("span", { class: "pc-knob" }));
    var ask = el("div", { class: "pc-ask", role: "group", "aria-label": "Also change it in Your missions?", hidden: true });
    var when = el("div", { class: "pc-when" },
      el("div", { class: "pc-field" }, el("label", { for: id + "-date", text: "When did you go?" }), dateIn),
      el("div", { class: "pc-swwrap" }, el("span", { id: id + "-sw", text: "Show on card" }), sw));

    var saveBtn = el("button", { type: "button", class: "btn primary pc-save", disabled: true, onclick: function () { deliver("save", saveBtn); } }, icon(UI.download, 20), el("span", { text: "Save image" }));
    var second = secondAction();
    var otherBtn = second ? el("button", { type: "button", class: "btn pc-" + second, disabled: true, onclick: function () { deliver(second, otherBtn); } },
      icon(second === "share" ? UI.share : UI.copy, 20), el("span", { text: second === "share" ? "Share" : "Copy image" })) : null;
    var acts = el("div", { class: "pc-acts" }, saveBtn, otherBtn);
    var promise = el("p", { class: "pc-promise" }, icon(UI.lock, 16),
      el("span", { text: "Your photo never leaves this device. AmbleBee never uploads or stores it." }));

    var closeBtn = el("button", { type: "button", class: "pc-close", "aria-label": "Close", onclick: function () { dlg.close(); } }, icon(UI.x, 22));
    var head = el("div", { class: "pc-head" },
      el("h2", { id: id + "-title" }, "Make a photo card ", el("span", { class: "beta-tag", text: "Beta" })),
      el("p", { class: "pc-sub", text: c.name }), closeBtn);
    var controls = el("div", { class: "pc-controls" }, position,
      el("div", { class: "pc-field" }, el("label", { for: id + "-line" }, "A line to remember ", el("span", { class: "opt", text: "(optional)" })), lineIn, count, countSr),
      when, ask, acts, promise, live);
    var dlg = el("dialog", { class: "pc-dialog", "aria-labelledby": id + "-title" },
      el("div", { class: "dialog-body pc-body" }, head, shapes, stage, controls), picker);

    // ---- state changes ----
    var frameReq = 0, dragging = false;
    function changed(fast) {
      var S = SHAPES[st.shape];
      stage.dataset.shape = st.shape;
      fitBtn.setAttribute("aria-pressed", st.fit ? "true" : "false");
      fitBtn.textContent = st.fit ? "Fill the frame" : "Fit whole photo";
      slider.value = String(Math.round(st.zoom * 100));
      var z = st.fit ? "Whole photo" : "Zoom " + Math.round(st.zoom * 100) + "%";
      slider.setAttribute("aria-valuetext", st.fit ? "Whole photo, with paper around it" : Math.round(st.zoom * 100) + "%");
      zoomOut.textContent = z;
      preview.setAttribute("aria-label", "Preview of your " + S.label.toLowerCase() + " card" + (st.photo ? "" : ", waiting for a photo"));
      if (frameReq) cancelAnimationFrame(frameReq);
      frameReq = requestAnimationFrame(function () { frameReq = 0; paintCard(preview, st, cardData(), art, previewScale(), fast || dragging); });
    }
    function previewScale() { var S = SHAPES[st.shape]; return Math.min(1, 1200 / Math.max(S.w, S.h)); }   // sharp enough on a phone, light enough to redraw while dragging
    function cardData() { return { name: info.name, number: info.number, pack: info.pack, day: showDay ? day : "", line: line }; }
    function setShape(k) { st.shape = k; changed(); say(SHAPES[k].label + " card."); }
    function zoomBy(k) { if (!st.photo) return; st.fit = false; st.zoom = Math.min(ZMAX, Math.max(1, st.zoom * k)); changed(); say("Zoom " + Math.round(st.zoom * 100) + "%."); }
    function nudge(dx, dy) {   // in card pixels; moving the photo right means looking further left in it
      if (!st.photo || st.fit) return;
      var f = SHAPES[st.shape].photo, p = placement(st, f);
      st.fx = (p.cx - dx / p.s) / st.photo.width; st.fy = (p.cy - dy / p.s) / st.photo.height;
      var q = placement(st, f); st.fx = q.cx / st.photo.width; st.fy = q.cy / st.photo.height;   // keep it inside, so the next drag starts there
      changed(true);
    }
    function setDay(v) {
      if (!v) { day = ""; ask.hidden = true; changed(); return; }
      var t = dayOf(v);
      if (!t || v > U.today()) return;
      day = v; changed();
      if (v === doneDay) { ask.hidden = true; return; }
      var yes = el("button", { type: "button", class: "btn small primary pc-yes", text: "Yes", onclick: function () {
        var was = new Date(c.done_at), at = new Date(t.getFullYear(), t.getMonth(), t.getDate(), was.getHours(), was.getMinutes());
        var got = window.AmbleDone && window.AmbleDone.update(c.rid, { done_at: at.toISOString() });
        if (got) { c = got; doneDay = v; }
        ask.hidden = true; dateIn.focus();
        say(got ? "Changed in Your missions too." : "Couldn't change it in Your missions. The card still shows " + prettyDay(v) + ".");
      } });
      var no = el("button", { type: "button", class: "btn small pc-no", text: "No", onclick: function () {
        ask.hidden = true; dateIn.focus(); say("Only the card shows " + prettyDay(v) + ".");
      } });
      ask.replaceChildren(el("p", { text: "Also change when you did it in Your missions? " + prettyDay(doneDay) + " becomes " + prettyDay(v) + "." }),
        el("div", { class: "pc-ask-acts" }, yes, no));
      ask.hidden = false;
    }
    function usePhoto(file) {
      if (!file) return;
      say("Opening your photo…");
      readPhoto(file).then(function (img) {
        st.photo = img; st.zoom = 1; st.fx = 0.5; st.fy = 0.5; st.fit = false;
        dlg.classList.add("has-photo");
        saveBtn.disabled = false; if (otherBtn) otherBtn.disabled = false;
        changed(); preview.focus();
        say("Photo added. Drag it or use the arrow keys to place it.");
      }, function () { say("That file couldn't be opened as a photo. Try a JPEG or PNG."); });
      picker.value = "";
    }

    // ---- moving the photo: drag, pinch, wheel, keys ----
    var pts = {}, pinch = null;
    function cardPx() { return SHAPES[st.shape].w / preview.getBoundingClientRect().width; }
    preview.addEventListener("pointerdown", function (e) {
      if (!st.photo) return;
      preview.setPointerCapture(e.pointerId);
      pts[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(pts);
      if (ids.length === 2) { var a = pts[ids[0]], b = pts[ids[1]]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), z: st.zoom }; }
      dragging = true;
    });
    preview.addEventListener("pointermove", function (e) {
      var p = pts[e.pointerId]; if (!p) return;
      var ids = Object.keys(pts);
      if (ids.length === 2 && pinch) {
        p.x = e.clientX; p.y = e.clientY;
        var a = pts[ids[0]], b = pts[ids[1]], dd = Math.hypot(a.x - b.x, a.y - b.y);
        if (pinch.d > 10) { st.fit = false; st.zoom = Math.min(ZMAX, Math.max(1, pinch.z * dd / pinch.d)); changed(true); }
        return;
      }
      var k = cardPx(); nudge((e.clientX - p.x) * k, (e.clientY - p.y) * k);
      p.x = e.clientX; p.y = e.clientY;
    });
    function up(e) { delete pts[e.pointerId]; if (Object.keys(pts).length < 2) pinch = null; if (!Object.keys(pts).length && dragging) { dragging = false; changed(); } }
    preview.addEventListener("pointerup", up);
    preview.addEventListener("pointercancel", up);
    preview.addEventListener("wheel", function (e) {
      if (!st.photo) return;
      e.preventDefault(); st.fit = false;
      st.zoom = Math.min(ZMAX, Math.max(1, st.zoom * Math.exp(-e.deltaY * 0.0015))); changed(true);
      clearTimeout(preview.wheelT); preview.wheelT = setTimeout(function () { changed(); }, 160);
    }, { passive: false });
    preview.addEventListener("keydown", function (e) {
      if (!st.photo) return;
      var step = (e.shiftKey ? 80 : 20), map = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
      if (map[e.key]) { e.preventDefault(); nudge(map[e.key][0], map[e.key][1]); clearTimeout(preview.keyT); preview.keyT = setTimeout(function () { changed(); }, 200); }
      else if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomBy(1.15); }
      else if (e.key === "-" || e.key === "_") { e.preventDefault(); zoomBy(1 / 1.15); }
    });
    // a photo dropped on the preview (computers)
    stage.addEventListener("dragover", function (e) { e.preventDefault(); });
    stage.addEventListener("drop", function (e) { e.preventDefault(); if (e.dataTransfer && e.dataTransfer.files[0]) usePhoto(e.dataTransfer.files[0]); });
    choose.addEventListener("click", function () { picker.click(); });
    picker.addEventListener("change", function () { usePhoto(picker.files && picker.files[0]); });

    // ---- handing the card over: download, copy or the share sheet ----
    function fileName(ext) { return "amblebee-" + String(c.slug || "mission").replace(/[^a-z0-9-]+/gi, "-") + "-" + st.shape + "." + ext; }
    function full(type) {
      var cv = paintCard(document.createElement("canvas"), st, cardData(), art, 1, false);
      return new Promise(function (res) { cv.toBlob(res, type, 0.92); });
    }
    function deliver(how, btn) {
      var label = btn.querySelector("span"), before = label.textContent;
      var back = function (t, ms) { label.textContent = t; setTimeout(function () { label.textContent = before; }, ms || 2200); };
      label.textContent = "Drawing…";
      var type = how === "copy" ? "image/png" : "image/jpeg";   // the clipboard only takes PNG
      full(type).then(function (blob) {
        if (!blob) throw new Error("draw");
        var file = new File([blob], fileName(type === "image/png" ? "png" : "jpg"), { type: type });
        if (how === "copy") {
          return navigator.clipboard.write([new window.ClipboardItem({ "image/png": blob })]).then(function () { back("Copied"); say("Card copied. Paste it wherever you like."); });
        }
        var ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
        if ((how === "share" || ios) && navigator.canShare && navigator.canShare({ files: [file] })) {
          return navigator.share({ files: [file], title: info.name }).then(function () { label.textContent = before; },
            function (e) { if (e && e.name === "AbortError") { label.textContent = before; return; } throw e; });
        }
        var a = el("a", { href: URL.createObjectURL(blob), download: file.name });
        document.body.append(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        back("Saved"); say("Card saved to your downloads.");
      }).catch(function () { back(how === "copy" ? "Couldn't copy, try Save" : "Couldn't save, try again", 2600); });
    }

    dlg.addEventListener("close", function () {
      st.photo = null;   // nothing of the photo is kept
      dlg.remove();
      if (from && from.isConnected) from.focus();
    });
    document.body.append(dlg);
    dlg.showModal();
    choose.focus();
    changed();

    // the pack's icon and the mission's number arrive a moment later (from the catalog the site already caches)
    var fonts = document.fonts && document.fonts.load ? Promise.all([document.fonts.load(F.display(600, 60)), document.fonts.load(F.body(800, 30)),
      document.fonts.load(F.hand(50))]).catch(function () {}) : Promise.resolve();
    Promise.all([missionInfo(c), fonts]).then(function (got) {
      info = got[0];
      return Promise.all([svgImage(info.icon, 96, C.paper), svgImage(info.icon, 96, C.sageDeep), svgImage(info.icon, 96, C.honeyDeep), svgImage(HIVE, 112, "none", "0 0 28 26")]);
    }).then(function (imgs) { art = { packWhite: imgs[0], packSage: imgs[1], packHoney: imgs[2], hive: imgs[3] }; if (dlg.isConnected) changed(); });
    return dlg;
  }

  // phones get Share (the share sheet), computers Copy image; neither shows where the browser can't do it
  function secondAction() {
    var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    try {
      if (coarse && navigator.canShare && navigator.canShare({ files: [new File(["x"], "x.jpg", { type: "image/jpeg" })] })) return "share";
    } catch (e) { /* no file sharing */ }
    if (!coarse && window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) return "copy";
    return null;
  }

  function button(c, small) {
    var b = el("button", { type: "button", class: "btn pc-open" + (small ? " small" : "") }, icon(UI.camera, 20), "Make a photo card",
      el("span", { class: "beta-tag", text: "Beta" }));
    b.addEventListener("click", function () {
      var now = window.AmbleDone ? window.AmbleDone.list().find(function (x) { return x.rid === c.rid; }) : null;
      open(now || c, b);
    });
    return b;
  }

  window.AmblePhotoCard = { button: button, open: open, shapes: SHAPES };
})();
