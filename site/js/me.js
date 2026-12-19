/* The profile pages. data-view="profile" (/me/): the missions marked done in this browser, under the stamp book
   (site/js/book.js). data-view="settings" (/me/settings/): the two things stamps need (home state, anniversary),
   the "Not for us" list, and a backup code or file to move it all to another device.
   Reads and writes through site/js/done.js; stamps come from site/js/stamps.js. */
(function () {
  "use strict";
  var U = window.AmbleUtil, el = U.el;
  var D = window.AmbleDone;
  var ST = window.AmbleStamps;
  var P = window.AmbleProfile;   // site/js/profile.js
  var app = document.querySelector(".me-app");
  if (!app || !D) return;
  var outUnsent = false, OUT_ANYWAY = "Sign out anyway and lose those changes";
  var VIEW = app.getAttribute("data-view") === "settings" ? "settings" : "profile";

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var FULL_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  var DAYS_IN = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  // stamps that something done on this page just earned, as words for the status line: take stampsNow() right
  // before the change and pass it in, so stamps you already had never show as new
  function stampsNow() { return ST ? ST.held() : []; }
  function stampNews(before) {
    if (!ST) return "";
    var news = ST.gained(before);
    if (!news.length) return "";
    return " That earned " + (news.length === 1 ? "a new stamp: " : news.length + " new stamps: ") + news.map(function (x) { return x.name; }).join(", ") + ".";
  }
  function pretty(iso) { var t = new Date(iso); return MONTHS[t.getMonth()] + " " + t.getDate() + ", " + t.getFullYear(); }
  var status = el("p", { class: "form-status", role: "status" });
  function say(text, bad) { status.textContent = text; status.classList.toggle("bad", !!bad); }

  function draw() {
    var list = D.list();
    var hidden = Array.from(D.hidden());
    var missions = new Set(list.map(function (c) { return c.mission; }));
    app.replaceChildren();
    if (VIEW === "settings") { drawSettings(list, hidden); return; }

    // ---- what you've done ----
    var top = el("section", { class: "me-done", "aria-labelledby": "me-done-title" });
    if (!list.length) {
      top.append(el("h2", { id: "me-done-title", text: "Nothing marked done yet" }),
        el("p", {}, "When you finish a mission, press ", el("b", { text: "Mark done" }), " on it and it shows up here, with the day you did it and how it went."),
        el("p", {}, el("a", { class: "btn primary", href: "/" }, "Open a mission")));
    } else {
      var oldest = list[list.length - 1];
      top.append(el("h2", { id: "me-done-title" },
        missions.size + (missions.size === 1 ? " mission done" : " missions done")),
        el("p", { class: "hint", text: (list.length > missions.size ? list.length + " times in all, " : "") + "since " + pretty(oldest.done_at) + "." }));
      var ul = el("ul", { class: "me-list" });
      list.forEach(function (c) {
        var bits = [pretty(c.done_at)];
        if (c.rating === "up") bits.push("Loved it");
        if (c.rating === "down") bits.push("Not really");
        if (c.as_date && c.snapshot.mode !== "date") bits.push("As a date");
        var remove = el("button", { type: "button", class: "linkish", "aria-label": "Remove " + c.name + ", " + pretty(c.done_at), text: "Remove" });
        remove.addEventListener("click", function () {
          if (remove.dataset.sure) {
            var gone = ST && ST.wouldLose ? ST.wouldLose(c.rid).map(function (s) { return s.name; }) : [];
            D.remove(c.rid); say("Removed " + c.name + "." + (gone.length ? " " + gone.join(", ") + (gone.length === 1 ? " was" : " were") + " taken back." : ""));
            var next = app.querySelector(".me-list .linkish"); if (next) next.focus();
            return;
          }
          var lost = ST && ST.wouldLose ? ST.wouldLose(c.rid).map(function (s) { return s.name; }) : [];
          remove.dataset.sure = "1";
          remove.textContent = lost.length ? "Remove for good? It takes back " + lost.join(", ") : "Remove for good?";
          remove.setAttribute("aria-label", "Remove " + c.name + " for good?" + (lost.length ? " It takes back the stamp " + lost.join(", ") + "." : ""));
        });
        ul.append(el("li", {},
          el("a", { href: "/missions/" + encodeURIComponent(c.slug) + "/", text: c.name }),
          el("small", { text: bits.join(" · ") }),
          c.note ? el("p", { class: "me-note", text: c.note }) : null,
          el("div", { class: "me-acts" }, window.AmblePhotoCard ? window.AmblePhotoCard.button(c, true) : null, remove)));
      });
      top.append(ul);
    }
    app.append(top, status);
  }

  function drawSettings(list, hidden) {
    // ---- the profile: link, recovery email, another device, signing out ----
    if (P) app.append(profileSection());
    // the rest belongs to a profile: until there is one, Settings is only "Your profile"
    if (P && (!P.has() || P.state().pinNeeded)) {
      if (!P.state().pinNeeded) app.append(deleteLocalSection());
      app.append(status); return;
    }
    app.append(nameSection(), securitySection(), feedbackSection());
    // ---- the two things stamps need ----
    if (ST) app.append(stampsSection());

    // ---- hidden from picks ----
    var hiddenBox = el("section", { class: "me-hidden", id: "not-for-us", "aria-labelledby": "me-hidden-title" },
      el("h2", { id: "me-hidden-title", text: "Not for us" }));
    app.append(hiddenBox);
    if (!hidden.length) {
      hiddenBox.append(el("p", { class: "hint", text: "When you rate a mission \u201cNot really\u201d you can mark it \u201cNot for us\u201d, and it's never picked for you again on this device. Those missions show up here, so you can bring them back." }));
    } else {
      var names = {};
      list.forEach(function (c) { names[c.mission] = c.name; });
      var hul = el("ul", { class: "me-list" });
      hidden.forEach(function (id) {
        hul.append(el("li", {},
          el("span", { class: "me-name", text: names[id] || id.split("/")[1].replace(/-/g, " ") }),
          el("button", { type: "button", class: "linkish", text: "Show it again", onclick: function () {
            D.hide(id, false); say("It can be picked for you again.");
          } })));
      });
      hiddenBox.append(el("p", { class: "hint", text: "These are never picked for you on this device. They still show in Search and on state pages." }), hul);
    }

    // ---- backup ----
    var codeBox = backupCodeBox("me-code");
    var copy = copyBackupButton(codeBox, say);
    var file = downloadBackupButton(say);
    var paste = el("textarea", { id: "me-paste", class: "me-code", rows: "3", placeholder: "AMB1:…" });
    var add = el("button", { type: "button", class: "btn small", text: "Add from this code" });
    add.addEventListener("click", function () { bring(paste.value); });
    var pick = el("input", { id: "me-file", type: "file", accept: ".json,application/json" });
    pick.addEventListener("change", function () {
      var f = pick.files && pick.files[0];
      if (!f) return;
      var r = new FileReader();
      r.onload = function () { bring(String(r.result || "")); pick.value = ""; };
      r.readAsText(f);
    });
    function bring(text) {
      var before = stampsNow(), res = D.importText(text);
      if (!res) { say("That doesn't look like an AmbleBee backup. Check you copied all of it.", true); return; }
      paste.value = "";
      say((res.added ? "Added " + res.added + (res.added === 1 ? " mission." : " missions.") + (res.total > res.added ? " The rest were already here." : "")
        : "Everything in that backup was already here.") + stampNews(before));
    }
    app.append(el("section", { class: "me-backup", id: "keep", "aria-labelledby": "me-backup-title" },
      el("h2", { id: "me-backup-title", text: "Keep a copy" }),
      el("p", {}, "Your missions, stamps and settings live in this browser only. Clearing your browser's data, or a new phone, would lose them, so keep a backup. A code or file holds all of it and can be added on any device."),
      el("div", { class: "backup-row" }, copy, file),
      codeBox,
      el("div", { class: "me-import" },
        el("label", { for: "me-paste", text: "Bring in a backup code" }), paste,
        el("div", { class: "backup-row" }, add),
        el("label", { for: "me-file", text: "Or a backup file" }), pick)),
      status);
    app.append(removeSection());   // last, after Keep a copy
  }

  // ---- backups: the same two buttons in Keep a copy and in "Delete what's on this device" ----
  function backupCodeBox(id) { return el("textarea", { id: id, class: "me-code", rows: "3", readonly: true, "aria-label": "Your backup code", hidden: true }); }
  function copyBackupButton(codeBox, tell) {
    var b = el("button", { type: "button", class: "btn small", text: "Copy a backup code" });
    b.addEventListener("click", async function () {
      codeBox.value = D.exportCode(); codeBox.hidden = false;
      try { await navigator.clipboard.writeText(codeBox.value); tell("Backup code copied. Paste it somewhere safe, like a note to yourself."); }
      catch (e) { codeBox.focus(); codeBox.select(); tell("Select the code and copy it."); }
    });
    return b;
  }
  function downloadBackupButton(tell) {
    var b = el("button", { type: "button", class: "btn small", text: "Download a backup file" });
    b.addEventListener("click", function () {
      var url = URL.createObjectURL(new Blob([D.exportJson()], { type: "application/json" }));
      var a = el("a", { href: url, download: "amblebee-missions-" + new Date().toISOString().slice(0, 10) + ".json" });
      document.body.append(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      tell("Backup file saved.");
    });
    return b;
  }

  // ---- what this device holds, for the sign out and delete confirms (only what's really here is listed) ----
  function stored(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function keep(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* this visit only */ } }
  function listOf(k) { try { var v = JSON.parse(stored(k) || "[]"); return Array.isArray(v) ? v : []; } catch (e) { return []; } }
  function forgetList(withHidden) {
    var list = D.list(), n = new Set(list.map(function (c) { return c.mission; })).size, stamps = ST ? ST.held().length : 0;
    var chips = [];
    if (n) chips.push(el("li", {}, el("b", { text: String(n) }), n === 1 ? " mission done" : " missions done"));
    if (stamps) chips.push(el("li", {}, el("b", { text: String(stamps) }), stamps === 1 ? " stamp" : " stamps"));
    if (D.plans && D.plans().length) chips.push(el("li", { text: "Plans and saved" }));
    if (list.some(function (c) { return c.note || c.rating; })) chips.push(el("li", { text: "Notes and ratings" }));
    if (withHidden && Array.from(D.hidden()).length) chips.push(el("li", { text: "Not for us" }));
    if (listOf("amble.votes").length) chips.push(el("li", { text: "Your list of votes" }));
    if (stored("amble.zip")) chips.push(el("li", { text: "Your ZIP code" }));
    if (listOf("amble.submissions").length) chips.push(el("li", { text: "Forms you've sent" }));
    chips.push(el("li", { text: "Your settings" }));
    return el("ul", { class: "me-forget", "aria-label": "What this device forgets" }, chips);
  }
  var ICONS = {
    out: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11"/>',
    warn: '<path d="M12 3 2 20h20zM12 10v4M12 17h.01"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
    device: '<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M11 18h2"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  };
  function icon(name) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("width", "18"); svg.setAttribute("height", "18");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "2.3");
    svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round"); svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = ICONS[name];   // our own fixed paths, never visitor text
    return svg;
  }

  // ---- Sign out: one confirm, on the profile bar and in Settings (docs/systems/profiles.md) ----
  // The no-recovery-email warning lives only here, at the one moment it matters. Signing out wipes this device's copy,
  // so if changes haven't reached the profile yet it says so, and only the next press signs out anyway (outUnsent).
  var outOpen = false, outMsg = "";
  var OUT_MSG = "Some changes on this device haven't reached your profile yet, because we couldn't send them just now. " +
    "Signing out would lose them. Try again once you're back online, or sign out anyway.";
  function outConfirm(onCancel, onDone) {
    var st = P.state();
    var msg = el("p", { class: "form-status" + (outMsg ? " bad" : ""), role: "status", text: outMsg });
    var yes = el("button", { type: "button", class: "btn small btn-out me-out-yes", text: outUnsent ? OUT_ANYWAY : "Sign out" });
    yes.addEventListener("click", function () {
      yes.disabled = true; yes.textContent = "Signing out…";
      P.signOut(outUnsent).then(function (ok) {
        yes.disabled = false;
        if (ok) { outUnsent = false; outOpen = false; outMsg = ""; onDone(); return; }
        outUnsent = true; outMsg = OUT_MSG;
        // a sync while it tried may have redrawn the confirm: update whichever one is on the page now
        var box = yes.isConnected ? sec : document.querySelector(".me-out-confirm") || sec;
        var y = box.querySelector(".me-out-yes"), m = box.querySelector(".form-status");
        y.textContent = OUT_ANYWAY; m.classList.add("bad"); m.textContent = OUT_MSG;
        y.focus();
      });
    });
    var linkRow = el("div", { hidden: true });
    var copyLink = st.email ? null : el("button", { type: "button", class: "btn small me-out-copy" }, icon("key"), " Copy my profile link");
    if (copyLink) copyLink.addEventListener("click", function () {
      (navigator.clipboard ? navigator.clipboard.writeText(P.link()) : Promise.reject()).then(function () {
        msg.classList.remove("bad"); msg.textContent = "Your profile link is copied. Keep it somewhere safe, like a note to yourself.";
      }, function () {
        linkRow.replaceChildren(copy("me-out-link", P.link(), "Your profile link")); linkRow.hidden = false;
        var i = linkRow.querySelector("input"); if (i) { i.focus(); i.select(); }
      });
    });
    var cancel = el("button", { type: "button", class: "linkish me-out-cancel", text: "Cancel", onclick: function () { outOpen = false; outMsg = ""; onCancel(); } });
    var sec = el("section", { class: "me-confirm me-out-confirm", "aria-labelledby": "me-out-title" },
      el("h3", { id: "me-out-title", tabindex: "-1" }, icon("out"), " Sign out of this device?"),
      el("p", { text: "This device forgets everything in your profile. It all stays safe in your profile, ready for the next time you open it." }),
      forgetList(false),
      el("p", { class: "hint", text: "Votes, feedback and forms you've already sent stay counted. Only this device's copy goes." }),
      st.email ? null : el("div", { class: "me-warn" }, icon("warn"),
        el("p", {}, el("b", { text: "You haven't added a recovery email." }), " Your profile link is the only way back in. Copy it before you go.")),
      el("div", { class: "backup-row" }, copyLink, yes, cancel), linkRow, msg);
    sec.addEventListener("keydown", function (e) { if (e.key === "Escape") { e.stopPropagation(); cancel.click(); } });
    return sec;
  }

  // ---- No profile: "Delete what's on this device", with a back-up-first step (Max, Dec 2026). There's no Sign out
  // without a profile, because there's nothing to sign out of. ----
  var delOpen = false;
  function deleteLocalSection() {
    var msg = el("p", { class: "form-status", role: "status" });
    var tell = function (t, bad) { msg.textContent = t; msg.classList.toggle("bad", !!bad); };
    var sec = el("section", { class: "me-remove me-delete-local", id: "remove", "aria-labelledby": "me-remove-title" },
      el("h2", { id: "me-remove-title", tabindex: "-1", text: "Delete what's on this device" }),
      el("p", { text: "You don't have a profile, so there's nothing to sign out of. This deletes everything AmbleBee keeps in this browser." }));
    var ask = el("button", { type: "button", class: "btn small btn-out me-delete-open", text: "Delete what's on this device", onclick: function () {
      delOpen = true; ask.hidden = true; steps.hidden = false; steps.querySelector("h3").focus();
    } });
    var ok = el("input", { type: "checkbox", id: "me-delete-ok" });
    var codeBox = backupCodeBox("me-delete-code");
    var steps = el("div", { class: "me-delete-steps", hidden: !delOpen },
      forgetList(true),
      el("p", { class: "hint", text: "Votes, feedback and forms you've already sent stay with AmbleBee and still count for your friends. Anything that was never sent is gone for good." }),
      el("div", { class: "me-step" }, el("span", { class: "me-step-n", "aria-hidden": "true", text: "1" }), el("div", {},
        el("h3", { tabindex: "-1", text: "Back up first" }),
        el("p", { text: "A backup brings it all back on any device. Nothing is sent anywhere." }),
        el("div", { class: "backup-row" }, downloadBackupButton(tell), copyBackupButton(codeBox, tell)), codeBox)),
      el("div", { class: "me-step" }, el("span", { class: "me-step-n", "aria-hidden": "true", text: "2" }), el("div", {},
        el("h3", { text: "Then delete" }),
        el("p", { text: "This can't be undone." }),
        el("label", { class: "check me-delete-check", for: "me-delete-ok" }, ok, " I have a backup, or I don't need one"),
        el("div", { class: "backup-row" },
          el("button", { type: "button", class: "btn small btn-out me-delete-yes", text: "Delete everything on this device", onclick: function () {
            if (!ok.checked) { tell("Tick the box first, once you have a backup or know you don't need one.", true); ok.focus(); return; }
            delOpen = false; D.clearDevice(); draw();
            say("Everything AmbleBee kept on this device is deleted.");
            refocus("me-profile-title");
          } }),
          el("button", { type: "button", class: "linkish me-delete-cancel", text: "Cancel", onclick: function () {
            delOpen = false; steps.hidden = true; ask.hidden = false; ask.focus();
          } })))),
      msg);
    sec.append(ask, steps);
    if (delOpen) ask.hidden = true;
    return sec;
  }

  function stampsSection() {
    var set = D.settings();
    var sec = el("section", { class: "me-stamps", id: "for-stamps", "aria-labelledby": "me-stamps-title" },
      el("h2", { id: "me-stamps-title", text: "For your stamps" }));

    // home state, for Home Sweet Home
    var state = el("select", { id: "me-home", onchange: function () {
      var before = stampsNow();
      D.setSettings({ home_state: state.value }); say((state.value ? "Home state saved." : "Home state cleared.") + stampNews(before)); refocus("me-home");
    } }, el("option", { value: "", text: "Not set" }));
    Object.keys(ST.states).forEach(function (id) { state.append(el("option", { value: id, text: ST.states[id], selected: set.home_state === id })); });

    // anniversary, for Our Anniversary: just the month and day
    var parts = (set.anniversary || "").split("-");
    var month = el("select", { id: "me-ann-month", "aria-label": "Anniversary month" }, el("option", { value: "", text: "Month" }));
    FULL_MONTHS.forEach(function (m, i) { var v = ("0" + (i + 1)).slice(-2); month.append(el("option", { value: v, text: m, selected: parts[0] === v })); });
    var day = el("select", { id: "me-ann-day", "aria-label": "Anniversary day" }, el("option", { value: "", text: "Day" }));
    for (var d = 1; d <= 31; d++) { var v = ("0" + d).slice(-2); day.append(el("option", { value: v, text: String(d), selected: parts[1] === v })); }
    function saveAnn(which) {
      if (!month.value || !day.value) {
        if (!month.value && !day.value && set.anniversary) { D.setSettings({ anniversary: null }); say("Anniversary cleared."); refocus(which); }
        return;
      }
      var dd = Math.min(+day.value, DAYS_IN[+month.value - 1]), before = stampsNow();
      D.setSettings({ anniversary: month.value + "-" + ("0" + dd).slice(-2) });
      say("Anniversary saved." + stampNews(before)); refocus(which);
    }
    month.addEventListener("change", function () { saveAnn("me-ann-month"); });
    day.addEventListener("change", function () { saveAnn("me-ann-day"); });

    sec.append(el("p", { class: "hint", text: "Two stamps use these: one for missions close to home, one for a date on your anniversary. Both are optional." }),
      el("div", { class: "me-settings" },
      el("div", { class: "done-field" }, el("label", { for: "me-home" }, "Home state ", el("span", { class: "opt", text: "(optional)" })), state),
      el("fieldset", { class: "done-field me-ann" }, el("legend", {}, "Your anniversary ", el("span", { class: "opt", text: "(optional)" })),
        el("p", { class: "hint me-ann-hint", text: "The day you got together, for the Our Anniversary stamp. Only the month and day are kept." }),
        el("div", { class: "me-ann-row" }, month, day))));
    return sec;
  }
  // ---- Remove account: asks once more before anything goes ----
  function removeSection() {
    var sec = el("section", { class: "me-remove", id: "remove", "aria-labelledby": "me-remove-title" },
      el("h2", { id: "me-remove-title", text: "Remove account" }),
      el("p", {}, P && P.has() ? "Removes your profile from our server and everything on this device: your missions, notes, stamps, Not for us list and settings. Your profile link stops working. It can't be undone, so keep a copy first if you might want it back."
        : "Removes everything on this device: your missions, notes, stamps, Not for us list and settings. It can't be undone, so keep a copy first if you might want it back."));
    var ask = el("button", { type: "button", class: "btn small me-remove-btn", text: "Remove account", onclick: function () {
      ask.hidden = true; sure.hidden = false; sure.querySelector(".me-remove-cancel").focus();
    } });
    var sure = el("div", { class: "me-remove-sure", role: "group", "aria-label": "Are you sure?", hidden: true },
      el("p", {}, el("b", { text: "Are you sure?" }), " Everything listed above goes, and your stamps with it."),
      el("div", { class: "backup-row" },
        el("button", { type: "button", class: "btn small me-remove-yes", text: "Yes, remove account", onclick: function () {
          var yes = this;
          yes.disabled = true;
          (P ? P.remove() : Promise.resolve()).then(function () {
            D.clearDevice(); say(P && P.has() === false ? "Your account was removed." : "Your account was removed from this device.");
            var h = document.getElementById("me-profile-title") || document.getElementById("me-stamps-title"); if (h) { h.tabIndex = -1; h.focus(); }
          }, function (ex) { yes.disabled = false; say(ex.message, true); });
        } }),
        el("button", { type: "button", class: "btn small me-remove-cancel", text: "Cancel", onclick: function () {
          sure.hidden = true; ask.hidden = false; ask.focus();
        } })));
    sec.append(ask, sure);
    return sec;
  }
  // ---- Settings: the profile ----
  function profileSection() {
    var st = P.state();
    var sec = el("section", { class: "me-profile", id: "profile", "aria-labelledby": "me-profile-title" },
      el("h2", { id: "me-profile-title", text: "Your profile" }));
    var busy = function (b, text) { b.disabled = true; b.dataset.was = b.textContent; b.textContent = text; };
    var free = function (b) { b.disabled = false; if (b.dataset.was) b.textContent = b.dataset.was; };
    // signing out wipes this device's copy: if changes haven't reached the profile yet, say so, and only the next
    // press signs out anyway (outUnsent lives outside this view, since a sync redraws it)
    var signOutHere = function (b, after) {
      busy(b, "Signing out…");
      P.signOut(outUnsent).then(function (ok) {
        if (ok) { outUnsent = false; after(); return; }
        outUnsent = true;
        draw(); refocus(b.id);
        say("Some changes on this device haven't reached your profile yet, because we couldn't send them just now. " +
            "Signing out would lose them. Try again once you're back online, or sign out anyway.", true);
      });
    };
    if (st.pinNeeded) {
      sec.append(el("p", {}, "This profile has a PIN. Enter it once to open the profile on this device."),
        pinOpenForm(function () { say("Your profile is open on this device."); draw(); refocus("me-profile-title"); }),
        lostForm(busy, free, "Forgot your PIN? Type your recovery email for a new link"),
        el("p", {}, el("button", { type: "button", class: "linkish", id: "me-not-mine", text: outUnsent ? OUT_ANYWAY : "Not my profile? Sign out of this device", onclick: function () {
          signOutHere(this, function () { draw(); refocus("me-profile-title"); }); } })));
      return sec;
    }
    if (st.has && st.locked) {
      var uIn = el("input", { id: "me-unlock", type: "email", autocomplete: "email", placeholder: "you@example.com" });
      var uBtn = el("button", { type: "submit", class: "btn small", text: "Unlock my notes" });
      var uForm = el("form", { class: "me-unlock-form" },
        el("label", { for: "me-unlock", text: "Your notes are locked. Type your recovery email to unlock them" }),
        el("div", { class: "backup-row" }, uIn, uBtn),
        el("p", { class: "hint", text: "Your notes are locked with your profile link, and you have a new link now. Your recovery email opens them once, then they're locked with the new link. Everything else in your profile is already here." }));
      uForm.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!uIn.value.trim()) { uIn.focus(); return; }
        busy(uBtn, "Unlocking…");
        P.unlock(uIn.value.trim()).then(function () { say("Your notes are unlocked."); draw(); refocus("me-profile-title"); },
          function (ex) { free(uBtn); say(ex.message, true); uIn.focus(); });
      });
      sec.append(uForm);
    }
    if (st.has) {
      sec.append(el("p", {}, "Your missions, stamps and settings are saved to your profile, so clearing this browser won't lose them. Your notes are locked with your link before they leave this device, so we only store scrambled text."));
      var shown = el("div", { class: "me-link", hidden: true });
      var show = el("button", { type: "button", class: "btn small me-show-link", text: "Show my profile link and QR code", onclick: function () {
        var qr = null;
        try { qr = window.AmbleQR ? window.AmbleQR.svg(P.link(), { label: "QR code for your profile link" }) : null; } catch (e) { qr = null; }
        shown.replaceChildren(
          qr ? el("div", { class: "me-qr" }, qr, el("div", {},
            el("p", {}, el("b", { text: "On your phone? Scan this with its camera." })),
            el("p", { class: "hint", text: "Your profile opens there and stays signed in on that phone, so your missions and stamps follow you. Anyone who scans it can open your profile, so don't share a photo of it." }))) : "",   // replaceChildren prints a null as "null"
          el("p", { class: "hint", text: "Or open this link on another phone or computer. Anyone with it can open your profile, so keep it to yourself." }),
          copy("me-link", P.link(), "Your profile link"),
          el("p", { class: "hint" }, "Recovery code: ", el("code", { class: "recovery-code", text: P.key() })));
        shown.hidden = false; show.hidden = true; shown.querySelector("input").focus();
      } });
      sec.append(show, shown);

      // recovery email (changing it needs the notes key, so not while the notes are locked)
      var mail = el("div", { class: "me-email", hidden: st.locked });
      var input = el("input", { id: "me-email", type: "email", autocomplete: "email", maxlength: "200", placeholder: "you@example.com" });
      var addBtn = el("button", { type: "submit", class: "btn small", text: st.email ? "Change recovery email" : "Add recovery email" });
      var form = el("form", { class: "me-email-form" },
        el("label", { for: "me-email" }, st.email ? "A recovery email is set" + (masked() ? ": " + masked() : "") + ". Use a different one:" : "Recovery email ",
          st.email ? null : el("span", { class: "opt", text: "(optional)" })),
        el("div", { class: "backup-row" }, input, addBtn));
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!input.value.trim()) { input.focus(); return; }
        busy(addBtn, "Sending…");
        P.setEmail(input.value.trim()).then(function () { say("Saved. We've emailed your profile link and recovery code there."); draw(); refocus("me-profile-title"); },
          function (ex) { free(addBtn); say(ex.message, true); input.focus(); });
      });
      mail.append(form, el("p", { class: "hint", text: "If you lose your link, we can email a new one there. We send your link there once, then keep only a scrambled fingerprint of the address, never the address itself. We'll never email you for anything else. This browser also remembers it to fill in the contact, report and suggestion forms for you." }));
      if (st.email) {
        var rm = el("button", { type: "button", class: "linkish", text: "Remove the recovery email", onclick: function () {
          busy(rm, "Removing…");
          P.setEmail("").then(function () { say("Recovery email removed."); draw(); refocus("me-profile-title"); }, function (ex) { free(rm); say(ex.message, true); });
        } });
        mail.append(rm);
      }
      sec.append(mail);

      var outBox = el("div", { class: "me-out" });
      var out = el("button", { type: "button", class: "btn small me-sign-out", id: "me-sign-out", text: "Sign out of this device", onclick: function () {
        outOpen = true; showOut(true);
      } });
      var showOut = function (focus) {
        outBox.replaceChildren(outConfirm(function () { showOut(); refocus("me-sign-out"); },
          function () { say("Signed out. Your profile is still there; open your link to come back."); draw(); refocus("me-profile-title"); }));
        if (!outOpen) outBox.replaceChildren(out, el("p", { class: "hint", text: "Your profile stays on our server. Save your link first: it's how you open it again." }));
        else if (focus) outBox.querySelector("#me-out-title").focus();
      };
      showOut();
      sec.append(outBox);
      return sec;
    }

    if (st.gone) sec.append(el("p", { class: "form-status bad", text: "This device's profile link has stopped working, usually because a new link was emailed. Open the newest link from your email, or start a new profile. Your missions are still on this device." }));
    else sec.append(el("p", {}, "Your missions are only in this browser. A free profile keeps them safe on our server, so clearing your browser or a new phone won't lose them. No name or password."));
    sec.append(el("p", {}, el("button", { type: "button", class: "btn primary me-start", text: "Start a free profile", onclick: function () { P.offer(false); } })));

    // already have one: paste the link or code, or get a new link by email
    sec.append(openForm("me-open", "Already have a profile? Paste its link or recovery code", "Your profile link or recovery code", "Open it here", say),
      lostForm(busy, free));
    return sec;
  }

  // paste a profile link or recovery code (Settings, and the full page on /me/ without a profile)
  function openForm(id, label, placeholder, btnText, tell) {
    var code = el("input", { id: id, type: "text", autocomplete: "off", spellcheck: "false", placeholder: placeholder });
    var form = el("form", { class: "me-open-form" },
      el("label", { for: id, text: label }),
      el("div", { class: "backup-row" }, code, el("button", { type: "submit", class: "btn small", text: btnText })));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var m = /([A-Za-z0-9_-]{22})\s*$/.exec(code.value.trim());
      if (!m) { tell("That doesn't look like a profile link or recovery code. Check you copied all of it.", true); code.focus(); return; }
      tell("Opening your profile…");
      P.open(m[1]).then(function (s2) {
        // changes here haven't reached the current profile yet: switching would lose them, so ask first
        return s2 && s2.unsent && window.confirm(s2.error + " Switch anyway?") ? P.open(m[1], true) : s2;
      }).then(function (s2) {
        var bad = s2 && (s2.gone || s2.error);
        if (s2 && s2.gone) tell("That link has stopped working. If you asked for a new one, use the link in your newest email.", true);
        else if (s2 && s2.error) tell(s2.error, true);
        if (!bad) say("Your profile is open on this device.");
        draw(); profileBar(); refocus(VIEW === "settings" ? "me-profile-title" : bad ? id : "me-book-title");
      });
    });
    return form;
  }

  function lostForm(busy, free, label, tell) {
    tell = tell || say;
    var startedAt = Date.now();
    var lostIn = el("input", { id: "me-lost", type: "email", autocomplete: "email", placeholder: "you@example.com" });
    var lostBtn = el("button", { type: "submit", class: "btn small", text: "Email me a new link" });
    var form = el("form", { class: "me-lost-form", id: "lost" },
      el("label", { for: "me-lost", text: label || "Lost your link? Type your recovery email" }),
      el("div", { class: "backup-row" }, lostIn, lostBtn),
      el("p", { class: "hint", text: "If a profile has that recovery email, we'll email it a new link. Once you open it, the old link stops working." }));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      busy(lostBtn, "Sending…");
      P.lost(lostIn.value.trim(), startedAt).then(function () {
        free(lostBtn); lostIn.value = "";
        tell("If a profile has that recovery email, a new link is on its way. Check your spam folder too.");
      }, function (ex) { free(lostBtn); tell(ex.message, true); lostIn.focus(); });
    });
    return form;
  }

  // ---- the PIN (docs/systems/profiles.md) ----
  var EASY = ["0000", "1111", "2222", "3333", "4444", "5555", "6666", "7777", "8888", "9999", "1234", "4321", "1212", "2580", "0123",
              "000000", "111111", "123456", "654321", "123123", "121212", "112233", "999999", "12345", "54321", "11111", "00000"];
  function pinInput(id, label) {
    return [el("label", { for: id, text: label }),
      el("input", { id: id, type: "password", inputmode: "numeric", pattern: "[0-9]*", autocomplete: id === "me-pin-open" ? "one-time-code" : "off",
                    maxlength: "6", class: "pin-input" })];
  }
  // a new device: "Enter your PIN to open this profile on this device"
  function pinOpenForm(onDone) {
    var parts = pinInput("me-pin-open", "Enter your PIN to open this profile on this device");
    var btn = el("button", { type: "submit", class: "btn small", text: "Open my profile" });
    var err = el("p", { class: "form-status bad pin-error", role: "alert" });
    var form = el("form", { class: "me-pin-open" }, parts[0], el("div", { class: "backup-row" }, parts[1], btn), err,
      el("p", { class: "hint" }, el("a", { href: "/me/settings/#lost", text: "Forgot your PIN?" }),
        " Ask for a new link with your recovery email: it opens without the PIN, and you can set a new one."));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = parts[1].value.trim();
      if (!/^\d{4,6}$/.test(v)) { err.textContent = "Your PIN is 4 to 6 digits."; parts[1].focus(); return; }
      btn.disabled = true; err.textContent = "";
      P.unlockPin(v).then(function () { btn.disabled = false; if (onDone) onDone(); }, function (ex) {
        btn.disabled = false; err.textContent = ex.message; parts[1].value = ""; parts[1].focus();
      });
    });
    return form;
  }

  // Mission feedback sent while signed in is linked to the profile, so it can be deleted any time (docs/systems/profiles.md)
  function feedbackSection() {
    var n = P.state().feedback || 0;
    var msg = el("p", { class: "form-status", role: "status" });
    var sec = el("section", { class: "me-feedback", id: "feedback", "aria-labelledby": "me-feedback-title" },
      el("h2", { id: "me-feedback-title", text: "Your feedback" }),
      el("p", { class: "hint", text: n ? "You've sent AmbleBee " + n + (n === 1 ? " piece" : " pieces") + " of feedback on missions while signed in. You can delete it any time. Feedback sent without a profile can't be tied back to you, so it stays." :
        "Feedback you send AmbleBee on a mission while signed in shows up here, and you can delete it any time. Your personal notes are separate and never sent." }));
    if (n) {
      var btn = el("button", { type: "button", class: "btn small me-feedback-delete", text: "Delete my feedback", onclick: function () {
        btn.disabled = true;
        P.deleteFeedback().then(function (k) { msg.textContent = k === 1 ? "Deleted 1 piece of feedback." : "Deleted " + k + " pieces of feedback."; btn.hidden = true; },
          function () { btn.disabled = false; msg.textContent = "That didn't work. Try again in a bit."; });
      } });
      sec.append(el("div", { class: "backup-row" }, btn), msg);
    }
    return sec;
  }
  function securitySection() {
    var st = P.state();
    var sec = el("section", { class: "me-security", id: "security", "aria-labelledby": "me-security-title" },
      el("h2", { id: "me-security-title", text: "Security" }),
      el("p", { class: "hint", text: "A PIN adds a check when your profile is opened on a new device. It doesn't lock this device, and devices that are already signed in won't ask." }));
    var box = el("div", { class: "me-pin" });
    var err = el("p", { class: "form-status bad", role: "alert" });
    function setForm(change) {
      var cur = change ? pinInput("me-pin-current", "Your current PIN") : null;
      var one = pinInput("me-pin-new", change ? "New PIN (4 to 6 digits)" : "Add a PIN (4 to 6 digits)");
      var two = pinInput("me-pin-again", "Type it again");
      var four = el("p", { class: "hint pin-four", hidden: true }, el("b", { text: "6 digits is safer." }), " A 4-digit PIN is easier to guess.");
      one[1].addEventListener("input", function () { four.hidden = one[1].value.length !== 4; });
      var sure = el("input", { type: "checkbox", id: "me-pin-understand" });
      var caution = st.email ? null : el("div", { class: "caution" },
        el("p", {}, el("b", { text: "If you forget your PIN and lose access on this device, there's no way to get your profile back without a recovery email." })),
        el("label", { class: "check", for: "me-pin-understand" }, sure, " I understand"));
      var save = el("button", { type: "submit", class: "btn small", text: change ? "Change PIN" : "Save PIN" });
      var form = el("form", { class: "me-pin-form" },
        el("p", { class: "hint", text: "We'll ask for it when your profile is opened on a new device." }),
        cur ? el("div", { class: "done-field" }, cur[0], cur[1]) : null,
        el("div", { class: "done-field" }, one[0], one[1], four), el("div", { class: "done-field" }, two[0], two[1]), caution, err, save);
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var a = one[1].value.trim(), b = two[1].value.trim();
        err.textContent = "";
        if (!/^\d{4,6}$/.test(a)) { err.textContent = "Use 4 to 6 digits."; one[1].focus(); return; }
        if (EASY.indexOf(a) >= 0) { err.textContent = "That one's too easy to guess."; one[1].focus(); return; }
        if (a !== b) { err.textContent = "The two PINs don't match."; two[1].focus(); return; }
        if (caution && !sure.checked) { err.textContent = "Tick \"I understand\" first, or add a recovery email."; sure.focus(); return; }
        save.disabled = true;
        P.setPin(a, cur ? cur[1].value.trim() : "").then(function () {
          say(change ? "PIN changed." : "PIN added. This device won't ask for it."); draw(); refocus("me-security-title");
        }, function (ex) { save.disabled = false; err.textContent = ex.message; (cur ? cur[1] : one[1]).focus(); });
      });
      box.replaceChildren(form);
      (cur ? cur[1] : one[1]).focus();
    }
    function removeForm() {
      var cur = pinInput("me-pin-current", "Your current PIN");
      var go = el("button", { type: "submit", class: "btn small", text: "Remove PIN" });
      var form = el("form", { class: "me-pin-form" }, el("div", { class: "done-field" }, cur[0], cur[1]), err, go);
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        go.disabled = true;
        P.setPin("", cur[1].value.trim()).then(function () { say("PIN removed."); draw(); refocus("me-security-title"); },
          function (ex) { go.disabled = false; err.textContent = ex.message; cur[1].focus(); });
      });
      box.replaceChildren(form);
      cur[1].focus();
    }
    if (st.pin) {
      box.append(el("p", {}, el("b", { text: "A PIN is set." })),
        el("div", { class: "backup-row" },
          el("button", { type: "button", class: "btn small me-pin-change", text: "Change PIN", onclick: function () { setForm(true); } }),
          el("button", { type: "button", class: "linkish me-pin-remove", text: "Remove PIN", onclick: removeForm })));
    } else {
      box.append(el("button", { type: "button", class: "btn small me-pin-add", text: "Add a PIN", onclick: function () { setForm(false); } }));
    }
    // your devices
    var devs = el("div", { class: "me-devices" });
    function list(items) {
      var fmt = function (iso) { return pretty(iso); };
      devs.replaceChildren(el("h3", { text: "Your devices" }),
        el("ul", { class: "device-list" }, items.map(function (d) {
          return el("li", {}, el("b", { text: d.label }), " · last seen " + fmt(d.last_seen), d.this ? el("span", { class: "chip", text: "This device" }) : null);
        })),
        items.length > 1 ? el("button", { type: "button", class: "btn small me-signout-others", text: "Sign out other devices", onclick: function (e) {
          e.target.disabled = true;
          P.signOutDevices("others").then(function (left) { list(left); say("Your other devices are signed out." + (P.state().pin ? " They'll need your PIN to open your profile again." : "")); },
            function (ex) { e.target.disabled = false; say(ex.message, true); });
        } }) : el("p", { class: "hint", text: "Only this device is signed in." }),
        el("p", { class: "hint", text: "Think your link got out? Add a PIN, then sign out your other devices." }));
    }
    var load = el("button", { type: "button", class: "btn small me-devices-show", text: "Show your devices", onclick: function () {
      load.disabled = true;
      P.devices().then(list, function (ex) { load.disabled = false; say(ex.message, true); });
    } });
    devs.append(load);
    sec.append(box, devs);
    return sec;
  }

  function nameSection() {
    var input = el("input", { id: "me-name", type: "text", maxlength: "30", autocomplete: "nickname", value: P.displayName() });
    var form = el("form", { class: "me-name-form" },
      el("label", { for: "me-name" }, "Display name ", el("span", { class: "opt", text: "(optional)" })),
      el("div", { class: "backup-row" }, input, el("button", { type: "submit", class: "btn small", text: "Save" })),
      el("p", { class: "hint", text: "A first name or nickname. Fills in your name when you vote with friends. Only shows on votes." }));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = P.setDisplayName(input.value);
      input.value = v;
      say(v ? "Display name saved." : "Display name cleared.");
    });
    return el("section", { class: "me-name", "aria-label": "Display name" }, form);
  }
  // the recovery email as this browser remembers it (site/js/profile.js), partly hidden, first and last letters showing: m•••••l@e•••••e.com.
  // Another device opened from the link doesn't have it: the server only keeps a fingerprint.
  function masked() {
    var e = "";
    try { e = localStorage.getItem("amble.email") || ""; } catch (x) { return ""; }
    var at = e.lastIndexOf("@");
    if (at < 1) return "";
    var name = e.slice(0, at), host = e.slice(at + 1), dot = host.lastIndexOf(".");
    var dom = dot > 0 ? host.slice(0, dot) : host, tld = dot > 0 ? host.slice(dot) : "";
    var hide = function (w, keepEnd) {
      if (w.length <= 2) return w.charAt(0) + "•";
      return w.charAt(0) + "•".repeat(Math.min(w.length - (keepEnd ? 2 : 1), 6)) + (keepEnd ? w.charAt(w.length - 1) : "");
    };
    return hide(name, true) + "@" + hide(dom, true) + tld;
  }
  function copy(id, value, label) {
    var box = el("input", { id: id, class: "link-box", type: "text", readonly: true, value: value, "aria-label": label });
    return el("div", { class: "copy-row" }, box, el("button", { type: "button", class: "btn small", text: "Copy", onclick: function () {
      box.select();
      (navigator.clipboard ? navigator.clipboard.writeText(value) : Promise.reject()).then(function () { say("Copied."); }, function () { say("Select it and copy."); });
    } }));
  }

  // ---- the profile line at the top of /me/ ----
  // No profile, but something saved here: a one-line nudge (Start a free profile, Keep using local, a "?").
  // "Keep using local" remembers the stamps held then; the nudge comes back only once a new stamp is earned.
  var LOCAL_OK = "amble.local", LOCAL_NUDGE = "amble.nudge.local";
  function savedHere() {
    return D.list().length > 0 || (D.plans ? D.plans().length > 0 : false) || Array.from(D.hidden()).length > 0 || listOf("amble.votes").length > 0;
  }
  function nudgeOff() {
    var was = stored(LOCAL_NUDGE);
    if (was == null) return false;
    try { was = JSON.parse(was) || []; } catch (e) { was = []; }
    return !(ST ? ST.held() : []).some(function (k) { return was.indexOf(k) < 0; });
  }
  // a "?" toggletip: opens on hover, on focus, or on a tap or click (which keeps it open); Escape or a tap outside closes it
  var tipN = 0;
  function toggletip(label, text) {
    var id = "me-tip-" + (++tipN), pinned = false;
    var bubble = el("span", { class: "toggletip-bubble", id: id, hidden: true, text: text });
    var b = el("button", { type: "button", class: "toggletip", "aria-label": label, "aria-expanded": "false", "aria-controls": id,
                           "aria-describedby": id, text: "?" });
    var wrap = el("span", { class: "toggletip-wrap" }, b, bubble);
    function set(on) { bubble.hidden = !on; b.setAttribute("aria-expanded", String(on)); if (!on) pinned = false; }
    b.addEventListener("click", function () { if (bubble.hidden) { pinned = true; set(true); } else if (pinned) set(false); else pinned = true; });
    b.addEventListener("focus", function () { set(true); });
    b.addEventListener("blur", function () { if (!pinned) set(false); });
    wrap.addEventListener("pointerenter", function (e) { if (e.pointerType === "mouse") set(true); });
    wrap.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse" && !pinned && document.activeElement !== b) set(false); });
    wrap.addEventListener("keydown", function (e) { if (e.key === "Escape" && !bubble.hidden) { e.stopPropagation(); set(false); } });
    document.addEventListener("click", function (e) { if (!bubble.hidden && !wrap.contains(e.target)) set(false); });
    return wrap;
  }
  // "Try now" on a failed sync (WEB-33): no countdown, since the retry waits widen and are spread at random.
  // After a click the bar says "Saving…"; if that fails too, focus goes back to the new Try now button.
  var tryAgainFocus = false;
  function tryNow(btn) {
    btn.disabled = true; tryAgainFocus = true;
    P.sync(true);
  }
  function profileBar() {
    var bar = document.querySelector(".profile-bar");
    if (!bar || !P) return;
    var st = P.state();
    var ago = function (ms) {
      var m = Math.round((Date.now() - ms) / 60000);
      return m < 1 ? "just now" : m < 60 ? m + (m === 1 ? " minute ago" : " minutes ago") : "earlier today";
    };
    if (st.pinNeeded) {
      // already asking: leave it, so a sync that answers "PIN needed" again doesn't wipe what's typed or the error shown
      if (bar.querySelector(".me-pin-open")) return;
      bar.className = "profile-bar is-gone";
      bar.replaceChildren(el("p", {}, el("b", { text: "This profile has a PIN. " }), "Your missions show here once you've entered it."),
        pinOpenForm(function () { profileBar(); draw(); }));
    } else if (st.has && st.locked) {
      bar.className = "profile-bar is-gone";
      bar.replaceChildren(el("p", {}, el("b", { text: "Your notes are locked. " }),
        "You opened a new link, so your recovery email is needed once to unlock them."),
        el("a", { href: "/me/settings/#profile", text: "Unlock my notes" }));
    } else if (st.has) {
      // only claim "saved" once the profile has it (WEB-33): a failed sync says so plainly, and that nothing is lost
      var w = P.where ? P.where() : "profile";
      if (w === "device" && st.syncing) w = "saving";            // a retry or Try now on its way: say so, not the old error
      bar.className = "profile-bar " + (w === "device" ? "is-local" : "is-saved");
      // under maintenance (a site notice): Try now stays greyed out until the notice is gone, then the sync goes by itself
      var maint = U.notice && U.notice.blocking();
      bar.replaceChildren(el("p", {},
        w === "device" ? [el("b", { text: "Not synced yet" }), " · " + (maint ? "We're down for maintenance. Your missions are safe on this device, and they'll sync on their own once we're back." : st.error) + " ",
                          el("button", { type: "button", class: "linkish try-now", text: "Try now", disabled: maint,
                                         title: maint ? "Not until the maintenance notice is gone" : null, onclick: function () { tryNow(this); } })]
          : w === "saving" ? el("b", { text: "Saving to your profile…" })
          : [el("b", { text: "✓ Saved to your profile" }), st.last ? " · synced " + ago(st.last) : ""]),
        el("span", { class: "profile-bar-acts" },
          el("a", { href: "/me/settings/#profile", text: "Profile link and recovery" }),
          el("button", { type: "button", class: "linkish me-bar-out", "aria-expanded": String(outOpen), text: "Sign out", onclick: function () {
            outOpen = !outOpen; outSlot(true);
          } })));
      if (w !== "saving" && tryAgainFocus) {
        tryAgainFocus = false;
        var again = bar.querySelector(".try-now");
        if (again) again.focus();
      }
    } else if (st.gone) {
      bar.className = "profile-bar is-gone";
      bar.replaceChildren(el("p", {}, el("b", { text: "This profile's link has stopped working." }),
        " If you asked for a new link, open the one in your newest email. Your missions are still on this device."),
        el("a", { href: "/me/settings/#profile", text: "Fix it in Settings" }));
    } else if (!savedHere() || nudgeOff()) {
      bar.className = "profile-bar";
      bar.replaceChildren();                       // :empty hides it
    } else {
      bar.className = "profile-bar is-nudge";
      bar.replaceChildren(el("p", {}, el("b", { text: "Your missions are only on this device." }), " A free profile keeps them safe. ",
        toggletip("What does that mean?", "They live in this browser's storage. Clearing your browser data, private browsing or a new phone would lose them, unless you keep a backup (Settings, Keep a copy).")),
        el("div", { class: "backup-row" },
          el("button", { type: "button", class: "btn primary small me-nudge-start", text: "Start a free profile", onclick: function () { P.offer(false); } }),
          el("button", { type: "button", class: "btn small me-nudge-keep", text: "Keep using local", onclick: function () {
            keep(LOCAL_NUDGE, JSON.stringify(ST ? ST.held() : []));
            profileBar();
            say("Okay, your missions stay on this device. We'll ask again when you earn a new stamp.");
            refocus("me-book-title");
          } })));
    }
    if (!st.has || st.pinNeeded) outOpen = false;
    outSlot(false);
    layout();
  }

  // the Sign out confirm opens under the profile bar (outside it, since the bar redraws on every sync)
  function outSlot(focus) {
    var bar = document.querySelector(".profile-bar");
    if (!bar || VIEW !== "profile") return;
    var slot = document.querySelector(".me-out-slot");
    if (!slot) { slot = el("div", { class: "me-out-slot" }); bar.after(slot); }
    var btn = bar.querySelector(".me-bar-out");
    if (btn) btn.setAttribute("aria-expanded", String(outOpen));
    if (!outOpen) { if (slot.firstChild) { slot.replaceChildren(); if (focus && btn) btn.focus(); } return; }
    if (slot.firstChild && !focus) return;         // already open: a sync doesn't redraw it under the visitor's hands
    slot.replaceChildren(outConfirm(function () { outSlot(true); },
      function () { slot.replaceChildren(); draw(); profileBar(); welcomeSay("Signed out. Your profile is still there; open your link to come back."); }));
    if (focus) slot.querySelector("#me-out-title").focus();
  }

  // ---- no profile and nothing saved on this device: a full page to start, open or use this device (Max, Dec 2026) ----
  // "Use local for now" is remembered in this browser; after it, /me/ is the normal profile.
  var welcome = null, welcomeMsg = null;
  function welcomeNeeded() {
    if (!P || VIEW !== "profile") return false;
    var st = P.state();
    if (st.has || st.gone || st.pinNeeded || stored(LOCAL_OK) === "1") return false;
    if (/^#[A-Za-z0-9_-]{22}$/.test(location.hash)) return false;    // a profile link is opening (site/js/profile.js)
    return !savedHere();
  }
  function welcomeSay(t) {
    if (welcomeMsg && welcome && !welcome.hidden) { welcomeMsg.textContent = t; refocus("me-welcome-title"); }
    else { say(t); var h = document.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus(); } }
  }
  function layout() {
    var on = welcomeNeeded(), band = document.querySelector(".me-band");
    if (!band) return;
    var was = !!(welcome && !welcome.hidden);
    if (on && !welcome) {
      welcome = buildWelcome();
      band.prepend(welcome);
    }
    if (welcome) welcome.hidden = !on;
    document.body.classList.toggle("me-welcoming", on);
    if (was && !on) {                               // it went away (a profile opened or started): don't leave focus nowhere
      var a = document.activeElement;
      if (!a || a === document.body || welcome.contains(a)) { var h = document.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus(); } }
    }
  }
  function buildWelcome() {
    welcomeMsg = el("p", { class: "form-status", role: "status" });
    var busy = function (b, text) { b.disabled = true; b.dataset.was = b.textContent; b.textContent = text; };
    var free = function (b) { b.disabled = false; if (b.dataset.was) b.textContent = b.dataset.was; };
    var tell = function (t, bad) { welcomeMsg.textContent = t; welcomeMsg.classList.toggle("bad", !!bad); };
    var tick = function (t) { return el("li", {}, icon("check"), el("span", { text: t })); };
    var lost = lostForm(busy, free, "Your recovery email", tell);
    lost.hidden = true;
    var lostBtn = el("button", { type: "button", class: "linkish me-welcome-lost", "aria-expanded": "false", text: "Lost it? Email me a new link", onclick: function () {
      lost.hidden = !lost.hidden; lostBtn.setAttribute("aria-expanded", String(!lost.hidden)); if (!lost.hidden) lost.querySelector("input").focus();
    } });
    return el("section", { class: "me-welcome", "aria-labelledby": "me-welcome-title" },
      el("div", { class: "me-welcome-top" },
        el("h2", { id: "me-welcome-title", tabindex: "-1", text: "Keep your stamps, plans and notes" }),
        el("p", { text: "Mark missions done, earn stamps and plan your next date. Save them to a free profile, or just use this device." })),
      el("div", { class: "me-welcome-opt is-new" },
        el("p", { class: "me-welcome-tag", text: "New here" }),
        el("h3", { text: "Start a free profile" }),
        el("ul", { class: "me-ticks" }, tick("No name, no password"), tick("Open it on your other devices"), tick("Notes are locked before they leave")),
        el("button", { type: "button", class: "btn primary me-welcome-start", text: "Start a free profile", onclick: function () { P.offer(false); } })),
      el("div", { class: "me-welcome-opt is-have" },
        el("p", { class: "me-welcome-tag" }, icon("key"), " Sign in"),
        el("h3", { text: "Open my profile" }),
        openForm("me-welcome-open", "Profile link or recovery code", "Paste it here", "Open", tell),
        el("p", { class: "me-welcome-lostline" }, lostBtn), lost),
      el("div", { class: "me-welcome-opt is-local" },
        el("p", { class: "me-welcome-tag" }, icon("device"), " No profile"),
        el("h3", { text: "Use this device for now" }),
        el("p", { text: "Everything stays in this browser. You can start a profile later and it all moves in." }),
        el("button", { type: "button", class: "btn small me-welcome-local", text: "Use local for now", onclick: function () {
          keep(LOCAL_OK, "1"); layout(); refocus("me-book-title");
        } })),
      welcomeMsg);
  }

  function refocus(id) {
    var e = document.getElementById(id);
    if (!e) return;
    if (/^H[1-6]$/.test(e.tagName) && !e.hasAttribute("tabindex")) e.tabIndex = -1;   // a heading takes focus only when sent there
    e.focus();
  }

  draw();
  profileBar();
  window.addEventListener("amble:done", function () { draw(); if (VIEW === "profile") profileBar(); });   // a new stamp can bring the nudge back
  window.addEventListener("amble:notice", function () { profileBar(); });   // Try now greys out, or comes back
  window.addEventListener("amble:profile", function () {
    profileBar();
    // the Settings view redraws to show the new state, unless someone is typing there
    var a = document.activeElement;
    if (VIEW === "settings" && !(a && app.contains(a) && /INPUT|TEXTAREA/.test(a.tagName))) draw();
  });
  window.addEventListener("storage", function (e) { if (e.key === "amble.done") { draw(); if (VIEW === "profile") profileBar(); } });
})();
