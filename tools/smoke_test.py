"""Open the built site in a real browser and try the things people actually do.

    python tools/smoke_test.py              # tests _site/
    python tools/smoke_test.py other/folder

Needs Playwright (see README.md). Set SMOKE_ENGINE=firefox or webkit to test in that engine, or SMOKE_CHROME=1
to use an installed Google Chrome instead of Playwright's Chromium. Any failure, or any error in the browser
console, exits with an error, which stops the deploy.
"""
import functools
import http.server
import json
import secrets
import string
from datetime import datetime, timedelta, timezone
import re
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit
import os

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PHONE = {"width": 375, "height": 812}
DESKTOP = {"width": 1280, "height": 800}
TIMEOUT_MS = 8000


from serve import PagesHandler  # noqa: E402  tools/serve.py

class QuietHandler(PagesHandler):   # GitHub Pages' 404.html for unknown addresses, like tools/serve.py
    def log_message(self, *args):
        pass

    def do_GET(self):
        # The site notice (INT-29) as "nothing planned", whatever the built notice.json says: this build may be the very
        # one that carries a maintenance notice, and the tests still need the intake. The notice tests answer for it.
        if self.path.split("?", 1)[0] == "/notice.json":
            body = b'{"id": "test", "notice": null}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def serve(folder):
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


INTAKE = "https://amblebee-intake.tail58116.ts.net"   # API in site/js/intake.js; the tests stand in for it
# The Intake routes FakeIntake answers. Intake's CI checks each against its real public API (tests/fake_api_test.py
# there), so the fake can't drift onto a route or method the real one doesn't have. A route not listed fails the test.
FAKE_ROUTES = json.loads((Path(__file__).resolve().parent / "fake_intake_routes.json").read_text(encoding="utf-8"))["routes"]


def fake_route(method, path):
    """The listed (method, pattern) this request matches, or None. {name} is one part of the path, {name:int} a number."""
    for m, pattern in FAKE_ROUTES:
        rx = re.sub(r"\{\w+:int\}", r"[0-9]+", re.sub(r"\{\w+\}", r"[^/]+", pattern))
        if m == method and re.fullmatch(rx, path):
            return m, pattern
    return None


class FakeIntake:
    """Answers like AmbleBee Intake would, so the forms can be tested without the real server.
    mode: "up", "paused" (health says not accepting), "down" (no answer at all), "lost" (a form arrives but its answer
    doesn't come back), or "raw429"/"raw502" (something in front of the intake answers)."""

    def __init__(self):
        self.mode, self.posts, self.answered = "up", [], False
        self.unknown = []          # requests for a route FAKE_ROUTES doesn't list: the test fails, they're never "expected"
        self.hits = []             # what count.js sent to /hit
        self.kept = {}             # (path, request ID) kept -> what a repeat adds to "got it" (forms, feedback, replies; mode "lost")
        self.headers = []          # (path, request headers) for every POST: the forms carry the profile when signed in
        self.votes = {}
        self.feedback = []         # mission feedback, like amblebee-intake's app/feedback.py            # pub -> a vote, like amblebee-intake's app/polls.py (which has its own tests)
        self.profiles = {}   # key -> {"done": {rid: completion}, "removed": [], "prefs": None, "email": False}
        self.closed = False
        self.stamp_counts = {"profiles": None, "counts": None}
        self.thread = [{"who": "them", "at": "2026-11-12T16:00:00+00:00", "body": "Any plans for a Montana pack?"},
                       {"who": "us", "at": "2026-11-13T16:00:00+00:00", "body": "We'd love one! Any favorite spots?"}]

    # Field notes, like amblebee-intake's app/fieldnotes.py (which has its own tests): one pinned post, two more, a draft
    FN_PHOTO = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789c63b8b12c0a00043201d98fd8f44f0000000049454e44ae426082")   # a 1×1 honey-colored PNG
    FN_POSTS = [
        {"slug": "first-fall", "title": "Our first fall on the trail", "summary": "Where AmbleBee is now and what's next.",
         "topics": ["Site updates"], "pinned": True, "posted_at": "2026-11-20T18:00:00+00:00", "edited_at": "2026-11-21T18:00:00+00:00",
         "minutes": 6, "cover": {"url": "/fieldnotes/photo/aaa.png", "width": 1, "height": 1}, "draft": False,
         "blocks": [{"type": "p", "text": "Hello **there**, ~~don't~~ see [Safety](/safety/) and [evil](javascript:alert(1))."},
                    {"type": "h2", "text": "A ~~plain~~ heading"}]},
        {"slug": "rainy-day-dates", "title": "Five rainy-day dates that beat the couch", "summary": "Indoor ideas for wet weekends.",
         "topics": ["Dates", "Oregon"], "pinned": False, "posted_at": "2026-11-12T18:00:00+00:00", "edited_at": "2026-11-15T18:00:00+00:00",
         "minutes": 4, "cover": None, "draft": False, "number": 2,
         "header": {"backdrop": "/fieldnotes/photo/hhh.png", "shade": 0.5, "phone_x": 0.5},
         "blocks": [{"type": "p", "text": "The rain's back."}, {"type": "h2", "text": "1. The old theater"},
                    {"type": "photos", "photos": [{"url": "/fieldnotes/photo/bbb.png", "width": 1, "height": 1, "caption": "The marquee"},
                                                  {"url": "/fieldnotes/photo/ccc.png", "width": 1, "height": 1, "caption": ""},
                                                  {"url": "/fieldnotes/photo/ddd.png", "width": 1, "height": 1, "caption": "Row F"}]},
                    {"type": "quote", "text": "It's become our rainy Sunday."}, {"type": "list", "items": ["Popcorn", "A coin to flip"]},
                    {"type": "mission", "mission": "@@MISSION@@"}, {"type": "mission", "mission": "gone-mission"}]},
        {"slug": "camera-take-three", "title": "The camera, take three", "summary": "What broke and what worked.",
         "topics": ["Hive"], "pinned": False, "posted_at": "2026-10-28T18:00:00+00:00", "edited_at": "2026-10-28T18:00:00+00:00",
         "minutes": 3, "cover": None, "draft": False, "blocks": [{"type": "p", "text": "Take three."}]},
    ]
    FN_DRAFT = {"slug": "holiday-gifts", "title": "Holiday gift missions", "summary": "", "topics": [], "pinned": False,
                "posted_at": None, "edited_at": "2026-11-21T18:00:00+00:00", "minutes": 1, "cover": None, "draft": True,
                "blocks": [{"type": "photos", "photos": [{"url": "/fieldnotes/photo/eee.png", "width": 1, "height": 1, "caption": ""}]}]}

    FN_PAGE = 12

    def fieldnotes_api(self, path, url, route, cors, reply):
        from urllib.parse import parse_qs, urlsplit
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.fn_asks = getattr(self, "fn_asks", []) + [url]
        if path.startswith("/fieldnotes/photo/"):
            if path.endswith("eee.png") and q.get("preview") != "tok":
                return route.fulfill(status=404, headers=cors, body="Not found")
            return route.fulfill(status=200, headers={**cors, "content-type": "image/png"}, body=self.FN_PHOTO)
        if path == "/fieldnotes":
            posts = [p for p in self.FN_POSTS if (not q.get("q") or q["q"].lower() in json.dumps(p).lower())
                     and (not q.get("topic") or q["topic"] in p["topics"])]
            topics = sorted({t for p in self.FN_POSTS for t in p["topics"]}, key=str.lower)
            if q.get("order") == "old":
                posts = posts[::-1]
            # pages like the intake's: FN_PAGE posts for the grid, plus the pinned one above it on page 1
            page, size = int(q.get("page", 1)), self.FN_PAGE
            lead = 1 if q.get("order") != "old" and not q.get("q") and not q.get("topic") and posts and posts[0]["pinned"] else 0
            start = lead + (page - 1) * size
            shown = (posts[:lead] if page == 1 else []) + posts[start:start + size]
            return reply(200, {"ok": True, "posts": [{k: v for k, v in p.items() if k not in ("blocks", "draft")} for p in shown],
                               "total": len(posts), "more": start + size < len(posts), "topics": topics})
        slug = path.split("/")[2]
        post = next((p for p in self.FN_POSTS if p["slug"] == slug), None)
        if slug == self.FN_DRAFT["slug"] and q.get("preview") == "tok":
            post = self.FN_DRAFT
        if not post:
            return reply(404, {"ok": False, "error": "We couldn't find that post."})
        return reply(200, {"ok": True, "post": post})

    def handle(self, route):
        req = route.request
        path = req.url.split(INTAKE, 1)[1].split("?")[0]
        cors = {"access-control-allow-origin": "*", "access-control-allow-methods": "GET, POST",
                "access-control-allow-headers": "Content-Type, Authorization, X-Amble-Device, X-Amble-Voter", "content-type": "application/json"}
        if self.mode == "down":
            return route.abort()
        if req.method == "OPTIONS":
            return route.fulfill(status=200, headers=cors, body="")
        if not fake_route(req.method, path):   # the real Intake has no such route: the page asked for something that isn't there
            self.unknown.append(f"{req.method} {path}")
            return route.fulfill(status=404, headers=cors, body=json.dumps({"ok": False, "error": "not found"}))

        def reply(status, body):
            route.fulfill(status=status, headers=cors, body=json.dumps(body))
        if path == "/health":
            return reply(200, {"ok": True, "accepting": self.mode in ("up", "raw429", "raw502", "lost")})
        if self.mode in ("raw429", "raw502") and req.method == "POST":   # something in front of the intake answers, not the intake
            return route.fulfill(status=int(self.mode[3:]), headers={**cors, "content-type": "text/html"},
                                 body="<h1>Bad Gateway</h1><p>proxy 100.64.0.1</p>")
        if path == "/schema":
            return reply(200, {"ok": True, **SCHEMA})
        if path == "/stamps":   # the stamp book's "x% have this stamp" (None until enough profiles have stamps)
            return reply(200, {"ok": True, **self.stamp_counts})
        if path.startswith("/fieldnotes"):
            return self.fieldnotes_api(path, req.url, route, cors, reply)
        if path.startswith("/polls"):
            data = json.loads(req.post_data or "{}") if req.method == "POST" else {}
            return self.polls_api(path, req.method, data, req.headers, reply)
        if path == "/feedback" or (path.startswith("/feedback/") and path.endswith("/consent")):
            data = json.loads(req.post_data or "{}")
            auth = req.headers.get("authorization", "")
            key = auth[8:] if auth.startswith("Profile ") else ""
            if path == "/feedback":
                rid = data.get("request_id")
                if rid and (path, rid) in self.kept:   # like app/repeats.py (WEB-39): the first one's ref back
                    return reply(201, {"ok": True, "repeat": True, "linked": key in self.profiles, **self.kept[(path, rid)]})
                if len((data.get("text") or "").strip()) < 2:
                    return reply(400, {"ok": False, "error": "Please check the highlighted fields.", "errors": {"text": "Write a few words first."}})
                ref = "F" + secrets.token_hex(8)
                self.feedback.append({**data, "ref": ref, "consent": None, "profile": key if key in self.profiles else None})
                if rid:
                    self.kept[(path, rid)] = {"ref": ref}
                if self.mode == "lost":
                    return route.abort()
                return reply(201, {"ok": True, "ref": ref, "linked": key in self.profiles})
            ref = path.split("/")[2]
            for f in self.feedback:
                if f["ref"] == ref and isinstance(data.get("use"), bool):
                    f["consent"] = "yes" if data["use"] else "no"
                    return reply(200, {"ok": True})
            return reply(404, {"ok": False, "error": "We couldn't find that feedback."})
        if path == "/hit":   # like app/visits.py: nothing comes back
            self.hits.append(json.loads(req.post_data or "{}"))
            return route.fulfill(status=204, headers=cors, body="")
        if path.startswith("/messages"):
            data = json.loads(req.post_data or "{}") if req.method == "POST" else {}
            return self.messages(path, data, req.headers.get("authorization", ""), req.headers.get("x-amble-device"), reply, route.abort)
        if req.method == "POST":
            data = json.loads(req.post_data or "{}")
            self.posts.append((path, data))
            self.headers.append((path, dict(req.headers)))
            if path in ("/submit/idea", "/submit/mission", "/report", "/contact"):   # like app/repeats.py (WEB-35)
                rid = data.get("request_id")
                if rid and (path, rid) in self.kept:
                    return reply(201, {"ok": True, "repeat": True})
                if self.mode == "lost":          # it arrives and is kept, but the answer never gets back
                    self.kept[(path, rid)] = {}
                    return route.abort()
            if path.startswith("/status/") and path.endswith("/reply") and data.get("request_id"):   # WEB-39, the same
                if (path, data["request_id"]) in self.kept:
                    return reply(201, {"ok": True, "repeat": True})
                self.kept[(path, data["request_id"])] = {}
            if path.startswith("/profile"):
                return self.profile(path, data, req.headers.get("authorization", ""), reply, req.headers.get("x-amble-device"))
            if path == "/status/msg123/close":
                self.closed = True
                return reply(200, {"ok": True})
            if path == "/status/msg123/reply":
                self.closed = False
                self.thread.append({"who": "them", "at": "2026-11-14T16:00:00+00:00", "body": data.get("message", "")})
                return route.abort() if self.mode == "lost" else reply(201, {"ok": True})
            if path == "/status/ask123/reply":
                if not str(data.get("message", "")).strip():
                    return reply(400, {"ok": False, "error": "Please check your answer.", "errors": {"message": "Please fill in your answer."}})
                self.answered = True
                return reply(201, {"ok": True})
            if path == "/submit/mission":
                m = data.get("mission") or {}
                if not m.get("name") or not m.get("description"):
                    return reply(400, {"ok": False, "error": "Please check the highlighted fields.", "errors": {"name": "Give the mission a name."}})
                return reply(201, {"ok": True, "token": "tok123", "status_url": "https://amblebee.com/status/#tok123"})
            need = {"/submit/idea": ["title", "body"], "/report": ["body"], "/contact": ["name", "email", "subject", "message"]}.get(path)
            if need is None:
                return reply(404, {"ok": False})
            errors = {f: "Please fill this in." for f in need if not str(data.get(f, "")).strip()}
            if errors:
                return reply(400, {"ok": False, "error": "Please check the highlighted fields.", "errors": errors})
            if path == "/report" and not data.get("follow"):
                return reply(201, {"ok": True})
            if path == "/contact":
                return reply(201, {"ok": True, "token": "msg123", "status_url": "https://amblebee.com/status/#msg123"})
            return reply(201, {"ok": True, "token": "tok123", "status_url": "https://amblebee.com/status/#tok123"})
        if path == "/status/tok123":
            return reply(200, {"ok": True, "kind": "idea", "title": "Tide pools", "status": "in_review", "headline": "In review",
                               "text": "We're reading it now.", "closed": False, "created_at": "2026-11-12T16:00:00+00:00",
                               "steps": [{"status": s, "label": s} for s in ("received", "in_review", "working", "approved", "live")],
                               "history": [{"status": "received", "label": "Received", "at": "2026-11-12T16:00:00+00:00"},
                                           {"status": "in_review", "label": "In review", "at": "2026-11-14T18:00:00+00:00"}]})
        if path == "/status/msg123":
            mine = self.thread[-1]["who"] == "them"
            status, headline, text = (("received", "Received", "It's waiting to be read.") if mine else
                                      ("waiting", "We wrote back", "We replied and need a little more from you. See below."))
            if self.closed:
                status, headline, text = "done", "Closed", "You closed this conversation. Need anything else? Reply below and it opens again."
            return reply(200, {"ok": True, "kind": "contact", "title": "A Montana pack?", "closed": self.closed,
                               "status": status, "headline": headline, "text": text, "days": 30,
                               "created_at": "2026-11-12T16:00:00+00:00", "due": "2026-12-13T16:00:00+00:00" if status == "waiting" else None,
                               "steps": [{"status": s, "label": s} for s in ("received", "open", "done")], "history": [],
                               "thread": self.thread, "can_reply": True, "can_close": not self.closed})
        if path == "/status/ask123":
            waiting = not self.answered
            view = {"ok": True, "kind": "idea", "title": "Covered bridge loop", "closed": False, "created_at": "2026-11-12T16:00:00+00:00",
                    "status": "needs_info" if waiting else "working", "headline": "We have a question" if waiting else "Working on it",
                    "text": "We need a little more from you. See below." if waiting else "We're looking into it: checking the place and the details. It isn't approved yet.",
                    "steps": [{"status": s, "label": s} for s in ("received", "in_review", "working", "approved", "live")],
                    "history": [{"status": "received", "label": "Received", "at": "2026-11-12T16:00:00+00:00"}]}
            if waiting:
                view.update(question="Which bridge do you start at?", due="2026-12-12T16:00:00+00:00", step="working")
            return reply(200, view)
        return reply(404, {"ok": False, "error": "not found"})


    def _gate(self, auth, device, reply):
        """The profile for this key, or an answer already sent (gone, or PIN needed). Gives a device token when asked."""
        key = auth[8:] if auth.startswith("Profile ") else ""
        prof = self.profiles.get(key)
        if prof is None:
            reply(401, {"ok": False, "error": "We couldn't find that profile.", "gone": True})
            return None, None
        devices = prof.setdefault("devices", set())
        if prof.get("pin") and device not in devices:
            reply(403, {"ok": False, "error": "Enter your PIN to open this profile on this device.", "pin_needed": True})
            return None, None
        new = None
        if device is not None and device not in devices:
            new = "d" + secrets.token_hex(8)[:21]
            new = (new + "x" * 22)[:22]
            devices.add(new)
        return prof, new

    def vote_view(self, v, who):
        """What GET /polls/<pub> answers, for the person `who` (a profile key or a voter token)."""
        mine = who == v["creator"]
        b = v["ballots"].get(who)
        out = {k: v[k] for k in ("pub", "kind", "style", "name", "for_date", "status", "closes_at", "profiles_only", "names_public", "options")}
        out.update(now=datetime.now(timezone.utc).isoformat(), ended_at=v.get("ended_at"), started_by=v.get("started_by", ""), voters=len(v["ballots"]),
                   you={"voted": bool(b), "choice": b["choice"] if b else None, "name": b["name"] if b else None, "creator": mine,
                        "signed_in": who in self.profiles})
        out["names"] = ([{"id": i, "name": x["name"], "hidden": bool(x.get("hidden"))} for i, x in enumerate(v["ballots"].values()) if x["name"]] if mine
                        else [{"name": x["name"]} for x in v["ballots"].values() if x["name"] and not x.get("hidden")])
        if mine:
            out["hours"] = {"cap": 48, "free": 24}
        if v["status"] == "finished":
            out["result"], out["coin_flip"] = v["result"], False
        if v["kind"] == "official":
            out.update(profile_required=v.get("profile_required", False), allow_other=v.get("allow_other", False), opens_at=v.get("opens_at"))
            out.pop("names", None)
            if v["status"] == "finished":
                out["staff"] = v["staff"]
        return out

    def polls_api(self, path, method, data, headers, reply):
        auth = headers.get("authorization", "")
        key = auth[8:] if auth.startswith("Profile ") else ""
        who = key if key in self.profiles else headers.get("x-amble-voter", "")
        parts = path.strip("/").split("/")
        if path == "/polls" and method == "POST":
            if key not in self.profiles:
                return reply(403, {"ok": False, "error": "Start a free profile to make a vote.", "reason": "profile"})
            pub = ("V" + secrets.token_hex(8))[:16]
            self.votes[pub] = {"pub": pub, "kind": "friends", "style": data["style"], "name": data["name"], "for_date": data["for_date"],
                               "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=data["hours"])).isoformat(),
                               "profiles_only": bool(data.get("profiles_only")), "names_public": data.get("names_public", True),
                               "creator": key, "ballots": {}, "sent": data,
                               "options": [{"id": i + 1, "mission": m["id"], "slug": m["id"].split("/")[1], "name": m["name"], "place": m.get("place"),
                                            "season": ["any"]} for i, m in enumerate(data["missions"])]}
            return reply(201, {"ok": True, **self.vote_view(self.votes[pub], who)})
        if path == "/polls/official":
            off = [v for v in self.votes.values() if v["kind"] == "official"]
            item = lambda v: {"pub": v["pub"], "name": v["name"], "closes_at": v["closes_at"], "voters": len(v["ballots"]),
                              "profile_required": v.get("profile_required", False)}
            return reply(200, {"ok": True, "upcoming": [{**item(v), "opens_at": v["opens_at"]} for v in off if v["status"] == "open" and v.get("opens_at")],
                               "open": [item(v) for v in off if v["status"] == "open" and not v.get("opens_at")],
                               "reviewing": [item(v) for v in off if v["status"] == "closed"], "results": []})
        if path == "/polls/mine":
            return reply(200, {"ok": True, "votes": [self.vote_view(v, who) for v in self.votes.values() if v["creator"] == key],
                               "hours": {"cap": 48, "used": 0, "free": 48}})
        v = self.votes.get(parts[1]) if len(parts) > 1 else None
        if v is None:
            return reply(404, {"ok": False, "error": "This vote has been removed.", "removed": True})
        if len(parts) == 3 and parts[2] == "ballot":
            if v["kind"] == "official" and v.get("profile_required") and who not in self.profiles:
                return reply(403, {"ok": False, "error": "This poll needs a profile.", "reason": "profile"})
            if v["kind"] == "official" and who in self.profiles:
                self.profiles[who].setdefault("had_my_say", datetime.now().strftime("%Y-%m-%d"))
            v["ballots"][who] = {"choice": data.get("choice"), "name": data.get("name") or None, **({"other": data["other"]} if data.get("other") else {})}
        elif len(parts) == 5 and parts[2] == "names" and who == v["creator"]:
            list(v["ballots"].values())[int(parts[3])]["hidden"] = parts[4] == "hide"
        elif len(parts) == 3 and parts[2] == "finish" and who == v["creator"]:
            self.finish_vote(v)
        return reply(200, {"ok": True, **self.vote_view(v, who)})

    def finish_vote(self, v):
        counts = {o["id"]: 0 for o in v["options"]}
        for b in v["ballots"].values():
            counts[b["choice"][0]] += 1
        scores = sorted(({"option": k, "points": n, "first": n} for k, n in counts.items()), key=lambda x: -x["points"])
        for i, x in enumerate(scores):
            x["place"] = i + 1
        v.update(status="finished", ended_at=datetime.now(timezone.utc).isoformat(),
                 result={"scores": scores, "voters": len(v["ballots"]), "winner": scores[0]["option"] if v["ballots"] else None})

    def messages(self, path, data, auth, device, reply, abort=None):
        """GET /messages, GET /messages/<ref>, POST /messages/<ref>/reply, like amblebee-intake's app/messages.py
        (a reply's request ID like app/repeats.py, WEB-39)."""
        prof, _ = self._gate(auth, device, reply)
        if prof is None:
            return
        convos = prof.setdefault("messages", {})
        if path == "/messages":
            return reply(200, {"ok": True, "conversations": [{k: v for k, v in c.items() if k != "thread"} for c in convos.values()]})
        ref = path.split("/")[2]
        c = convos.get(ref)
        if c is None:
            return reply(404, {"ok": False, "error": "We couldn't find that conversation."})
        repeat = False
        if path.endswith("/reply"):
            rid = data.get("request_id")
            repeat = bool(rid) and (path, rid) in self.kept
            if not repeat:
                if c["closed"]:
                    return reply(400, {"ok": False, "error": "Please check your reply.", "errors": {"message": "This conversation is closed. Need more help? Start a new message."}})
                c["thread"].append({"who": "them", "at": datetime.now(timezone.utc).isoformat(), "body": data.get("message", "")})
                if rid:
                    self.kept[(path, rid)] = {}
                if self.mode == "lost" and abort:
                    return abort()
        c["unread"] = False
        view = {**c, "ok": True, "can_reply": not c["closed"], "headline": c["status"], "text": "", "kind": c["kind"]}
        if repeat:
            view["repeat"] = True
        return reply(201 if path.endswith("/reply") else 200, view)

    def profile(self, path, data, auth, reply, device=None):
        """Website profiles, like amblebee-intake's app/profiles.py (which has its own tests for the details)."""
        now = datetime.now(timezone.utc).isoformat()
        if path == "/profile":
            key = data.get("key", "")
            if len(key) != 22:
                return reply(400, {"ok": False, "errors": {"key": "bad"}})
            if "@" not in (data.get("email") or "@x.y") and data.get("email"):
                return reply(400, {"ok": False, "errors": {"email": "That email doesn't look right."}})
            self.profiles.setdefault(key, {"done": {}, "removed": [], "prefs": None, "email": bool(data.get("email")),
                                           "vault": {"wk": None, "we": None, "salt": None, **(data.get("vault") or {})}})
            return reply(201, {"ok": True, "created": True})
        if path == "/profile/lost":
            return reply(200, {"ok": True})
        key = auth[8:] if auth.startswith("Profile ") else ""
        if path == "/profile/unlock":
            prof = self.profiles.get(key)
            if prof is None:
                return reply(401, {"ok": False, "gone": True})
            if data.get("pin") != prof.get("pin"):
                return reply(403, {"ok": False, "error": "That's not the right PIN.", "wrong_pin": True})
            tok = ("u" + secrets.token_hex(12))[:22]
            prof.setdefault("devices", set()).add(tok)
            return reply(200, {"ok": True, "device": tok})
        prof, new_device = self._gate(auth, device, reply)
        if prof is None:
            return
        if path == "/profile/pin":
            if prof.get("pin") and data.get("current") != prof["pin"]:
                return reply(403, {"ok": False, "error": "That's not the right PIN.", "wrong_pin": True})
            prof["pin"] = data.get("pin") or None
            return reply(200, {"ok": True, "pin": bool(prof["pin"]), **({"device": new_device} if new_device else {})})
        if path == "/profile/feedback/delete":
            n = sum(1 for f in self.feedback if f["profile"] == key)
            self.feedback = [f for f in self.feedback if f["profile"] != key]
            return reply(200, {"ok": True, "deleted": n})
        if path == "/profile/devices":
            if data.get("sign_out") == "others":
                prof["devices"] = {device} & prof["devices"]
            if data.get("sign_out") == "this":
                prof["devices"].discard(device)
            return reply(200, {"ok": True, "devices": [{"id": i, "label": "Chrome on Linux", "first_seen": "2026-11-18T10:00:00+00:00",
                                                         "last_seen": "2026-11-18T10:00:00+00:00", "this": d == device}
                                                        for i, d in enumerate(sorted(prof["devices"]))]})
        if path == "/profile/remove":
            del self.profiles[key]
            return reply(200, {"ok": True})
        prof.setdefault("vault", {"wk": None, "we": None, "salt": None})
        if path == "/profile/email":
            prof["email"] = bool(data.get("email"))
            prof["vault"].update((data.get("vault") or {}) if prof["email"] else {"we": None, "salt": None})
            return reply(200, {"ok": True, "email": prof["email"]})
        if path == "/profile/vault":
            prof["vault"]["wk"] = (data.get("vault") or {}).get("wk")
            return reply(200, {"ok": True})
        if isinstance(data.get("stamps"), list):
            prof["stamps"] = data["stamps"]
        for rid in data.get("removed") or []:
            prof["done"].pop(rid, None)
            prof["removed"].append(rid)
        for c in data.get("done") or []:
            if c["rid"] not in prof["removed"]:
                old = prof["done"].get(c["rid"], {})
                prof["done"][c["rid"]] = {**c, "note": c.get("note", old.get("note", ""))}
        if data.get("prefs"):
            prof["prefs"] = data["prefs"]
        plans, gone = prof.setdefault("plans", {}), prof.setdefault("plans_removed", [])
        for pid in data.get("plans_removed") or []:
            plans.pop(pid, None)
            gone.append(pid)
        for x in data.get("plans") or []:
            if x["id"] not in gone:
                plans[x["id"]] = x
        return reply(200, {"ok": True, "now": now, "done": list(prof["done"].values()), "removed": prof["removed"],
                           "prefs": prof["prefs"], "email": prof["email"], "created_at": now, "vault": prof["vault"],
                           "plans": list(plans.values()), "plans_removed": gone, "pin": bool(prof.get("pin")),
                           "messages_unread": sum(1 for c in prof.get("messages", {}).values() if c["unread"]),
                           "had_my_say": prof.get("had_my_say"),
                           "gifts": prof.get("gifts") or {},
                           "feedback": sum(1 for f in self.feedback if f["profile"] == key),
                           **({"device": new_device} if new_device else {})})


SCHEMA = {   # a small stand-in for AmbleBee Intake's GET /schema
    "packs": [{"id": "oregon", "name": "Amble Oregon", "places": "required"}, {"id": "anywhere", "name": "Amble Anywhere", "places": "none"}],
    "allowed": {"mode": ["date", "adventure", "both"], "who": ["solo", "friends", "family", "kids"], "duration": ["short", "half-day", "all-day"],
                "effort": ["easy", "moderate", "hard"], "cost": ["free", "$", "$$", "$$$"], "setting": ["indoor", "outdoor", "either"],
                "season": ["spring", "summer", "fall", "winter"], "time_of_day": ["any", "morning", "daytime", "evening", "night"],
                "travel": ["home", "local", "drive", "day-trip"], "check_ahead": ["hours", "tickets"], "discounts": ["senior", "student"]},
    "labels": {"mode": {"date": "Date", "adventure": "Adventure", "both": "Date or adventure"}, "cost": {"$": "Under $20 for two"},
               "rent": {"on-site": "Rent it there", "nearby": "Rent it nearby", "no": "Bring your own"}},
    "gear": ["bikes", "headlamps", "life-jackets"], "rent": ["on-site", "nearby", "no"],
    "themes": {"beach": "Beaches & coast", "wildlife": "Animals & wildlife", "drinks": "Wine, beer & cocktails", "playful": "Playful & silly"},
    "theme_groups": {"Outdoors": ["beach", "wildlife"], "Fun": ["drinks"], "Feel": ["playful"]}, "themes_max": 6,
    "limits": {"name": 80, "short": 100, "description": 800, "about": 1500, "caution": 200, "credit": 40},
    "couple_words": r"\b(the two of you|you two|both of you|your partner|your date|hold hands)\b",
    "tips": {"name": "Short and specific beats clever.", "coords": "Right-click the entrance in Google Maps."},
}


def expected(message, missing=()):
    """The browser logs an API's 400 (a form with a mistake) or an outage as an error. Those are the forms
    working as designed, so they don't fail a test; every other console error still does. A request for an Intake
    route the fake doesn't list never counts as designed: FakeIntake.unknown fails the test instead. `missing` lists
    the addresses a test opens knowing they don't exist; any other 404 fails the test."""
    where = (message.location or {}).get("url", "")
    page = where.split("?")[0].split("#")[0]
    if "404" in message.text and re.search(r"/fieldnotes/[^/]+/$", page):   # a Field notes post that isn't built yet opens
        return True                                                          # through 404.html with a 404 status, as on GitHub Pages
    if "404" in message.text and urlsplit(page).path in missing:   # a test opening a missing address on purpose
        return True
    return message.type == "error" and (INTAKE in where or INTAKE in message.text)   # Chromium and WebKit word it differently


def said(message):
    """A console error, with the address that failed when it's a failed load (the text alone doesn't say which)."""
    where = (message.location or {}).get("url", "")
    return f"{message.text} ({where})" if where and where not in message.text else message.text


class Site:
    """A fresh page for each test. Motion is reduced so envelopes open right away."""

    def __init__(self, browser, base):
        self.browser, self.base, self.errors = browser, base, []
        self.missing = set()   # addresses the current test opens knowing they're missing (their 404 is expected)
        self.intake = FakeIntake()

    def open(self, path="/", viewport=DESKTOP, first_visit=False, watch=None):
        """watch(page), if given, runs before the first page loads: to see every request, the first load's too."""
        ctx = self.browser.new_context(viewport=viewport, reduced_motion="reduce", accept_downloads=True)
        ctx.route(INTAKE + "/**", self.intake.handle)
        if not first_visit:   # the home page's first tap asks where you are once; most tests are past that
            ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
        page = ctx.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        page.on("pageerror", lambda e: self.errors.append(f"{path}: {e}"))
        page.on("console", lambda m: self.errors.append(f"{path}: {said(m)}") if m.type == "error" and not expected(m, self.missing) else None)
        if watch:
            watch(page)
        page.goto(self.base + path)
        return page

    def home(self, path="/", viewport=DESKTOP, first_visit=False):
        page = self.open(path, viewport, first_visit)
        page.wait_for_selector("#ticket-slot .env, #reveal:not([hidden])", state="attached")
        return page


def sheet(page):
    """Opens the home page's sheet: Where are you? and the filters (the Filters button under Give me a mission)."""
    if not page.evaluate("document.querySelector('#pick-sheet').open"):
        page.click("#filters-toggle")
    page.wait_for_selector("#pick-sheet[open]")


def more_filters(page, tab="basics"):
    """The sheet's filter tabs: The basics (who, how long, cost, inside or out, effort, time of day, right now, done
    ones) or Kinds of mission (the themes)."""
    sheet(page)
    if page.get_attribute(f"#ft-{tab}", "aria-selected") != "true":
        page.click(f"#ft-{tab}")


def set_place(page, text):
    """Types a ZIP or city into the sheet's Where are you? and presses Set."""
    sheet(page)
    page.fill("#zip-input", text)
    page.click("#zip-form button")


def done(page):
    """Closes the sheet with Done."""
    page.click("#filters-done")
    page.wait_for_selector("#pick-sheet", state="hidden")


def shown_cards(page):
    """The names on the Search page's (or a vibe page's) cards that aren't hidden by search or filters, in order."""
    return page.eval_on_selector_all(".pack-cards a.card:not([hidden]) h2", "hs => hs.map(h => h.textContent)")


def all_missions(site, path="/search/?in=missions", viewport=DESKTOP):
    """Search in the Missions scope, with the whole toolbar (moods, Distance from, Filters); Search opens on All."""
    page = site.open(path, viewport)
    page.wait_for_selector(".pf-search")
    return page


def t_home_leads_with_one_button_and_browses_by_place(site, catalog):
    """Home A (2026-12-11): one big button; where you are and the filters on one line under it, opening the same sheet;
    the envelope has no Open button of its own and points at the big one; Rather browse? has Every mission (Search, with a
    few packs, picked fresh on each visit) and the map."""
    page = site.home()
    assert page.locator("#packs").count() == 0, "the list moved to /search/"
    assert page.is_visible("#roll-btn") and page.is_visible("#near-toggle")
    assert page.locator("#near-toggle #filters-toggle").count() == 1, "the filters are on the same line, not a second button"
    assert page.inner_text("#filters-label") == "no filters"
    assert not page.is_visible("#pick-sheet"), "Where are you? and the filters wait in the sheet"
    page.wait_for_selector("#ticket-slot .env")
    assert page.locator("#ticket-slot .env-open").count() == 0, "the envelope has no Open button on the home page"
    assert "Give me a mission" in page.inner_text("#ticket-slot .env-hint")
    assert page.locator(".how-steps li").count() == 3
    vibes = page.locator(".browse-vibes a")
    assert vibes.count() >= 1 and all(h.startswith("/") and h.endswith("/") for h in vibes.evaluate_all("as => as.map(a => a.getAttribute('href'))"))
    live = str(len(catalog["missions"]))
    assert live in page.inner_text(".every-card") and page.get_attribute(".every-card", "href") == "/search/"
    assert page.get_attribute(".map-card", "href") == "/map/" and page.locator(".map-card img.map-mini").count() == 1
    tiers = [t["name"] for t in catalog["tiers"]]
    pills = page.locator("#pack-pills .pack-pill").all_inner_texts()
    places = [p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"]
    assert len(pills) == min(3, len(places)) and all(any(x.endswith(" · " + t) for t in tiers) for x in pills), pills
    page.click("#near-toggle")
    assert page.is_visible("#pick-sheet") and page.get_attribute("#near-toggle", "aria-expanded") == "true"


def t_search_starts_with_a_place(site, catalog):
    """Search (/search/), Start with a place: your home state (or how to set one), Amble Anywhere, and the Every state
    card. With nothing set it's the six biggest states; with a home state, that state and its neighbors; with a ZIP in
    Distance from, your state, its neighbors and the closest others, with miles. The ZIP never goes in the address."""
    places = sorted((p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"), key=lambda p: -p["count"])
    page = site.open("/search/")
    chips = page.locator("#st-chips .st-chip")
    assert chips.count() == min(6, len(places))
    counts = [int(c) for c in chips.evaluate_all("els => els.map(e => e.dataset.count)")]
    assert counts == sorted(counts, reverse=True) and counts[0] == places[0]["count"], "nothing set: the biggest states"
    first = page.locator("#st-chips .st-chip").first
    assert first.get_attribute("href") == f'/packs/{places[0]["id"]}/' and first.locator(".badge svg").count() == 1
    assert page.locator(".st-all-list a").count() == len(places), "All N states… lists every state with missions"
    if any(p["id"] == "anywhere" and p["count"] for p in catalog["packs"]):
        assert page.get_attribute(".any-card", "href") == "/packs/anywhere/"
    page.wait_for_selector("#home-slot .home-ask")
    assert "Sign up" in page.inner_text("#home-slot") and page.locator('#home-slot a[href="/me/#me-open"]').count() == 1, \
        "no profile: sign up or sign in to set your home state"
    oregon = next((p for p in places if p["id"] == "oregon"), None)
    if oregon:
        page.evaluate("AmbleDone.setSettings({ home_state: 'oregon' })")
        page.wait_for_selector("#home-slot .home-card")
        assert page.get_attribute("#home-slot .home-card", "href") == "/packs/oregon/"
        assert "your home state" in page.inner_text("#home-slot").lower()
        tier = next(t["name"] for t in catalog["tiers"] if oregon["count"] >= t["min"] and (t["max"] is None or oregon["count"] <= t["max"]))
        assert page.locator("#home-slot .tier-pill").inner_text() == tier
        # the three place cards are one height in a row, and the tier pill sits on its own line under the name,
        # lined up with it, with the count beside it (Max, Dec 2026: the home card was shorter, the pill adrift)
        box = lambda sel: page.locator(sel).bounding_box()
        home, name, pill = box("#home-slot .home-card"), box("#home-slot .home-name"), box("#home-slot .tier-pill")
        for other in (".any-card", "#st-card"):
            if page.locator(other).count():
                assert abs(box(other)["height"] - home["height"]) < 2, f"{other} and the home card are one height"
        assert abs(pill["x"] - name["x"]) < 2 and pill["y"] >= name["y"] + name["height"] - 1, "the pill sits under the name"
        assert page.get_attribute("#home-slot .tier-pill", "style") is None and page.evaluate(
            "getComputedStyle(document.querySelector('#home-slot .tier-pill')).boxShadow") != "none", \
            "on the sage card the pill is a light ring, not its paper-card colors (which vanished there)"
        page.wait_for_function("() => document.querySelector('#st-title').textContent === 'Near your home state'")
        names = chips.evaluate_all("els => els.map(e => e.dataset.name)")
        assert names[0] == "Oregon" and page.locator("#st-chips .st-chip.is-here").count() == 1, names
        near = {"Washington", "Idaho", "California", "Nevada"}
        has = [n for n in names[1:] if n in near]
        assert names[1:1 + len(has)] == has, f"the neighbors come right after it: {names}"
    missouri = next((p for p in places if p["id"] == "missouri"), None)
    if missouri:
        page.click('.pf-scope label:has-text("Missions")')   # Distance from is in the Missions scope
        page.fill(".pf-place", "63101")
        page.click(".pf-from button")
        page.wait_for_function("() => document.querySelector('#st-title').textContent === 'States near 63101'")
        names = chips.evaluate_all("els => els.map(e => e.dataset.name)")
        assert names[0] == "Missouri", "a ZIP's own state first, even with another home state"
        near = {"Illinois", "Iowa", "Kentucky", "Tennessee", "Arkansas", "Oklahoma", "Kansas", "Nebraska"}
        has = [n for n in names[1:] if n in near]
        assert has and names[1:1 + len(has)] == has, f"then its neighbors: {names}"
        assert page.locator("#st-chips .st-chip:nth-child(2) .st-mi").inner_text().endswith(" mi"), "with how far"
        assert "63101" not in page.url, "the ZIP stays out of the address"


def t_all_states_opens_a_popup(site, catalog):
    """"All N states…" on the Every state card opens a pop-up list instead of opening under the card, which stretched all
    three place cards (Max, Dec 2026). It's a modal dialog with a label, Find a state narrows it, Esc clears then closes,
    and focus goes back to the button. On phones it's a bottom sheet."""
    places = [p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere"]
    page = site.open("/search/")
    page.wait_for_selector(".st-all-btn")
    assert page.locator("#st-card details").count() == 0, "the <details> became a button"
    tall = lambda: page.evaluate("document.querySelector('#st-card').getBoundingClientRect().height")
    before = tall()
    page.click(".st-all-btn")
    page.wait_for_selector("#st-dialog[open]")
    assert abs(tall() - before) < 1, "the card keeps its height"
    assert page.evaluate("document.querySelector('#st-dialog').matches(':modal')"), "a modal dialog: the page behind is out of reach"
    assert page.inner_text("#" + page.get_attribute("#st-dialog", "aria-labelledby")) == f"All {len(places)} states"
    assert page.evaluate("document.activeElement.id") == "st-find" and page.get_attribute("#st-find", "aria-label") == "Find a state"
    rows = page.locator("#st-dialog .st-all-list a")
    assert rows.count() == len(places)
    shown = lambda: page.locator("#st-dialog .st-all-list a:visible").count()
    assert shown() == len(places)
    oregon = next((p for p in places if p["id"] == "oregon"), places[0])
    page.fill("#st-find", oregon["id"].replace("-", " ")[:4])
    assert 1 <= shown() < len(places) and page.locator(f'#st-dialog .st-all-list a:visible[href="/packs/{oregon["id"]}/"]').count() == 1
    assert "state" in page.inner_text("#st-find-note")
    page.fill("#st-find", "zzzz")
    assert shown() == 0 and "No state" in page.inner_text("#st-find-note")
    page.keyboard.press("Escape")
    assert page.input_value("#st-find") == "" and page.is_visible("#st-dialog"), "Esc clears what's typed first"
    page.keyboard.press("Escape")
    page.wait_for_selector("#st-dialog", state="hidden")
    assert page.evaluate("document.activeElement.className") == "st-all-btn", "focus goes back to the button"
    page.click(".st-all-btn")
    page.click("#st-dialog .x-close")
    page.wait_for_selector("#st-dialog", state="hidden")
    page.set_viewport_size({"width": 390, "height": 844})
    page.click(".st-all-btn")
    page.wait_for_selector("#st-dialog[open]")
    page.wait_for_timeout(300)   # the sheet slides up
    r = page.evaluate("(() => { const b = document.querySelector('#st-dialog').getBoundingClientRect(); return [b.left, b.right, b.bottom]; })()")
    assert abs(r[0]) < 1 and abs(r[1] - 390) < 1 and abs(r[2] - 844) < 1, f"a bottom sheet on phones: {r}"
    cols = page.evaluate("getComputedStyle(document.querySelector('#st-dialog .st-all-list')).gridTemplateColumns.split(' ').length")
    assert cols == 2, "two columns on phones"


def t_old_mission_list_addresses_move_to_search(site, catalog):
    """Every mission (/missions/) and All missions (/missions/all/) became Search: they send you on, with ?q=, ?pack=
    and #search kept, and the sitemap lists only /search/."""
    page = site.browser.new_page()
    page.goto(site.base + "/missions/")
    page.wait_for_url("**/search/")
    pack = next(p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere")
    page.goto(site.base + f"/missions/all/?q=waterfall&pack={pack['id']}#search")
    page.wait_for_url(lambda u: f"/search/?q=waterfall&pack={pack['id']}" in u and u.endswith("#search"))
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.input_value(".pf-search") == "waterfall" and page.input_value(".pf-pack") == pack["id"]
    assert page.is_checked('.pf-scope input[value="missions"]'), "a link to one state opens in Missions, where the state menu is"
    page.close()
    sitemap = (Path(site.folder) / "sitemap.xml").read_text(encoding="utf-8")
    assert "/search/</loc>" in sitemap and "/missions/</loc>" not in sitemap and "/missions/all/" not in sitemap
    page = site.open("/missions/" + catalog["missions"][0]["id"] + "/")
    assert page.get_attribute(".crumbs a", "href") == "/search/", "breadcrumbs start at Search"


def t_search_scopes_all_and_field_notes(site, catalog):
    """The scope pill: All searches missions, Field notes and the FAQ from what's built into the page (nothing typed is
    sent), with jump chips and See all; Field notes has topics and the post cards; Missions is the full toolbar.
    The scope is in the address (?in=); the default, All (Max, Dec 2026), has none."""
    sent = []
    page = site.open("/search/")
    page.on("request", lambda r: sent.append(r.url))   # what typing sends: nothing to the Intake
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.is_checked('.pf-scope input[value="all"]'), "Search opens on All"
    assert not page.is_visible(".pf-more") and "Searching missions, Field notes and the FAQ" in page.inner_text(".pf-ctx")
    page.click('.pf-scope label:has-text("Missions")')
    page.wait_for_url("**/search/?in=missions")
    assert page.is_visible(".pf-bar2 .pf-modes") and page.is_visible(".pf-more")
    page.click('.pf-scope label:has-text("All")')
    page.wait_for_url(lambda u: u.endswith("/search/"))
    tray = page.evaluate("document.querySelector('.pf-tray').getBoundingClientRect().top")
    page.fill(".pf-search", "kids")
    page.wait_for_selector("#sr-missions")
    assert page.evaluate("document.querySelector('.pf-tray').getBoundingClientRect().top") == tray, "nothing above the tray moves"
    assert page.is_hidden(".search-places") and page.is_hidden(".search-list"), "places and the list fold away once you type"
    assert 1 <= page.locator(".search-results .sr-group .cards a.card").count() <= 4
    assert page.locator('.pf-ctx a.ctx-jump[href="#sr-missions"]').count() == 1
    faq = page.locator(".sr-answer a")
    assert faq.count() >= 1 and faq.first.get_attribute("href").startswith("/faq/#"), "the FAQ's kids answer"
    page.fill(".pf-search", "zzqxv nothing like this")
    page.wait_for_selector(".sr-none")
    page.fill(".pf-search", "kids")
    page.wait_for_selector("#sr-missions")
    page.locator(".sr-go", has_text="See all").click()
    page.wait_for_url("**/search/?in=missions")
    assert page.is_checked('.pf-scope input[value="missions"]') and page.is_visible(".search-list")
    assert "missions match" in page.inner_text(".pf-count")
    posts = json.loads(page.inner_text("#search-index"))["posts"]
    page.fill(".pf-search", "")
    page.click('.pf-scope label:has-text("Field notes")')
    page.wait_for_url("**/search/?in=fieldnotes")
    assert page.locator(".sr-posts a.fn-card").count() == len(posts) or (not posts and page.is_visible(".sr-none"))
    if posts:
        page.fill(".pf-search", posts[0]["title"])
        page.wait_for_function("() => document.querySelectorAll('.sr-posts a.fn-card').length >= 1")
        assert page.locator(".sr-posts a.fn-card").first.get_attribute("href") == f"/fieldnotes/{posts[0]['slug']}/"
        page.fill(".pf-search", "")
        topic = posts[0]["topics"][0]
        page.locator(".ctx-topics label", has_text=topic).first.click()
        n = sum(1 for p in posts if topic in p["topics"])
        page.wait_for_function("n => document.querySelectorAll('.sr-posts a.fn-card').length === n", arg=n)
    assert not [u for u in sent if INTAKE in u and ("kids" in u or "q=" in u)], "nothing typed was sent to the Intake"
    page = site.open("/search/?in=missions")
    assert page.is_checked('.pf-scope input[value="missions"]'), "a link can pick the scope"


def t_picker_comes_before_the_story(site, catalog):
    page = site.home()
    roll = page.locator(".roll h1").bounding_box()["y"]
    assert roll < page.locator("#browse").bounding_box()["y"]
    assert roll < DESKTOP["height"] / 2


def t_refreshing_your_mission_keeps_it_yours(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.reload()
    page.wait_for_selector("#reveal-title")
    assert page.inner_text("#reveal-kicker") == "Your mission"
    assert page.locator("#reveal-slot .env").count() == 0


def t_skip_link_keeps_the_mission_open(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    before = page.url
    page.evaluate("document.querySelector('.skip').click()")
    assert page.url == before and page.is_visible("#reveal-title")


def t_bad_links_get_a_letter(site, catalog):
    for path in ("/#mission=amblebee/not-a-mission", "/#mission=%E0%A4%A", "/#gift=1garbage"):
        page = site.open(path)
        page.wait_for_selector("text=This letter got lost in the mail.")


def t_filters_narrow_the_pick_and_clear(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")
    total = len(catalog["missions"])
    assert str(total) in page.inner_text("#sheet-open")
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    free = sum(1 for m in catalog["missions"] if m["cost"] == "free")
    assert page.inner_text("#sheet-open") == f"Open a mission · {free}", "the button says how many it picks from"
    assert page.inner_text("#filters-count") == "1"
    page.click("#filters-reset")
    assert str(total) in page.inner_text("#sheet-open")
    done(page)
    assert page.is_hidden("#filters-count")


def t_search_matches_words_and_typos(site, catalog):
    page = all_missions(site)
    assert page.evaluate("document.activeElement.id") != "pf-q", "only the Search link puts you in the box"

    def search(text):
        page.fill(".pf-search", text)
        page.wait_for_function("t => document.querySelector('.pf-count').textContent.includes(t)", arg=text)
        return shown_cards(page)

    assert not any("Farmers Market" in n for n in search("sea"))
    assert search("watterfall"), "a small typo still finds waterfalls"
    assert search("picnics") == search("picnic")
    page.keyboard.press("Escape")
    assert len(shown_cards(page)) == len(catalog["missions"])


def t_search_short_words_and_best_matches_first(site, catalog):
    """Typing a word letter by letter: a lone letter isn't a word missions are found by (it was: "p" found only the two
    with "J.P." and "p.m."), it matches the starts of mission names. All's four cards are the best matches from every
    state, not the first cards of the list (Amble Anywhere, then A to Z)."""
    page = site.open("/search/")
    page.wait_for_selector(".pf-panel", state="attached")

    def all_cards(text):
        page.fill(".pf-search", text)
        page.wait_for_function("t => (document.querySelector('#sr-missions') || {}).textContent?.includes(t)", arg=text)
        return page.eval_on_selector_all(".search-results .sr-group .cards a.card h2", "hs => hs.map(h => h.textContent)")

    starts_p = [m["name"] for m in catalog["missions"] if re.search(r"(^|[^a-z0-9])p", m["name"].lower())]
    shown = all_cards("p")
    assert len(shown) == min(4, len(starts_p)) and all(n in starts_p for n in shown), shown
    assert f"{len(starts_p)} match" in page.inner_text("#sr-missions")
    museums = [m["name"] for m in catalog["missions"] if "museum" in m["name"].lower()]
    if len(museums) >= 4:
        assert all("Museum" in n for n in all_cards("museum")), "name matches lead, wherever they are"


def t_every_mission_and_vibe_pages_search_and_pick_a_pack(site, catalog):
    """Search and the vibe pages get search, filters and a pack menu."""
    kids = [m for m in catalog["missions"] if "kids" in (m.get("who") or [])]
    page = site.open("/kid-friendly-adventures/")
    page.wait_for_selector(".pf-pack")
    some = next(p for p in catalog["packs"] if any(m["pack"] == p["id"] for m in kids) and p["id"] != "anywhere")
    page.select_option(".pf-pack", some["id"])
    assert page.locator("a.card:not([hidden])").count() == sum(1 for m in kids if m["pack"] == some["id"])
    assert page.locator("section.pack:not([hidden])").count() == 1, "other packs' sections hide"
    page = all_missions(site, f"/search/?pack={some['id']}")
    assert page.input_value(".pf-pack") == some["id"], "a link can pick the pack"


def t_all_missions_search_works_with_distance_and_filters(site, catalog):
    page = all_missions(site)
    assert len(shown_cards(page)) == len(catalog["missions"]), "every live mission, in one list"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    page.wait_for_selector(".pf-dist")
    page.fill(".pf-search", "multnomah")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('multnomah')")
    assert "Multnomah Falls" in shown_cards(page)
    card = page.locator(".pack-cards a.card:not([hidden])").first
    assert "Oregon" in card.inner_text() or "Amble" in card.inner_text(), "cards say which pack they're from"
    assert card.locator(".pf-dist").count(), "and how far away"
    page.click(".pf-more")
    page.click('.pf-panel [data-pf="cost"] label:has(input[value="$$$"])')
    page.fill(".pf-search", "symphony")
    page.wait_for_timeout(300)
    names = shown_cards(page)
    by_name = {m["name"]: m for m in catalog["missions"]}
    assert all(by_name[n]["cost"] == "$$$" for n in names)


def t_filters_panel_tabs_families_and_find(site, catalog):
    """The Filters panel (2026-12-18, option D): two tabs with picked counts and real tab keys, the themes in their
    families with a Find a kind search, check marks on picks, 44px chips, and a footer that says what you'll get."""
    page = all_missions(site)
    page.click(".pf-more")
    basics, kinds = page.locator("#pf-tab-basics"), page.locator("#pf-tab-kinds")
    assert basics.get_attribute("aria-selected") == "true" and page.is_visible("#pf-basics") and page.is_hidden("#pf-kinds")
    assert basics.get_attribute("aria-controls") == "pf-basics" and page.get_attribute("#pf-kinds", "role") == "tabpanel"
    assert page.is_hidden(".pf-find"), "Find a kind is only on the Kinds tab"
    page.click('.pf-panel [data-pf="cost"] label:has(input[value="free"])')
    free = sum(1 for m in catalog["missions"] if m["cost"] == "free")
    assert basics.inner_text().split()[-1] == "1", "the tab counts its picks"
    assert page.inner_text(".pf-panel .pf-show") == f"Show {free} missions"
    tick = page.evaluate("""() => getComputedStyle(document.querySelector('[data-pf="cost"] input:checked + span'), '::before').content""")
    assert tick not in ("none", "normal"), "a picked chip has a check mark, not just a color"
    # measured in the page: Playwright's bounding_box() can come back from Firefox a hair short (43.99997 for 44px)
    tall = page.locator('[data-pf="cost"] label span').first.evaluate("e => e.getBoundingClientRect().height")
    assert tall >= 44, f"chips are 44px tall, not {tall}"
    basics.focus()
    tab_pill = "document.querySelector('.pf-tabs .seg-thumb').getBoundingClientRect().left"
    at = page.evaluate(tab_pill)
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "pf-tab-kinds" and kinds.get_attribute("aria-selected") == "true"
    page.wait_for_timeout(400)
    assert page.evaluate(tab_pill) > at, "the tab pill slides like the moods"
    assert basics.get_attribute("tabindex") == "-1" and page.is_visible("#pf-kinds") and page.is_hidden("#pf-basics")
    page.keyboard.press("End")
    assert kinds.get_attribute("aria-selected") == "true"
    page.keyboard.press("Home")
    assert basics.get_attribute("aria-selected") == "true"
    kinds.click()
    fams = page.eval_on_selector_all('[data-pf="themes"] .tf-h', "e => e.map(x => x.firstChild.textContent)")
    assert fams[:2] == ["Trails & views", "Water"], fams
    group = page.locator('[data-pf="themes"] .tf[role=group]').nth(1)
    assert group.get_attribute("aria-labelledby") and "Waterfalls" in group.inner_text()
    page.click('[data-pf="themes"] label:has(input[value="waterfalls"])')
    assert group.locator(".tf-n").inner_text() == "1" and kinds.inner_text().split()[-1] == "1"
    page.fill(".pf-find-in", "wat")
    shown = page.eval_on_selector_all('[data-pf="themes"] label:visible', "e => e.map(x => x.querySelector('input').value)")
    assert "waterfalls" in shown and "hiking" not in shown, shown
    page.fill(".pf-find-in", "zzzz")
    assert page.inner_text(".pf-nokind") == "No kind of mission by that name."
    page.click(".pf-panel .filters-bar .linkish")
    assert page.input_value(".pf-find-in") == "" and page.locator('.pf-panel input:checked').count() == 0, "Clear all clears the search too"
    assert page.is_visible('[data-pf="themes"] label:has(input[value="hiking"])')
    page.click(".pf-x")
    assert page.is_hidden("#pf-panel") and page.get_attribute(".pf-more", "aria-expanded") == "false"


def t_home_sheet_filters_in_two_tabs(site, catalog):
    """The homepage sheet's filters (2026-12-18) use the Filters panel's two tabs, so the sheet is short: The basics
    (every basic filter and its help) and Kinds of mission (the theme families, Find a kind). The tabs count their picks,
    the picked tab's pill slides, and the location stays out of the address."""
    page = site.home(viewport=PHONE)
    sheet(page)
    basics, kinds = page.locator("#ft-basics"), page.locator("#ft-kinds")
    assert basics.get_attribute("aria-selected") == "true" and page.is_visible("#fp-basics") and page.is_hidden("#fp-kinds")
    for f in ("who", "duration", "cost", "setting", "effort", "time"):
        assert page.is_visible(f'#fp-basics [data-filter="{f}"]'), f
    assert page.is_visible("#who-hint") and page.is_visible("#right-now-hint") and page.is_visible("#f-gonow + span")
    assert page.locator("#more-filters").count() == 0, "no More filters fold any more"
    short = page.evaluate("document.querySelector('.sheet-body').scrollHeight")
    assert short < 1500, f"The basics keeps the phone scroll short ({short}px)"
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    assert basics.inner_text().split()[-1] == "1", "the tab counts its picks"
    thumb = "document.querySelector('.sheet-tabs .seg-thumb').getBoundingClientRect().left"
    at = page.evaluate(thumb)
    basics.focus()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "ft-kinds" and kinds.get_attribute("aria-selected") == "true"
    assert page.is_visible("#fp-kinds") and page.is_hidden("#fp-basics")
    page.wait_for_timeout(400)
    assert page.evaluate(thumb) > at, "the pill slid to Kinds of mission"
    fams = page.eval_on_selector_all("#themes-field .tf-h", "e => e.map(x => x.firstChild.textContent)")
    assert fams[0] == "Trails & views" and "Mood" in fams, fams
    page.click('#themes-field label:has(input[value="hiking"])')
    assert kinds.inner_text().split()[-1] == "1" and page.locator("#themes-field .tf").first.locator(".tf-n").inner_text() == "1"
    page.wait_for_function("location.search.includes('themes=hiking') && location.search.includes('cost=free')")
    page.fill("#find-kind", "wat")
    shown = page.eval_on_selector_all("#themes-field label:visible", "e => e.map(x => x.querySelector('input').value)")
    assert "waterfalls" in shown and "picnics" not in shown, shown
    page.keyboard.press("Escape")
    assert page.input_value("#find-kind") == "" and page.is_visible("#pick-sheet"), "Escape empties Find a kind, the sheet stays"
    page.fill("#find-kind", "zzzz")
    assert page.inner_text("#no-kind") == "No kind of mission by that name."
    page.click("#filters-reset")
    assert page.input_value("#find-kind") == "" and page.locator("#filters input:checked").count() == 0
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    assert "97201" not in page.url and "Portland" not in page.url, "where you are never goes in the address"


def t_toggles_slide(site, catalog):
    """The segmented toggles share one sliding pill (AmbleUtil.slidePill): the homepage moods move it to the pick,
    a link's ?mode= puts the pill there, and it glides unless reduced motion is on."""
    page = site.home("/?mode=adventure")
    pill = page.locator(".mood-track .seg-thumb")
    span = page.locator('.mood-track input[value="adventure"] + span')
    page.wait_for_function("document.querySelector('.mood-track').classList.contains('seg-live')")
    near = lambda a, b: abs(a["x"] - b["x"]) < 2 and abs(a["width"] - b["width"]) < 2
    assert near(pill.bounding_box(), span.bounding_box()), "the link's mood has the pill"
    page.click('.mood-track label:has(input[value="date"])')
    page.wait_for_timeout(400)
    assert near(pill.bounding_box(), page.locator('.mood-track input[value="date"] + span').bounding_box())
    glide = "getComputedStyle(document.querySelector('.mood-track .seg-thumb')).transitionDuration"
    assert set(page.evaluate(glide).split(", ")) == {"0s"}, "the tests run with reduced motion: no slide"
    page.emulate_media(reduced_motion="no-preference")
    assert "0.22s" in page.evaluate(glide), "otherwise it glides"
    # Search's scope pill and the toolbar moods: the thumb glides its position, not just its color. A rule for the
    # segments' spans once caught the thumb (a span too) and gave it only a color transition, so the pill jumped.
    page = all_missions(site)
    page.emulate_media(reduced_motion="no-preference")
    for group in (".pf-scope", ".pf-bar2 .pf-modes"):
        page.wait_for_function("g => document.querySelector(g).classList.contains('seg-glide')", arg=group)
        how = page.evaluate("g => { const t = getComputedStyle(document.querySelector(g + ' > .seg-thumb'));"
                            " return { props: t.transitionProperty, bg: t.backgroundColor }; }", group)
        assert "transform" in how["props"] and "width" in how["props"], f"{group} glides: {how}"
        assert how["bg"] not in ("rgba(0, 0, 0, 0)", "transparent"), f"{group}'s pill can be seen: {how}"
    page.click('.pf-bar2 .pf-modes label:has(input[value="date"])')
    page.wait_for_timeout(500)
    assert near(page.locator(".pf-bar2 .pf-modes .seg-thumb").bounding_box(),
                page.locator('.pf-bar2 .pf-modes input[value="date"] + span').bounding_box()), "the moods' pill follows the pick"


def t_a_pick_without_a_zip_offers_real_places(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.is_visible("#reveal-near"), "no ZIP yet: the pick says how to get real places"
    page.click("#reveal-near-btn")
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'zip-input'")
    assert not page.is_visible("#reveal") and page.is_visible("#pick-sheet")
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    page.click("#sheet-open")
    page.wait_for_selector("#reveal-title")
    assert not page.is_visible("#reveal-near"), "with a ZIP set there's nothing to nudge"


def t_zip_prefers_nearby_places(site, catalog):
    page = site.home()
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    page.evaluate("Math.random = () => 0")
    page.click("#sheet-open")
    page.wait_for_selector("#reveal-title")
    assert page.is_visible(".place .dist"), "with a ZIP set, this pick should be a nearby place"


def t_first_tap_asks_where_you_are_once(site, catalog):
    page = site.home(first_visit=True)
    page.click("#roll-btn")
    page.wait_for_selector("#pick-sheet[open]")
    assert page.is_visible("#sheet-first") and page.is_visible("#sheet-skip")
    assert page.evaluate("document.activeElement.id") == "zip-input"
    page.click("#sheet-skip")
    page.wait_for_selector("#reveal-title")
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert not page.is_visible("#pick-sheet"), "asked once per device"
    page = site.home(first_visit=True)
    page.click("#filters-toggle")
    assert page.is_hidden("#sheet-first") and page.is_visible("#filters-done"), "Filters opens the plain sheet"


def t_note_card_survives_and_seals(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-to", "Sam")
    page.fill(".gc-from", "Alex")
    page.fill(".gc-note", "Pack a jacket")
    page.mouse.click(5, 5)   # a tap on the dim area
    assert page.is_visible(".gc-note"), "a card with writing on it must stay open"
    page.click("#gift-dialog .x-close")
    page.click('#reveal-actions button:has-text("Share this mission")')
    assert page.input_value(".gc-note") == "Pack a jacket"
    page.click('.gift-form button[type="submit"]')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link")

    opened = site.open(link.replace(site.base, ""))
    opened.wait_for_selector("text=Alex sent you a mission.")
    opened.click(".env-open")
    opened.wait_for_selector(".gift-body")
    assert opened.inner_text(".gift-body") == "Pack a jacket"


def t_sealed_letter_stays_sealed_with_a_remembered_zip(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-to", "Sam")
    page.fill(".gc-from", "Alex")
    page.click('button:has-text("Seal it")')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link").replace(site.base, "")
    page.goto(site.base + "/contact/")   # a different page, so the link below is a fresh start
    page.evaluate("localStorage.setItem('amble.zip', '97201')")
    page.goto(site.base + link)
    page.wait_for_selector(".env-open")
    page.wait_for_function("() => S.here")
    assert page.is_visible(".env-open"), "the letter must wait for its Open button"
    page.click(".env-open")
    page.wait_for_selector("#reveal-title")


def t_back_closes_the_card(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.fill(".gc-note", "Pack a jacket")
    page.go_back()
    page.wait_for_selector("#gift-dialog", state="hidden")
    assert page.is_visible("#roll-btn")


def t_no_places_nearby_says_so(site, catalog):
    page = site.home()
    set_place(page, "59001")
    page.wait_for_selector(".zip-set")
    assert "No places within 30 mi" in page.inner_text("#match-count")
    anywhere = sum(1 for m in catalog["missions"] if m["pack"] == "anywhere")
    assert str(anywhere) in page.inner_text("#sheet-open"), "do-anywhere missions can still be picked"


def t_sheet_locks_the_page_behind_it(site, catalog):
    page = site.home(viewport=PHONE)
    page.click("#near-toggle")
    page.wait_for_selector("#pick-sheet[open]")
    assert page.evaluate("getComputedStyle(document.documentElement).overflowY") == "hidden"
    box = page.locator("#pick-sheet").bounding_box()
    assert box["x"] == 0 and box["width"] >= PHONE["width"] - 20, "a full-width sheet on phones"   # less a scrollbar, in some browsers
    assert page.locator("#sheet-open").bounding_box()["y"] < PHONE["height"], "its Open button is on screen"
    page.keyboard.press("Escape")
    assert page.is_hidden("#pick-sheet")


def t_saving_an_image_downloads_it(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    with page.expect_download() as download:
        page.click('#reveal-actions button:has-text("Save as image")')
    assert download.value.suggested_filename.endswith(".png")


def t_phone_shows_the_main_button_first(site, catalog):
    page = site.home(viewport=PHONE)
    box = page.locator("#roll-btn").bounding_box()
    assert box["y"] + box["height"] <= PHONE["height"]
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def t_near_you_says_where_it_picks_from(site, catalog):
    """Under Give me a mission: Near you (where it's picking from) and Filters, both on screen on a phone."""
    page = site.home(viewport=PHONE)
    btn, near = page.locator("#roll-btn").bounding_box(), page.locator("#near-toggle").bounding_box()
    assert btn["y"] < near["y"] and near["y"] + near["height"] <= PHONE["height"]
    assert page.inner_text("#near-label") == "Near you"
    set_place(page, "97201")
    page.wait_for_selector(".near-pick .within", state="visible")
    assert page.inner_text("#near-label") == "Near 97201"
    state = next(p for p in catalog["packs"] if p["count"] and p["id"] not in ("anywhere", "general"))
    page.select_option("#pack-select", state["id"])
    assert page.inner_text("#near-label") == state["name"], "one pack picked: it says which"


def t_who_is_coming_widens_keeps_kids_safe_and_skips_romantic(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")

    def fits():
        return page.evaluate("pool().map((m) => m.full_id)")

    def pick(who):
        page.click(f'[data-filter="who"] label:has(input[value="{who}"])')

    pick("friends")
    friends = fits()
    pick("family")
    both = fits()
    assert len(both) >= len(friends), "picking more people should never narrow the results"
    pick("friends")
    family = fits()
    by_id = {m["full_id"]: m for m in catalog["missions"]}
    assert any(by_id[i]["mode"] in ("adventure", "both") for i in family), "family should still get adventures"
    assert not any("romantic" in (by_id[i].get("themes") or []) or by_id[i]["mode"] == "date" for i in both)
    pick("friends")
    pick("family")
    pick("kids")
    kids = fits()
    assert kids, "friends + kids should find missions"
    assert all("kids" in (by_id[i].get("who") or []) for i in kids), "with Kids picked, every mission must welcome kids"
    assert not any("drinks" in (by_id[i].get("themes") or []) for i in kids)
    assert not any(by_id[i]["id"] in ("saluti-cellars-highland-cattle", "exploratorium-after-dark") for i in kids)
    pick("kids")
    pick("friends")
    pick("family")
    done(page)
    page.check('input[name="mode"][value="adventure"]', force=True)
    assert fits(), "family + adventure should find missions"


def t_cards_are_links_with_real_addresses(site, catalog):
    page = all_missions(site)
    card = page.locator(".pack-cards a.card").first
    href = card.get_attribute("href")
    assert re.fullmatch(r"/missions/[a-z0-9-]+/", href), href
    card.click()
    page.wait_for_selector(".ticket h1")
    assert page.url.endswith(href)


def t_reveal_links_to_the_full_page(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    link = page.locator('#reveal a.full-page').first
    href = link.get_attribute("href")
    assert re.match(r"/missions/[a-z0-9-]+/", href), href
    link.click()
    page.wait_for_selector(".page .ticket h1")
    assert page.locator(".page a.full-page").count() == 0, "no full-page button on the full page itself"


def t_share_without_a_note_is_the_mission_page(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    title = page.inner_text("#reveal-title")
    page.click('#reveal-actions button:has-text("Share this mission")')
    page.click('button:has-text("Share without a note")')
    page.wait_for_selector(".gift-link")
    link = page.input_value(".gift-link")
    assert re.search(r":\d+/missions/[a-z0-9-]+/$", link), "a plain link to the mission's own page, so chats show its preview"
    page.goto(link)
    assert page.inner_text("h1").strip() == title.strip()


def t_mission_page_shares_in_one_click(site, catalog):
    mission = catalog["missions"][0]
    path = f"/missions/{mission['id']}/"
    page = site.open(path)
    page.click('a:has-text("Share this mission")')              # the card writer opens straight away
    page.wait_for_selector(".gc-note")
    assert "do=card" not in page.url, "refreshing shouldn't open the card writer again"
    page = site.open(path)
    with page.expect_download() as saved:                       # and Save as image saves in one click
        page.click('a:has-text("Save as image")')
    assert saved.value.suggested_filename.endswith(".png")


def t_zero_results_offer_a_way_out(site, catalog):
    page = site.home()
    more_filters(page)
    page.select_option("#pack-select", "all")
    for chip in ('[data-filter="effort"] label:has(input[value="hard"])', '[data-filter="cost"] label:has(input[value="free"])',
                 '[data-filter="setting"] label:has(input[value="indoor"])'):
        page.click("#pick-sheet " + chip)
    assert page.is_disabled("#sheet-open")
    done(page)
    page.wait_for_selector("text=Nothing matches, yet.")
    assert "would open up" in page.inner_text(".env-sub")
    page.click('#ticket-slot button:has-text("Clear all")')
    assert page.locator(".env-title:has-text('Nothing matches')").count() == 0


def t_zip_can_be_remembered_and_units_keep_distance(site, catalog):
    page = site.home()
    set_place(page, "12")
    page.wait_for_selector("text=A ZIP code is 5 numbers")
    set_place(page, "97201")
    page.wait_for_selector(".zip-set")
    assert page.input_value("#within-select") == "30"
    page.click('.units button[data-unit="km"]')
    assert page.input_value("#within-select") == "50"
    page.click('.units button[data-unit="mi"]')
    page.click("text=Remember on this device")
    page.reload()
    page.wait_for_selector(".zip-set", state="attached")
    assert page.inner_text("#near-label") == "Near 97201", "a remembered ZIP shows under the button"
    sheet(page)
    assert "null" not in page.inner_text("#zip-status"), "remembered: no stray text where the Remember button was"
    page.click(".zip-clear")
    page.reload()
    page.wait_for_selector("#ticket-slot .env", state="attached")
    assert page.locator(".zip-set").count() == 0


def t_mission_view_has_its_own_title_and_heading(site, catalog):
    page = site.home()
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.title().startswith(page.inner_text("#reveal-title"))
    assert page.evaluate("document.querySelector('#reveal-title').tagName") == "H1"
    page.click('#reveal-actions button:has-text("Start over")')
    page.wait_for_selector("#roll-btn")
    assert page.title() == "AmbleBee: Date Ideas and Adventures Near You"


def t_search_results_are_announced(site, catalog):
    page = all_missions(site)
    assert page.get_attribute(".pf-count", "aria-live") == "polite"
    page.fill(".pf-search", "museum")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('museum')")


def t_files_have_versions_and_404_is_branded(site, catalog):
    page = site.open("/404.html")
    assert "doesn't go anywhere" in page.inner_text("h1")
    page = site.home()
    assert page.locator('script[src*="js/core.js?v="]').count() == 1
    assert page.locator('link[href*="style.css?v="]').count() == 1


def t_404_page_has_no_canonical(site, catalog):
    """A missing address gets the branded 404 (real 404 status, noindex) with no canonical link; real pages keep theirs."""
    mission = catalog["missions"][0]
    site.missing.add("/missions/not-a-mission/")
    page = site.open("/missions/not-a-mission/")
    status = page.request.get(site.base + "/missions/not-a-mission/").status
    assert status == 404, f"status {status}"
    assert "doesn't go anywhere" in page.inner_text("h1")
    assert page.locator('meta[name="robots"][content="noindex"]').count() == 1
    assert page.locator('link[rel="canonical"]').count() == 0, "the 404 page has no canonical"
    for path in ("/", f"/missions/{mission['id']}/", f"/packs/{mission['pack']}/", "/faq/"):
        found = site.open(path).locator('link[rel="canonical"]')
        assert found.count() == 1 and found.get_attribute("href").endswith(path), f"{path} keeps its canonical"


def t_time_of_day_filter_keeps_any_time_missions(site, catalog):
    page = site.home()
    more_filters(page)
    page.select_option("#pack-select", "all")
    page.click('#pick-sheet [data-filter="time"] label:has(input[value="night"])')
    picks = page.evaluate("pool().map((m) => m.time_of_day)")
    assert picks and set(picks) <= {"night", "any"}


def t_city_search_and_location(site, catalog):
    page = site.home()
    sheet(page)
    page.fill("#zip-input", "Portland, OR")
    page.click("#zip-form button")
    page.wait_for_selector("text=Near Portland, OR")
    page.click(".zip-clear")
    page.fill("#zip-input", "Portland")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Portland, ME")
    page.click("#zip-status >> text=Portland, ME")
    page.wait_for_selector("text=Near Portland, ME")
    page.click(".zip-clear")
    page.fill("#zip-input", "Notarealplacehere")
    page.click("#zip-form button")
    page.wait_for_selector("text=Couldn't find Notarealplacehere")
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation({"latitude": 45.52, "longitude": -122.68})
    page.click("#use-location")
    page.wait_for_selector("text=Near 972")
    assert "lat" not in page.url and "45." not in page.url
    assert page.locator('text="Remember on this device"').count() == 0
    page.fill("#zip-input", "97201")             # a ZIP typed by hand can be saved again
    page.click("#zip-form button")
    page.wait_for_selector('text="Remember on this device"')


def t_shared_city_names_list_the_likely_one_first(site, catalog):
    page = site.home()
    sheet(page)
    page.fill("#zip-input", "Albany")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Albany, NY")
    assert page.locator("#zip-status button").first.inner_text() == "Albany, NY"
    page.fill("#zip-input", "Pasadena")
    page.click("#zip-form button")
    page.wait_for_selector("#zip-status >> text=Pasadena, CA")
    assert page.locator("text=Not listed?").count() == 0
    page.fill("#zip-input", "Springfield")
    page.click("#zip-form button")
    page.wait_for_selector("text=Not listed? Add the state")
    assert page.locator("#zip-status button").count() == 6


def t_location_shows_the_closest_zip(site, catalog):
    def locate(lat, lon, page=None):
        page = page or site.home()
        sheet(page)
        page.context.grant_permissions(["geolocation"])
        page.context.set_geolocation({"latitude": lat, "longitude": lon})
        page.click("#use-location")
        return page

    page = locate(45.52, -122.68)
    page.wait_for_selector("text=Near 972")      # set by itself, no pressing Set
    zip_code = page.input_value("#zip-input")
    assert re.fullmatch(r"972\d\d", zip_code), zip_code
    assert page.input_value("#within-select") == "30", "the distance should already be picked"
    assert page.evaluate("S.here.lat") == 45.52, "distances should keep using the exact location"
    assert zip_code not in page.url
    assert page.evaluate("Object.values(localStorage).join()").find(zip_code) < 0, "a location must never be saved"

    page.fill("#zip-input", "10001")             # came back to "any distance", then asked again
    page.click("#zip-form button")
    page.wait_for_selector("text=Near 10001")
    page.select_option("#within-select", "")
    locate(45.52, -122.68, page)
    page.wait_for_selector("text=Near 972")
    assert page.input_value("#within-select") == "30"

    page = locate(51.5, -0.12)   # London: no ZIP anywhere close
    page.wait_for_selector("text=Near your location")
    page.wait_for_function("() => S.zips")
    assert page.input_value("#zip-input") == ""
    assert page.input_value("#within-select") == "30"


def t_filters_survive_in_the_address(site, catalog):
    page = site.home()
    sheet(page)
    page.select_option("#pack-select", "all")
    page.click('#pick-sheet [data-filter="cost"] label:has(input[value="free"])')
    page.wait_for_function("() => location.search.includes('cost=free')")
    url = page.url
    page.fill("#zip-input", "97201")
    page.click("#zip-form button")
    page.wait_for_selector(".zip-set")
    assert "97201" not in page.url, "a location must never go in the address"
    other = site.home(url.replace(site.base, ""))
    assert other.is_checked('[data-filter="cost"] input[value="free"]')
    assert other.input_value("#pack-select") == "all"
    assert other.inner_text("#filters-count") == "1", "and the Filters button says one is on"


def t_phone_menu_reaches_everything_from_any_page(site, catalog):
    mission = catalog["missions"][0]
    for path in ("/", "/roadmap.html", f"/missions/{mission['id']}/", "/contact/"):
        page = site.open(path, PHONE)
        page.click(".top .menu summary")
        for text in ("Search", "About", "Bee trail", "Contribute", "Safety", "Privacy", "Contact"):
            assert page.locator(".menu-panel a", has_text=text).first.is_visible(), f"{text} missing on {path}"
        page.keyboard.press("Escape")
        assert not page.is_visible(".menu-panel")
        assert page.is_visible('.top nav > a.nav-profile[href="/me/"]'), f"Profile is one tap away on a phone ({path})"
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page = site.home(viewport=PHONE)
    page.click(".top .menu summary")
    page.locator(".menu-panel a", has_text="Safety").click()
    page.wait_for_url("**/safety/")


def t_computer_menu_and_search_link(site, catalog):
    page = site.home()
    assert page.is_visible('.top nav > a:has-text("Bee trail")')
    page.click(".top .menu summary")
    assert page.is_visible('.menu-panel a:has-text("Privacy")')
    assert not page.is_visible('.menu-panel a:has-text("Bee trail")')
    page.mouse.click(5, 400)
    assert not page.is_visible(".menu-panel")
    page.click('.top nav > a[href="/search/#search"]')
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'pf-q'")
    page.wait_for_load_state("load")
    assert page.evaluate("scrollY") == 0 and page.is_visible(".top .brand"), \
        "Search opens at the top with the header showing, not scrolled down to the box"
    assert page.locator(".top .brand img[src*='logo.webp']").evaluate("i => i.complete && i.naturalWidth > 0"), "the logo loads"
    assert page.locator('.menu-panel a[href="/me/"]').count() == 0, "Your missions moved out of More"
    profile = page.locator('.top nav > a.nav-profile')
    assert profile.is_visible() and profile.evaluate("a => a.previousElementSibling.textContent") == "Contribute", \
        "Profile sits right of Contribute"
    page.goto(site.base + "/")
    page.click('.top nav > a:has-text("Contribute")')
    page.wait_for_url("**/contribute/")
    page.get_by_role("link", name="Profile").click()     # straight to Your profile, no menu
    page.wait_for_url("**/me/")
    assert page.locator(".profile-menu").count() == 0
    assert page.locator('.nav-profile[aria-current="page"]').count() == 1
    page.goto(site.base + "/me/settings/")
    assert page.locator('.nav-profile[aria-current="page"]').count() == 1
    assert page.locator(".top .brand img[src='/logo.webp']").evaluate("i => i.complete && i.naturalWidth > 0"), "and on other pages"


def t_old_list_links_find_their_new_home(site, catalog):
    """The list and search used to be on the home page: links to them still land somewhere useful."""
    # plain pages, like the old /suggest/ link's test: leaving the home page while it loads cuts off its font
    # downloads, which Firefox reports as errors, so the redirects are checked without collecting page errors
    page = site.browser.new_page()
    page.goto(site.base + "/#search")
    page.wait_for_url("**/search/#search")
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'pf-q'")
    page.wait_for_load_state("load")
    assert page.evaluate("scrollY") == 0, "the old link opens at the top too"
    page.goto(site.base + "/?q=waterfall")
    page.wait_for_url("**/search/?q=waterfall#search")
    page.wait_for_function("() => document.querySelector('.pf-count').textContent.includes('waterfall')")
    pack = next(p for p in catalog["packs"] if p["count"] and p["id"] != "anywhere")
    page.goto(site.base + f"/?list={pack['id']}")
    page.wait_for_url(f"**/packs/{pack['id']}/")
    page.close()
    page = site.home("/?cost=free")              # filters in the address still work, and Search is a page
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    page.click('.top nav > a[href="/search/#search"]')
    page.wait_for_url("**/search/#search")


def t_footer_is_dark_on_short_pages_too(site, catalog):
    page = site.open("/contact/", {"width": 1280, "height": 1600})
    box = page.locator(".foot").bounding_box()
    assert box["y"] + box["height"] >= 1599, "the footer should reach the bottom of a short page"
    dark = page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")   # the contrast audit runs every test in dark mode too
    assert page.evaluate("getComputedStyle(document.querySelector('.foot')).backgroundColor") == ("rgb(59, 43, 32)" if dark else "rgb(74, 51, 35)")
    for path in ("/contact/", "/", "/roadmap.html"):      # Follow along: the AmbleBeeHQ accounts, in a new tab
        page = site.open(path)
        page.locator(".foot .foot-bee").scroll_into_view_if_needed()   # the bee loads lazily, once it's near the screen
        page.wait_for_function("() => document.querySelector('.foot-bee img').naturalWidth > 0")
        assert page.locator(".foot-bee").get_attribute("aria-label") == "AmbleBee, home"
        assert f"{len(catalog['missions'])} live missions" in page.inner_text(".foot-bottom"), f"{path}: the live count"
        assert page.locator(".foot a[href='/contribute/#suggest']").count() == 1 and page.locator(".foot a[href='/safety/']").count() == 1
        social = page.locator(".foot .foot-social a")
        names = [social.nth(i).get_attribute("aria-label") for i in range(social.count())]   # icons only: each name is in its label
        assert names == [f"AmbleBee on {n} (opens in a new tab)" for n in ("Pinterest", "Bluesky", "X", "Facebook", "GitHub")], f"{path}: the footer's Follow along links"
        assert social.locator("svg[aria-hidden='true']").count() == 5, f"{path}: each link shows its platform's mark, hidden from screen readers"
        assert social.nth(3).get_attribute("href") == "https://www.facebook.com/AmbleBeeHQ/"
        for i in range(5):
            link = social.nth(i)
            assert link.get_attribute("target") == "_blank" and "AmbleBee on" in (link.get_attribute("aria-label") or "")
    tips = page.locator(".foot-hexes .foot-tip")   # each name shows in a tooltip on hover and keyboard focus, hidden from screen readers
    assert [tips.nth(i).text_content() for i in range(5)] == ["Pinterest", "Bluesky", "X", "Facebook", "GitHub"], "the names under the icons"
    assert tips.locator("xpath=self::*[@aria-hidden='true']").count() == 5, "the link's aria-label already says the name"
    assert not tips.nth(1).is_visible(), "the names stay hidden until asked for"
    social.nth(1).hover()
    page.wait_for_function("() => getComputedStyle(document.querySelectorAll('.foot-tip')[1]).opacity === '1'")
    page.mouse.move(0, 0)
    page.locator(".foot a[href='/safety/']").focus()
    page.keyboard.press("Shift+Tab")                   # back onto GitHub, from the keyboard
    page.wait_for_function("() => document.activeElement.matches('.foot-hexes a:last-child') && getComputedStyle(document.activeElement.querySelector('.foot-tip')).opacity === '1'")
    tip, foot = page.locator(".foot-hexes a:last-child .foot-tip").bounding_box(), page.locator(".foot").bounding_box()
    assert tip["x"] + tip["width"] <= foot["x"] + foot["width"], "the last name doesn't run past the footer"


def t_idea_pages_gather_missions_and_link_both_ways(site, catalog):
    kids = [m for m in catalog["missions"] if "kids" in (m.get("who") or [])]
    page = site.home()
    assert page.title().startswith("AmbleBee: Date Ideas"), "the home page has a searchable title"
    page.locator(".browse-vibes a[href='/kid-friendly-adventures/']").click()   # Browse by vibe, from home
    page.wait_for_selector("h1")
    assert page.inner_text("h1") == "Kid-Friendly Adventures"
    assert page.locator(".card").count() == len(kids)
    assert f"{len(kids)} ideas" in page.inner_text("main")
    assert page.locator(".ideas-more a[href='/kid-friendly-adventures/']").count() == 0, "no link to itself"
    page = site.open(f"/missions/{kids[0]['id']}/")                                 # and back from the mission
    assert page.locator(".also-in a[href='/kid-friendly-adventures/']").count() == 1
    page = site.open("/search/")
    assert page.locator(".ideas a").count() >= 4
    page = site.home()
    page.click("#roll-btn")                                                        # leaving a mission restores the title
    page.wait_for_selector("#reveal-title")
    page.go_back()
    page.wait_for_function("document.title.startsWith('AmbleBee: Date Ideas')")


def t_faq_questions_open_and_search_filters_them(site, catalog):
    page = site.open("/faq/")
    page.wait_for_selector(".faq-search", state="visible")
    total = page.locator(".faq-item").count()
    assert total >= 10 and page.locator(".faq-item[open]").count() == 0, "every question starts closed"
    page.click("#cost summary")
    assert page.locator("#cost[open]").count() == 1 and page.is_visible("#cost .faq-a"), "clicking a question opens its answer"
    page.hover("#cost summary")   # a tapped question stays hovered on phones; its background once covered the ring's top edge
    ring = page.eval_on_selector("#cost", "e => { const c = getComputedStyle(e); return [c.borderTopWidth, c.borderTopColor, c.borderBottomColor] }")
    assert ring[0] != "0px" and ring[1] == ring[2] and ring[1] not in ("rgba(0, 0, 0, 0)", "transparent"), f"an open question has a ring all the way round: {ring}"
    page.fill("#faq-q", "credit")
    assert page.locator(".faq-item:not([hidden])").count() == 1 and page.locator("#credit[open]").count() == 1
    assert "1 answer matches" in page.inner_text(".faq-count")
    assert not page.is_visible("#using"), "a section with no matches is hidden"
    page.fill("#faq-q", "price")   # a word that's not in the text, only in its extra search words
    assert page.locator("#cost:not([hidden])").count() == 1
    page.fill("#faq-q", "Don’t hear")   # a curly apostrophe still matches "don't"
    assert page.locator("#reply:not([hidden])").count() == 1
    page.fill("#faq-q", "del")          # half a word is enough
    assert page.locator("#delete:not([hidden])").count() == 1
    page.fill("#faq-q", "zzzz")
    assert page.locator(".faq-item:not([hidden])").count() == 0 and page.is_visible(".faq-none") and "zzzz" in page.inner_text(".faq-none")
    page.press("#faq-q", "Escape")
    assert page.locator(".faq-item:not([hidden])").count() == total and not page.is_visible(".faq-none")
    assert page.locator("#cost[open]").count() == 1 and page.locator("#credit[open]").count() == 0, "clearing puts back what was open"
    page = site.open("/faq/#statuses")
    page.wait_for_selector("#statuses[open]")
    assert "Working on it" in page.inner_text("#statuses .faq-a"), "a link to one answer opens it"
    page = site.open("/faq/?q=delete")
    page.wait_for_selector("#delete[open]")
    assert page.input_value("#faq-q") == "delete"


def t_built_pages_load(site, catalog):
    mission = catalog["missions"][-1]
    for path in ("/roadmap.html", "/search/", f"/packs/{mission['pack']}/", f"/missions/{mission['id']}/",
                 "/about/", "/safety/", "/privacy/", "/faq/", "/contact/", "/rainy-day-date-ideas/", "/at-home-date-ideas/",
                 "/free-date-ideas/", "/kid-friendly-adventures/"):
        page = site.open(path)
        page.wait_for_selector("h1")
    page = site.open("/faq/")
    data = json.loads(page.inner_text('script[type="application/ld+json"]'))
    assert data["@type"] == "FAQPage" and len(data["mainEntity"]) >= 10, "the FAQ is marked up for search"
    assert page.locator('nav .menu-panel a[href="/faq/"]').count() == 1, "the FAQ is in the More menu"
    assert site.open("/contact/").locator('a[href="/faq/"]').count() >= 1, "the contact page points to the FAQ"
    page = site.open(f"/missions/{mission['id']}/")
    assert mission["name"] in page.inner_text("h1")
    assert all("about" not in m for m in catalog["missions"]), "a mission's about is for its web page, never catalog.json"
    sys.path.insert(0, str(ROOT / "tools"))
    from missions_lib import load_catalog
    live_ids = {m["id"] for m in catalog["missions"]}
    with_about = next((m for m in load_catalog(ROOT / "missions")[2] if m.get("about") and m["id"] in live_ids), None)
    if with_about:   # ...but it does show on the mission's own page
        about = site.open(f"/missions/{with_about['id']}/").locator(".mission-about")
        assert about.count() == 1 and about.locator("p").count() >= 1, "the about text should show on the mission page"
        assert about.locator(".about-icon svg").count() == 1, "the about card has its open-book badge"
    linked = next(((m, t) for m in load_catalog(ROOT / "missions")[2] if m["id"] in live_ids
                   for t in re.findall(r"\[\[([a-z0-9-]+)\]\]", str(m.get("about") or "")) if t in live_ids), None)
    if linked:   # [[mission-id]] in an about becomes a link to that mission, showing its name
        m, target = linked
        link = site.open(f"/missions/{m['id']}/").locator(f'.mission-about a[href="/missions/{target}/"]')
        name = next(x["name"] for x in catalog["missions"] if x["id"] == target)
        assert link.count() >= 1 and link.first.inner_text() == name
    page = site.open(f"/missions/{mission['id']}/")
    welcome = page.locator(".welcome")   # first-time visitors from Google learn what AmbleBee is
    assert "New to AmbleBee?" in welcome.inner_text() and welcome.locator('a[href="/"]').count() == 1
    assert welcome.locator(".ideas a").count() >= 1
    page.evaluate("localStorage.setItem('amble.used', '1')")      # opened a mission before: no intro
    page.reload()
    assert page.locator(".welcome").count() == 0, "returning visitors shouldn't see the New to AmbleBee box"
    page = site.open(f"/missions/{mission['id']}/")
    for _ in range(3):                                            # a few pages in, without opening a mission
        page.reload()
    assert page.locator(".welcome").count() == 0, "the intro should go after a few pages"
    raw = page.evaluate("fetch(location.href).then((r) => r.text())")
    assert "New to AmbleBee?" in raw, "search engines still get the box in the page itself"
    checked = next((m for m in catalog["missions"] if m.get("checked")), None)
    if checked:   # the "Checked November 2026" line, on the mission's page and in the popup
        page = site.open(f"/missions/{checked['id']}/")
        assert re.match(r"Checked [A-Z][a-z]+ 20\d\d$", page.inner_text(".ticket .checked").strip())
        page = site.home()
        page.goto(site.base + "/#mission=" + checked["full_id"].replace("/", "%2F") + "&from=page")
        page.wait_for_selector("#reveal-title")
        assert page.inner_text(".ticket .checked").strip() == site.open(f"/missions/{checked['id']}/").inner_text(".ticket .checked").strip()
    page = site.open(f"/missions/{mission['id']}/")
    for path in (f"/missions/{mission['id']}/", f"/packs/{mission['pack']}/", "/free-date-ideas/", "/about/", "/roadmap.html"):   # each has its share card
        card = site.open(path).get_attribute('meta[property="og:image"]', "content")
        assert "/cards/" in card and "?v=" in card, f"{path} has no share card of its own"
        r = page.request.get(site.base + card.split("amblebee.com", 1)[1])
        assert r.ok and r.headers["content-type"] == "image/png", f"{path}: its share card is missing"
    assert page.locator(".report a").count() == 1
    assert page.locator("a[href^='mailto:']").count() == 0
    page = site.open("/contact/")
    assert page.locator("a[href='mailto:staff@amblebee.com']").count() >= 1, "email stays as the fallback"


def t_suggest_page_offers_both_ways(site, catalog):
    # old /suggest/ links land on Contribute. A plain page: the instant redirect cuts off the font downloads,
    # which Firefox reports as errors, so the redirect is checked without collecting page errors
    old = site.browser.new_page()
    old.goto(site.base + "/suggest/")
    old.wait_for_url(re.compile(r".*/contribute/#suggest$"))
    old.close()
    page = site.open("/contribute/")
    assert page.locator(".suggest-paths a[href='/suggest/idea/']").count() == 1
    assert page.locator(".suggest-paths a[href='/suggest/mission/']").count() == 1
    text = page.inner_text(".suggest-paths")
    assert "takes us longer" in text and "Helps us most" in text and "goes live sooner" in text, "each way says what it means for us"


def t_suggest_form_sends_and_keeps_the_status_link(site, catalog):
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-form .err")
    assert page.get_attribute("#idea-title", "aria-invalid") == "true", "a missing title is pointed out"
    page.fill("#idea-title", "Tide pools at Haystack Rock")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    assert "first name and last initial" in page.inner_text("#idea-name-hint").lower()
    page.fill("#idea-name", "sam rivera")
    page.check("input[name=credit]")
    assert page.input_value("#idea-name") == "Sam R.", "a full name is shortened to a first name and last initial"
    page.fill("#idea-email", "sam@example.com")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    note = page.inner_text(".intake-done .spam-note")
    assert "sam@example.com" in note and "spam folder" in note, "the thank-you says where the email went"
    assert page.input_value(".intake-done .link-box") == "https://amblebee.com/status/#tok123"
    path, sent = site.intake.posts[-1]
    assert path == "/submit/idea" and sent["credit"] is True and sent["website"] == "" and sent["elapsed_ms"] > 0
    assert sent["name"] == "Sam R."
    page.reload()
    page.wait_for_selector(".intake-mine li a")
    assert page.inner_text(".intake-mine li a") == "Tide pools at Haystack Rock", "the link is kept under Your submissions"
    card = page.evaluate("(() => { const s = getComputedStyle(document.querySelector('.intake-mine')); return [s.boxShadow, s.paddingLeft]; })()")
    assert card[0] != "none" and card[1] != "0px", "Your submissions sits in a card"
    assert page.input_value("#idea-title") == "", "a sent suggestion doesn't come back as a draft"


def t_builder_walks_through_and_sends(site, catalog):
    page = site.open("/suggest/mission/", PHONE)
    page.wait_for_selector(".builder-panel h2")
    assert not page.locator(".builder-back").is_visible(), "no Back on the first step"
    page.click(".builder-next")                                        # nothing filled in: it says what's missing
    page.wait_for_selector(".builder-panel .err")
    named = page.evaluate("""() => { const g = document.getElementById('b-mode'), l = document.getElementById(g.getAttribute('aria-labelledby'));
      return [g.getAttribute('role'), l && l.textContent, g.getAttribute('aria-describedby')]; }""")
    assert named == ["radiogroup", "Date or adventure?", "err-mode"], f"the choice group is named and points at its error: {named}"
    page.select_option("#b-pack", "oregon")
    page.fill("#b-name", "Tide Pools at Haystack Rock")
    page.focus("#b-mode input[value=adventure]")
    page.keyboard.press("Space")                                       # from the keyboard: Who else appears, focus stays put
    page.wait_for_selector("#b-who")
    assert page.evaluate("document.activeElement.matches('#b-mode input[value=adventure]')"), "focus stays on the choice just made"
    page.click("#b-mode label:has-text('Date or adventure')")
    page.click("#b-who label:has-text('kids')")
    page.click(".builder-next")
    page.wait_for_selector("#b-place_name")                             # Oregon needs a place
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=place_name] .err")
    page.fill("#b-place_name", "Haystack Rock")
    page.fill("#b-coords", "45.88456, -123.96875")
    assert "Right-click" in page.inner_text(".field[data-field=coords] .tip"), "each field has its tip"
    page.click(".builder-next")
    page.wait_for_selector("#b-short")
    page.fill("#b-short", "Find three kinds of sea stars at low tide.")
    page.fill("#b-description", "Go at low tide, hold hands and find three kinds of sea stars.")
    page.fill("#b-for_kids", "Find a crab hiding in the rocks!")
    page.fill("#b-kids_steps", "Something orange")
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=description] .err")      # couple words on a mission kids can come on
    page.fill("#b-description", "Go at low tide and find three kinds of sea stars, then photograph the biggest one with the rock behind it.")
    page.click(".builder-next")
    page.wait_for_selector("#b-duration")
    page.focus("#b-gear-items input[value=headlamps]")
    page.keyboard.press("Space")
    page.wait_for_selector(".gear-row select")
    assert page.evaluate("document.activeElement.matches('#b-gear-items input[value=headlamps]:checked')"), "ticking gear keeps focus"
    page.select_option(".gear-row select", "on-site")
    page.click(".builder-next")
    page.wait_for_selector("#b-themes")
    page.click("#b-themes label:has-text('Beaches & coast')")
    page.click("#b-themes label:has-text('Wine, beer & cocktails')")
    page.click(".builder-next")
    page.wait_for_selector(".field[data-field=themes] .err")           # no drinks when kids can come
    page.click("#b-themes label:has-text('Wine, beer & cocktails')")
    page.click(".builder-next")
    page.wait_for_selector("#b-about")
    page.reload()                                                       # answers survive a reload, on the same step
    page.wait_for_selector("#b-about")
    page.click(".builder-next")
    page.fill("#b-email", "sam@example.com")
    page.click(".builder-next")
    page.wait_for_selector(".review-part")
    review = page.inner_text(".builder-panel")
    assert "Haystack Rock" in review and "headlamps" in review and "spam folder" in review
    page.click(".builder-next")                                         # Send my mission
    page.wait_for_selector(".intake-done .link-box")
    path, sent = site.intake.posts[-1]
    m = sent["mission"]
    assert path == "/submit/mission" and m["pack"] == "oregon" and m["who"] == ["kids"] and m["gear"] == [{"item": "headlamps", "rent": "on-site"}]
    assert m["themes"] == ["beach"] and m["season"] == "any" and m["place"]["coords"] == "45.88456, -123.96875" and sent["email"] == "sam@example.com"
    assert "spam folder" in page.inner_text(".intake-done .spam-note")
    page.goto(site.base + "/suggest/mission/")
    page.wait_for_selector(".builder-panel h2")
    assert page.input_value("#b-name") == "", "a sent mission doesn't come back as a draft"


def t_report_from_a_mission_fills_it_in(site, catalog):
    mission = catalog["missions"][0]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".report a")
    page.wait_for_selector(".intake-form", state="visible")
    assert mission["name"] in page.inner_text(".report-about"), "the report names its mission"
    page.fill("#report-body", "The parking lot is closed for the winter.")
    page.check("input[name=follow]")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    path, sent = site.intake.posts[-1]
    assert path == "/report" and sent["mission_id"] == mission["id"] and sent["follow"] is True
    ticket = site.home()
    ticket.click("#roll-btn")
    ticket.wait_for_selector("#reveal-title")
    href = ticket.get_attribute("#reveal .report a", "href")
    assert href.startswith("/report/?id="), "a picked mission links to the report page too"


def t_contact_form_sends_and_keeps_a_draft(site, catalog):
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#contact-name", "Riley")
    page.fill("#contact-message", "Any plans for a Montana pack?")
    page.reload()                                                     # typing survives a reload
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-message") == "Any plans for a Montana pack?"
    page.fill("#contact-email", "riley@example.com")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector("#contact-subject[aria-invalid=true], .form-status.bad")   # the subject is required
    page.fill("#contact-subject", "A Montana pack?")
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done h2")
    assert "token" not in json.dumps(site.intake.posts[-1][1])
    assert page.input_value(".intake-done .link-box") == "https://amblebee.com/status/#msg123", "a private link to the conversation"
    assert "riley@example.com" in page.inner_text(".intake-done .spam-note") and "spam" in page.inner_text(".intake-done .spam-note")
    assert page.inner_text(".intake-mine li a") == "A Montana pack?" and "Message" in page.inner_text(".intake-mine li small")


def t_forms_say_when_the_mailbox_is_closed(site, catalog):
    site.intake.mode = "paused"                       # switched off on purpose: closed, and no backup
    for path in ("/suggest/idea/", "/suggest/mission/", "/report/", "/contact/"):
        page = site.open(path)
        page.wait_for_selector(".intake-down", state="visible")
        assert not page.is_visible(".intake-form, .builder-form") and not page.is_visible(".intake-backup"), f"{path} paused must stay closed"
    site.intake.mode = "down"                         # server unreachable: the Google Form backups
    for path in ("/suggest/idea/", "/suggest/mission/"):
        page = site.open(path)
        page.wait_for_selector(".intake-backup", state="visible")
        assert page.get_attribute(".backup-link", "href").startswith("https://forms.gle/"), path
    mission = catalog["missions"][0]
    page = site.open(f"/report/?id={mission['id']}&name={mission['name']}")
    page.wait_for_selector(".intake-backup", state="visible")
    href = page.get_attribute(".backup-link", "href")
    assert "docs.google.com/forms" in href and f"entry.872618061={mission['id']}" in href, "the backup report keeps the mission"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-down", state="visible")   # contact has no Google Form: email instead
    site.intake.mode = "up"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")       # the health check has had its "up" answer
    site.intake.mode = "down"                                     # only now: switched any sooner, a late health check sees "down"
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.click(".intake-form button[type=submit]")                # the server vanishes mid-send
    page.wait_for_selector(".form-status.bad a")
    assert "forms.gle" in page.get_attribute(".form-status.bad a", "href"), "a failed send offers the backup too"
    assert page.input_value("#idea-title") == "Tide pools", "and nothing typed is lost"
    site.intake.mode = "up"


def t_status_page_shows_where_it_is(site, catalog):
    page = site.open("/status/#tok123")
    page.wait_for_selector(".status-card")
    assert page.inner_text(".status-headline") == "In review"
    assert page.locator(".steps li.done").count() == 1 and page.locator(".steps li.now").count() == 1
    assert "Nov 12" in page.inner_text(".steps li.done") and "Nov 14" in page.inner_text(".steps li.now"), "each step reached shows its date"
    assert page.locator(".steps li:not(.done):not(.now) .step-date").count() == 0, "steps not reached yet have no date"
    assert "What's happened so far" in page.inner_text(".status-view") and page.locator(".status-history li").count() == 2
    assert "November 14, 2026" in page.inner_text(".status-history li:last-child")
    page = site.open("/status/#nope")
    page.wait_for_selector(".status-view h2")
    assert "couldn't find" in page.inner_text(".status-view h2")
    page = site.open("/status/")
    page.fill("#status-link", "https://amblebee.com/status/#tok123")
    page.click(".link-form button")
    page.wait_for_selector(".status-card")
    for path in ("/status/", "/report/"):
        assert site.open(path).locator('meta[name="robots"][content="noindex"]').count() == 1, f"{path} stays out of search"
    for path in ("/suggest/idea/", "/suggest/mission/"):
        assert site.open(path).locator('meta[name="robots"]').count() == 0, f"{path} can be found in search"


def t_status_page_shows_a_contact_conversation_and_takes_a_reply(site, catalog):
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-thread")
    assert page.inner_text(".status-headline") == "We wrote back"
    assert page.locator(".status-thread li").count() == 2 and page.locator(".status-thread li.us").count() == 1
    assert "Any favorite spots?" in page.inner_text(".status-thread li.us")
    hints = page.inner_text(".status-answer")
    assert "closes on December 13, 2026" in hints and "waiting to hear from you" in hints
    assert "not by email" in hints, "it says to reply here, not by email"
    page.fill("#status-answer", "Glacier, for sure.")
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][0] == "/status/msg123/reply" and site.intake.posts[-1][1]["message"] == "Glacier, for sure."
    assert re.fullmatch(r"[A-Za-z0-9_-]{16,64}", site.intake.posts[-1][1]["request_id"]), "a reply carries a request ID (WEB-39)"
    assert page.locator(".status-thread li").count() == 3 and "Glacier, for sure." in page.inner_text(".status-thread li:last-child")
    assert page.inner_text(".status-headline") == "Received"
    assert page.locator(".status-answer").count() == 1, "they can write again"
    del site.intake.thread[2:]


def t_a_contact_conversation_can_be_closed_from_the_page_or_an_email(site, catalog):
    site.intake.closed = False
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-close button")
    assert page.locator(".status-closeask").count() == 0, "no question unless the email's Close button was used"
    page.click(".status-close button")
    page.wait_for_function("() => document.querySelector('.status-headline') && document.querySelector('.status-headline').textContent === 'Closed'")
    assert site.intake.posts[-1][0] == "/status/msg123/close"
    assert "Closed. Thanks" in page.inner_text(".status-thanks")
    assert page.locator(".status-close").count() == 0 and page.locator(".status-answer").count() == 1, "closed, but they can still write"

    site.intake.closed = False   # the Close button in an email: the page asks first
    before = len(site.intake.posts)
    page = site.open("/status/#msg123&close")
    page.wait_for_selector(".status-closeask")
    assert len(site.intake.posts) == before and not site.intake.closed, "opening the link doesn't close anything by itself"
    assert page.locator(".status-thread li").count() == 2, "the conversation is there to read first"
    page.click(".status-closeask-actions button:has-text('Keep it open')")
    page.wait_for_selector(".status-close button")
    assert page.locator(".status-closeask").count() == 0 and not site.intake.closed
    assert page.evaluate("location.hash") == "#msg123", "the close request is dropped from the address"
    page = site.open("/status/#msg123&close")
    page.click(".status-closeask-actions button:has-text('Yes, close it')")
    page.wait_for_selector(".status-thanks")
    assert site.intake.closed and page.inner_text(".status-headline") == "Closed"
    assert page.evaluate("location.hash") == "#msg123"
    site.intake.closed = False


def t_status_page_asks_a_question_and_takes_the_answer(site, catalog):
    site.intake.answered = False
    page = site.open("/status/#ask123")
    page.wait_for_selector(".status-answer")
    assert page.inner_text(".status-headline") == "We have a question"
    assert page.inner_text(".status-question") == "Which bridge do you start at?"
    assert page.locator(".steps li.now").count() == 1 and page.inner_text(".steps li.now").startswith("working"), \
        "while a question waits, the progress steps still show where it'll go back to"
    assert "December 12, 2026" in page.inner_text(".status-answer .hint"), "it says when to answer by"
    page.click(".status-answer button[type=submit]")
    assert page.get_attribute("#status-answer", "aria-invalid") == "true", "an empty answer is pointed out"
    assert not site.intake.answered
    page.fill("#status-answer", "The red one on Mill Road.")
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][0] == "/status/ask123/reply" and site.intake.posts[-1][1]["message"] == "The red one on Mill Road."
    assert page.inner_text(".status-headline") == "Working on it", "it carries on from where it was"
    assert page.locator(".status-answer").count() == 0, "the question is gone once it's answered"

# ---- Mark done, Your missions and backups (site/js/done.js, site/js/me.js) ----
def mark(page, within=""):
    """Press Mark done, and answer "Not now" if it asks "Start a free profile?" (after one Not now it stops asking)."""
    page.click((within + " " if within else "") + ".done-mark")
    if page.locator(".profile-dlg[open]").count():
        page.click(".profile-dlg .profile-later")
        page.wait_for_selector(".profile-dlg[open]", state="detached")


def use_local(page):
    """This browser picked "Use local for now" (site/js/me.js), so an empty /me/ is the normal profile, not the full page."""
    page.evaluate("localStorage.setItem('amble.local', '1')")


def give_profile(site, page):
    """This browser gets a profile on FakeIntake (Settings only shows its other sections with one). Reloads the page."""
    key = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    site.intake.profiles[key] = {"done": {}, "removed": [], "prefs": None, "email": False, "vault": {"wk": None, "we": None, "salt": None}}
    page.evaluate("k => localStorage.setItem('amble.profile', JSON.stringify({ key: k, since: null, email: false, last: 0 }))", key)
    page.reload()
    # Let the first sync and the notes key (/profile/vault) finish before the test moves on: a request cut off by
    # leaving the page is reported as an error in WebKit. Pages that don't sync just go on after 5 seconds.
    try:
        page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }",
                               timeout=5000)
    except PlaywrightTimeout:
        pass
    return key
def t_mark_done_keeps_the_mission_and_how_it_went(site, catalog):
    mission = catalog["missions"][0]
    path = f"/missions/{mission['id']}/"
    page = site.open(path)
    mark(page)
    assert "Done" in page.inner_text(".done-head")
    assert page.locator(".done-now").count() == 1 and page.locator("details.done-entry").count() == 0, "one time: the tray, no rows"
    assert page.evaluate("document.activeElement.classList.contains('done-head')"), "focus lands on Done, ready for how it went"
    assert page.locator(".done-title .done-day input[type=date]").count() == 1, "the day sits in the title line"
    assert page.evaluate("document.querySelector('.done-day input').labels[0].textContent") == "Day you did it", "and keeps its label"
    assert page.locator(".done-title .pc-open").count() == 1 and page.locator(".done-foot .done-remove").count() == 1
    page.click('[data-rate="up"]')
    assert page.get_attribute('[data-rate="up"]', "aria-pressed") == "true"
    page.fill(".done-note textarea", "Best sandwich of the year.")
    page.locator(".done-note textarea").blur()
    page.reload()
    page.wait_for_selector(".done-head")
    assert page.get_attribute('[data-rate="up"]', "aria-pressed") == "true", "the rating survives a reload"
    assert page.input_value(".done-note textarea") == "Best sandwich of the year.", "and so does the note"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li")
    row = page.locator(".me-list li").first
    assert mission["name"] in row.inner_text() and "Loved it" in row.inner_text()
    assert "Best sandwich of the year." in row.inner_text()
    page.goto(site.base + path)
    page.click(".done-remove")
    sure = page.inner_text(".done-remove-sure")
    assert "takes back" in sure and "First Steps" in sure and "comes back if you mark it done again" in sure.replace("They come", "It comes"), sure
    page.click(".done-remove-keep")
    assert page.locator(".done-now").count() == 1, "Keep it keeps it"
    page.click(".done-remove")
    page.click(".done-remove-yes")
    page.wait_for_selector(".done-lead")
    page.wait_for_function("() => [...document.querySelectorAll('.done-box .sr')].some(e => e.textContent.includes('taken back too'))")   # and says so
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-welcome")                     # nothing left on this device and no profile: the full page
    use_local(page)
    page.reload()
    page.wait_for_selector("text=Nothing marked done yet")


def t_done_again_counts_and_the_day_can_change(site, catalog):
    mission = catalog["missions"][1]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.fill('.done-box input[type="date"]', "2025-06-01")
    page.wait_for_function("() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at.startsWith('2025-06-01')")
    assert page.input_value(".done-day input") == "2025-06-01"
    assert page.inner_text(".done-mark") == "Mark done again", "the done button stays, for next time"
    assert "null" not in page.inner_text(".done-box"), "no stray null"
    mark(page)
    page.wait_for_selector(".done-times")
    assert "2 times" in page.inner_text(".done-head")
    assert page.locator(".done-now").count() == 1 and page.locator(".done-older details.done-entry:not([open])").count() == 1, \
        "the newest is the tray, the earlier time a collapsed row under it"
    assert page.inner_text(".done-older summary").startswith("Done June 1, 2025"), "newest first"
    page.click(".done-older summary")
    assert page.input_value(".done-older input[type=date]") == "2025-06-01", "the row opens to its own day"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    chip = page.locator(f'a.card[href="/missions/{mission["id"]}/"] .done-chip')
    chip.wait_for()
    assert "Done ×2" in chip.inner_text(), "cards of missions you've done say so"
    assert page.locator(".card .done-chip").count() == 1
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li")
    assert page.locator(".me-list li").count() == 2
    assert "1 mission done" in page.inner_text("#me-done-title")
    assert "since Jun 1, 2025" in page.inner_text(".me-done .hint")


def t_not_for_us_is_never_picked(site, catalog):
    ids = [m["full_id"] for m in catalog["missions"]]
    keep = next(m for m in catalog["missions"] if m["pack"] == "anywhere")   # with no ZIP set, a roll deals from Anywhere
    hidden = [i for i in ids if i != keep["full_id"]]
    page = site.open("/missions/" + keep["id"] + "/")
    page.evaluate("h => localStorage.setItem('amble.done', JSON.stringify({v: 1, done: [], hidden: h}))", hidden)
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert page.inner_text("#reveal-title") == keep["name"], "only the mission that isn't hidden can be picked"
    assert page.locator("#reveal-done .done-mark").count() == 1, "Mark done is under a picked mission too"
    mark(page, '#reveal-done')
    page.wait_for_selector("#reveal-done .done-head")


def t_marking_one_down_offers_not_for_us(site, catalog):
    mission = catalog["missions"][2]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    assert page.locator('.done-box label.check:has-text("Not for us")').count() == 0
    page.click('[data-rate="down"]')
    page.check('.done-box label.check:has-text("Not for us") input')
    page.goto(site.base + f"/packs/{mission['pack']}/")
    card = page.locator(f'a.card[href="/missions/{mission["id"]}/"]')
    page.wait_for_selector(f'a.card.is-skipped[href="/missions/{mission["id"]}/"]')
    assert float(card.evaluate("a => getComputedStyle(a).opacity")) < 0.7, "Not for us missions are faded"
    assert page.locator("a.card.is-skipped").count() == 1, "only that one, and it keeps its place"
    assert card.locator(".skip-chip").inner_text() == "Not for us"
    page.goto(site.base + "/me/settings/")
    assert page.locator(".me-hidden").count() == 0, "without a profile, Settings is only Your profile"
    give_profile(site, page)
    page.wait_for_selector(".me-hidden .me-list li")
    page.click('.me-hidden button:has-text("Show it again")')
    page.wait_for_selector(".me-hidden .me-list", state="detached")
    assert "Not really" in page.inner_text(".me-hidden"), "with nothing set aside, it says how to set one aside"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    page.wait_for_selector(f'a.card[href="/missions/{mission["id"]}/"] .done-chip')
    assert page.locator("a.card.is-skipped, .card .skip-chip").count() == 0, "Show it again brings it back to full colour"


def t_not_for_us_button_on_a_mission(site, catalog):
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    btn = page.locator(".ticket .skip-btn")
    assert btn.inner_text() == "Not for us" and btn.get_attribute("aria-pressed") == "false"
    assert page.evaluate("getComputedStyle(document.querySelector('.ticket .skip-btn')).boxShadow").count("inset") == 1, "outlined"
    assert page.locator(".ticket-foot .report").count() == 1, "it sits with Report a problem"
    btn.click()
    assert btn.get_attribute("aria-pressed") == "true", "no need to mark it done first"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).hidden") == [mission["full_id"]]
    assert page.locator(".done-entry").count() == 0, "and it isn't marked done"
    page.goto(site.base + f"/packs/{mission['pack']}/")
    page.wait_for_selector(f'a.card.is-skipped[href="/missions/{mission["id"]}/"]')
    page.goto(site.base + f"/missions/{mission['id']}/")
    page.click(".ticket .skip-btn")
    assert page.get_attribute(".ticket .skip-btn", "aria-pressed") == "false", "tapping again brings it back"
    home = site.home()
    home.click("#roll-btn")
    home.wait_for_selector("#reveal-title")
    assert home.locator(".reveal .skip-btn, #reveal-slot .skip-btn").count() == 1, "a picked mission has it too"

def t_save_for_later_star_on_a_mission(site, catalog):
    """The gold star beside Not for us saves a mission for later (a plan with no day), says so in a line under the row,
    shows a Saved chip on its card, and gives way to Not for us (and back)."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    x, star = page.locator(".ticket .skip-btn"), page.locator(".ticket .want-btn")
    assert star.inner_text() == "Save for later" and star.get_attribute("aria-pressed") == "false"
    assert star.get_attribute("title") and x.get_attribute("title"), "both have a hover hint"
    xb, sb = x.bounding_box(), star.bounding_box()
    assert xb["x"] < sb["x"] and abs(xb["y"] - sb["y"]) < 4, "the star sits just right of the X"
    star.click()
    assert star.get_attribute("aria-pressed") == "true"
    assert "Saved for later" in page.inner_text(".ticket .marks-say"), "it says what it did, on desktop too"
    assert page.get_attribute(".ticket .marks-say a", "href") == "/me/saved/"
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["day"] == "" and plans[0]["name"] == mission["name"], plans
    page.goto(site.base + f"/packs/{mission['pack']}/")
    chip = page.locator(f'a.card[href="/missions/{mission["id"]}/"] .want-chip')
    chip.wait_for()
    assert "Saved" in chip.inner_text()
    page.goto(site.base + f"/missions/{mission['id']}/")
    page.click(".ticket .skip-btn")
    assert page.get_attribute(".ticket .want-btn", "aria-pressed") == "false", "Not for us takes it off Saved for later"
    assert page.evaluate("AmbleDone.plans().length") == 0
    assert "Not for us" in page.inner_text(".ticket .marks-say")
    page.click(".ticket .want-btn")
    assert page.get_attribute(".ticket .skip-btn", "aria-pressed") == "false", "and saving it brings it back"
    page.click(".ticket .want-btn")
    assert page.evaluate("AmbleDone.plans().length") == 0 and "Taken off" in page.inner_text(".ticket .marks-say")
    # phones: icons only, the words still read aloud
    phone = site.open(f"/missions/{mission['id']}/", viewport=PHONE)
    lbl = phone.locator(".ticket .want-btn .mark-lbl")
    assert lbl.bounding_box()["width"] <= 1 and phone.locator(".ticket .want-btn").bounding_box()["width"] >= 44
    phone.click(".ticket .want-btn")
    assert phone.is_visible(".ticket .marks-say") and "Saved" in phone.inner_text(".ticket .marks-say")


def t_planned_chip_on_cards_and_saved_for_later_isnt_planned_ahead(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/packs/{m['pack']}/")
    put_plan(page, m, 2, 0)
    page.reload()
    chip = page.locator(f'a.card[href="/missions/{m["id"]}/"] .planned-chip')
    chip.wait_for()
    assert chip.inner_text().startswith("Planned ") and page.locator(f'a.card[href="/missions/{m["id"]}/"] .want-chip').count() == 0
    # a mission saved for later days ago, then done: the save clears, but it isn't Planned Ahead (that needs a day)
    other = catalog["missions"][5]
    page.goto(site.base + f"/missions/{other['id']}/")
    page.click(".ticket .want-btn")
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('amble.done')); const t = new Date(); t.setDate(t.getDate() - 5);
                             st.plans.forEach(p => { if (p.day === '') { p.added_at = t.toISOString(); p.updated_at = t.toISOString(); } });
                             localStorage.setItem('amble.done', JSON.stringify(st)); }""")
    c = page.evaluate("i => AmbleDone.add({ mission: i.full_id, slug: i.id, name: i.name })", other)
    assert c["via"] is None and not page.evaluate("AmbleDone.wanted(%s)" % json.dumps(other["full_id"]))
    assert not any(s["id"] == "planned-ahead" for s in page.evaluate("AmbleStamps.earned()"))


# ---- free profiles (site/js/profile.js), against FakeIntake ----
def done_list(page, ids):
    """This browser has done these missions (full ids), as if marked done."""
    page.evaluate("ids => localStorage.setItem('amble.done', JSON.stringify({v: 1, hidden: [], "
                  "done: ids.map(i => ({mission: i, done_at: '2026-11-01T18:00:00Z'}))}))", ids)


def t_rolls_skip_a_look_alike(site, catalog):
    """Adam rolled the Oregon Symphony, then Dress-Up Orchestra Night. The next roll skips a mission too much like
    the one just shown (it goes back to the bottom of the deck), and still deals when only look-alikes are left."""
    page = site.open("/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    r = page.evaluate("""() => {
      const by = (id) => S.missions.find((m) => m.full_id === id);
      const sym = by("amblebee/oregon-symphony-night"), orch = by("amblebee/dress-up-orchestra-night");
      const out = { known: !!(sym && orch) && tooAlike(sym, orch) && tooAlike(orch, sym) };
      const all = pool();
      let a = null, b = null;
      for (const x of all) { for (const y of all) { if (!a && x !== y && tooAlike(x, y)) { a = x; b = y; } } }
      if (!a) return out;
      const c = all.find((x) => x !== a && x !== b && !tooAlike(a, x));
      S.current = a;
      saveDeck({ key: deckFor(readFilters()), order: [b.full_id, c.full_id], pos: 0 });
      const picked = pickMission();
      out.pair = true; out.skipped = picked.full_id !== b.full_id && !tooAlike(a, picked);
      out.stillThere = loadDeck().order.includes(b.full_id);
      return out;
    }""")
    assert r["known"], "the two symphony missions count as look-alikes"
    assert r.get("pair"), "the Anywhere pack has at least one look-alike pair to test with"
    assert r["skipped"] and r["stillThere"], r


def t_rolls_pick_something_new_until_asked(site, catalog):
    anywhere = [m for m in catalog["missions"] if m["pack"] == "anywhere"]   # with no ZIP set, a roll deals from Anywhere
    keep = anywhere[0]
    page = site.open("/missions/" + keep["id"] + "/")
    done_list(page, [m["full_id"] for m in anywhere[1:]])
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    for _ in range(3):
        page.wait_for_selector("#reveal-title")
        assert page.inner_text("#reveal-title") == keep["name"], "the one not done yet is picked"
        assert "haven't done" in page.inner_text("#reveal-fresh")
        page.click("#reveal-actions >> text=Open another")
    page.wait_for_selector("#reveal-title")
    page.click("#reveal-fresh >> text=Include them too")
    assert page.evaluate("localStorage.getItem('amble.roll.repeats')") == "1", "the choice is remembered"
    assert "including ones you've done" in page.inner_text("#reveal-fresh")
    names = set()
    for _ in range(12):
        page.click("#reveal-actions >> text=Open another")
        page.wait_for_selector("#reveal-title")
        names.add(page.inner_text("#reveal-title"))
    assert len(names) > 1, "with repeats on, done missions come up again"
    page.click("#reveal-fresh >> text=Only ones we haven't done")
    assert page.evaluate("localStorage.getItem('amble.roll.repeats')") is None
    # every one done: it says so, and still deals
    done_list(page, [m["full_id"] for m in anywhere])
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    page.click("#roll-btn")
    page.wait_for_selector("#reveal-title")
    assert "every mission that fits" in page.inner_text("#reveal-fresh")


def t_hide_ones_we_have_done_filter(site, catalog):
    page = site.home()
    more_filters(page)
    assert page.locator("#new-field").is_hidden(), "nothing done yet: no filter to show"
    done = catalog["missions"][0]
    done_list(page, [done["full_id"]])
    page.reload()
    page.wait_for_selector("#ticket-slot .env", state="attached")
    more_filters(page)
    page.select_option("#pack-select", "all")
    page.click("#new-field")
    page.wait_for_function("location.search.includes('new=1')")
    ids = page.evaluate("pool().map((m) => m.id)")
    assert len(ids) == len(catalog["missions"]) - 1 and done["id"] not in ids, "every mission but the done one"
    page.goto(site.base + "/?new=1")
    page.wait_for_selector("#ticket-slot .env", state="attached")
    assert page.is_checked("#f-new"), "the filter comes back from the address"


def t_mark_done_mentions_stamps_until_the_first(site, catalog):
    mission = catalog["missions"][0]
    page = site.open(f"/missions/{mission['id']}/")
    page.wait_for_selector(".done-mark")
    assert "collect stamps" in page.inner_text(".done-box")
    mark(page)
    page.reload()
    page.wait_for_selector(".done-head")
    other = catalog["missions"][1]
    page.goto(site.base + f"/missions/{other['id']}/")
    page.wait_for_selector(".done-mark")
    assert page.locator(".done-stamp-hint").count() == 0, "once a stamp is earned, the hint has done its job"


def t_no_recovery_email_warns_only_when_signing_out_and_masks_it(site, catalog):
    page = site.open("/me/")
    assert "has-profile" not in (page.get_attribute(".top .nav-profile", "class") or "")
    key = give_profile(site, page)
    page.wait_for_selector(".profile-bar.is-saved")
    assert "has-profile" in page.get_attribute(".top .nav-profile", "class"), "the header shows there's a profile"
    bar = page.inner_text(".profile-bar")
    assert "only way back in" not in bar and "Add an email" not in bar, "signed in is signed in: no nag on the bar (Max, Dec 2026)"
    assert page.locator(".profile-bar a, .profile-bar button").all_inner_texts() == ["Profile link and recovery", "Sign out"]
    page.click(".profile-bar .me-bar-out")
    page.wait_for_selector(".me-out-confirm")
    assert page.evaluate("document.activeElement.id") == "me-out-title", "focus moves to the confirm"
    assert page.get_attribute(".me-bar-out", "aria-expanded") == "true"
    text = page.inner_text(".me-out-confirm")
    assert "haven't added a recovery email" in text and page.is_visible(".me-out-copy"), "the warning lives only in the sign out confirm"
    assert "already sent stay counted" in text
    page.keyboard.press("Escape")
    assert page.locator(".me-out-confirm").count() == 0 and page.evaluate("document.activeElement.classList.contains('me-bar-out')")
    site.intake.profiles[key]["email"] = True
    page.evaluate("localStorage.setItem('amble.email', 'maxwell@example.com');"
                  "const p = JSON.parse(localStorage.getItem('amble.profile')); p.email = true;"
                  "localStorage.setItem('amble.profile', JSON.stringify(p))")
    page.reload()
    page.wait_for_selector(".profile-bar.is-saved")
    assert "null" not in page.inner_text(".profile-bar"), "no stray null"
    page.click(".profile-bar .me-bar-out")
    assert "recovery email" not in page.inner_text(".me-out-confirm") and page.locator(".me-out-copy").count() == 0, \
        "with a recovery email, no warning"
    page.click(".me-out-cancel")
    page.goto(site.base + "/me/settings/")
    page.wait_for_selector("label[for=me-email]")
    label = page.inner_text("label[for=me-email]")
    assert "m•••••l@e•••••e.com" in label and "maxwell" not in label, label
    page.goto(site.base + "/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-email") == "maxwell@example.com"
    assert page.locator(".filled-note").inner_text().endswith("Filled in from your profile")
    page.fill("#contact-email", "other@example.com")
    assert page.locator(".filled-note").count() == 0, "typed over: no longer from the profile"


def t_faq_explains_profiles_and_stamps(site, catalog):
    page = site.open("/faq/")
    for q in ("profile", "notes", "lost", "stamp-gone", "not-for-us"):
        assert page.locator(f"details#{q} summary").count() == 1, q


def t_mark_done_offers_a_free_profile_until_not_now(site, catalog):
    mission = catalog["missions"][5]
    before = len(site.intake.posts)
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")
    text = page.inner_text(".profile-dlg")
    assert "Marked done! Keep it safe?" in text and "no password" in text.lower(), text
    assert "only keep your mission log" in text.lower() and "notes you write" in text, "it says what's kept"
    assert page.locator(".done-entry").count() == 1, "the mission is marked whatever they choose"
    page.click(".profile-dlg .profile-start")
    text = page.inner_text(".profile-dlg")
    assert "Add an email and display name" in text and "scrambled fingerprint" in text and "optional" in text, "step 2, and how the email is handled"
    page.keyboard.press("Escape")
    page.wait_for_selector(".profile-dlg[open]", state="detached")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")   # closing it isn't a No: it asks again
    page.click(".profile-dlg .profile-later")
    page.wait_for_selector(".profile-dlg[open]", state="detached")
    page.click(".done-mark")
    assert page.locator(".profile-dlg[open]").count() == 0, "after Not now it stops asking"
    page.goto(site.base + f"/missions/{catalog['missions'][8]['id']}/")
    page.click(".done-mark")
    assert page.locator(".profile-dlg[open]").count() == 0, "on every page of this browser"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-nudge")
    assert "only on this device" in page.inner_text(".profile-bar")
    page.click('.profile-bar button:has-text("Start a free profile")')
    page.wait_for_selector(".profile-dlg[open]")   # asking for one still works
    assert "Start a free profile" in page.inner_text(".profile-dlg h2")
    page.keyboard.press("Escape")
    page.goto(site.base + "/me/settings/")
    sections = page.locator(".me-app > section").evaluate_all("els => els.map(e => e.id)")
    assert sections == ["profile", "remove"], f"without a profile, Settings is Your profile and Delete what's on this device: {sections}"
    assert not [p for p, _ in site.intake.posts[before:] if p.startswith("/profile")], "nothing goes to the server without a profile"


def test_photo(w=600, h=400):
    """A made-up photo (sky over grass) as PNG bytes, so the photo card tests never touch a real picture."""
    import struct
    import zlib
    rows = b"".join(b"\x00" + (bytes((120, 170, 220)) if y < h // 2 else bytes((60, 110, 70))) * w for y in range(h))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def add_photo(page):
    page.set_input_files(".pc-dialog .pc-file", {"name": "trip.png", "mimeType": "image/png", "buffer": test_photo()})
    page.wait_for_selector(".pc-dialog.has-photo")


def t_photo_card_from_mark_done_stays_on_the_device(site, catalog):
    """After the adventure (BETA): Mark done offers a photo card; each shape draws at its own size, the zoom never
    goes below filling the frame, and the photo is never sent anywhere."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method != "GET" else None)   # a photo could only leave in a POST or PUT
    mark(page)
    page.click(".done-title .pc-open")
    page.wait_for_selector(".pc-dialog[open]")
    assert page.inner_text(".pc-dialog h2 .beta-tag").lower() == "beta", "it says it's a beta"
    assert "never leaves this device" in page.inner_text(".pc-promise") and "never uploads or stores it" in page.inner_text(".pc-promise")
    assert page.is_disabled(".pc-save"), "nothing to save before there's a photo"
    assert page.evaluate("document.activeElement.classList.contains('pc-choose')"), "it starts at Choose a photo"
    before = len(sent)
    add_photo(page)
    sizes = page.evaluate("AmblePhotoCard.shapes")
    for shape, (w, h) in {"portrait": (1080, 1350), "landscape": (1620, 1080), "square": (1080, 1080), "story": (1080, 1920)}.items():
        assert (sizes[shape]["w"], sizes[shape]["h"]) == (w, h), shape
        page.check(f".pc-shape input[value={shape}]")
        page.wait_for_function(f"() => {{ const c = document.querySelector('.pc-canvas'); return Math.abs(c.width / c.height - {w / h}) < 0.01; }}")
    page.check(".pc-shape input[value=square]")
    page.press(".pc-canvas", "-")
    assert page.input_value(".pc-slider") == "100", "zooming out stops when the photo just fills the frame"
    page.click(".pc-zoomrow [aria-label='Zoom in']")
    assert int(page.input_value(".pc-slider")) > 100 and "Zoom 1" in page.inner_text(".pc-zoom")
    page.click("text=Fit whole photo")
    assert page.get_attribute(".pc-tools [aria-pressed]", "aria-pressed") == "true" and "Whole photo" in page.inner_text(".pc-zoom")
    page.click(".pc-tools >> text=Reset")
    assert page.input_value(".pc-slider") == "100" and page.get_attribute(".pc-tools [aria-pressed]", "aria-pressed") == "false"
    page.fill(".pc-line", "x" * 120)
    assert len(page.input_value(".pc-line")) == 80, "the line stops at 80 characters"
    with page.expect_download() as download:
        page.click(".pc-save")
    assert download.value.suggested_filename == f"amblebee-{mission['id']}-square.jpg", download.value.suggested_filename
    assert len(sent) == before, sent[before:]
    assert not [k for k in page.evaluate("Object.keys(localStorage)") if "photo" in k], "nothing about the photo is kept"
    page.keyboard.press("Escape")
    page.wait_for_selector(".pc-dialog", state="detached")
    assert page.evaluate("document.activeElement.classList.contains('pc-open')"), "focus goes back to the button"


def t_photo_card_date_asks_before_changing_the_completion(site, catalog):
    """The card's "When did you go?" starts at the completion's day; a new day asks Yes/No, and only Yes changes it."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.fill('.done-box input[type="date"]', "2026-06-21")
    page.wait_for_function("() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at.startsWith('2026-06-21')")
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-list li .pc-open")
    page.click(".me-list li .pc-open")
    page.wait_for_selector(".pc-dialog[open]")
    assert page.input_value(".pc-dialog input[type=date]") == "2026-06-21", "prefilled from the completion"
    assert page.get_attribute(".pc-switch", "aria-checked") == "true", "the date shows on the card unless switched off"
    page.click(".pc-switch")
    assert page.get_attribute(".pc-switch", "aria-checked") == "false"
    page.fill(".pc-dialog input[type=date]", "2026-06-19")
    ask = page.inner_text(".pc-ask")
    assert "Also change when you did it in Your missions?" in ask and "June 21, 2026 becomes June 19, 2026" in ask, ask
    page.click(".pc-no")
    assert page.is_hidden(".pc-ask")
    day = "() => JSON.parse(localStorage.getItem('amble.done')).done[0].done_at"
    assert page.evaluate(day).startswith("2026-06-2"), "No leaves Your missions alone"
    page.fill(".pc-dialog input[type=date]", "2026-06-18")
    page.click(".pc-yes")
    page.wait_for_function("() => new Date(JSON.parse(localStorage.getItem('amble.done')).done[0].done_at).getDate() === 18")
    page.click(".pc-close")
    page.wait_for_selector(".pc-dialog", state="detached")
    assert "Jun 18, 2026" in page.inner_text(".me-list li"), page.inner_text(".me-list li")


def start_profile(page, email="", name=""):
    """The start-a-profile steps (decision 44): Start my profile, then an email and display name. Without an email it
    takes "I understand" first."""
    page.click(".profile-dlg .profile-start")
    page.wait_for_selector("#profile-email")
    if email:
        page.fill("#profile-email", email)
    if name:
        page.fill("#profile-name", name)
    page.click(".profile-dlg .profile-continue")
    if not email:
        page.check("#profile-understand")
        page.click(".profile-dlg .profile-without")


def t_start_a_profile_and_it_keeps_up(site, catalog):
    mission = catalog["missions"][6]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    page.wait_for_selector(".profile-dlg[open]")
    start_profile(page, "max@example.com")
    page.wait_for_selector("#profile-link")
    link = page.input_value("#profile-link")
    key = link.split("#", 1)[1]
    assert link.startswith(site.base + "/me/#") and len(key) == 22, link
    assert page.inner_text(".profile-dlg .recovery-code") == key and "emailed both" in page.inner_text(".profile-dlg")
    made = [d for p, d in site.intake.posts if p == "/profile"][-1]
    assert made["key"] == key and made["email"] == "max@example.com"
    assert set(made["vault"]) == {"wk", "we", "salt"}, "the notes key goes along, locked with the link and with the email"
    page.wait_for_function("k => (JSON.parse(localStorage.getItem('amble.profile')) || {}).since", arg=key)
    prof = site.intake.profiles[key]
    assert [c["mission"] for c in prof["done"].values()] == [mission["full_id"]], "the mission went to the profile"
    page.click(".profile-dlg .btn.primary")
    page.click('[data-rate="up"]')
    page.wait_for_function("() => (JSON.parse(localStorage.getItem('amble.done')).dirty || []).length === 0")
    assert [c["rating"] for c in prof["done"].values()] == ["up"], "a change follows on its own"
    page.wait_for_selector(".done-box .hint:has-text('Saved to your profile')")   # once the sync has finished (WEB-33)
    page.click(".done-mark")
    page.wait_for_selector(".done-times")
    assert page.locator(".profile-dlg[open]").count() == 0, "with a profile, no more asking"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')")
    page.goto(site.base + "/me/settings/")
    page.click(".me-show-link")
    assert page.input_value("#me-link").endswith("#" + key) and page.inner_text(".me-profile .recovery-code") == key
    assert not page.is_visible(".me-show-link"), "the button steps aside once it's done its job"
    qr = page.locator(".me-qr svg.qr")
    assert qr.get_attribute("aria-label") == "QR code for your profile link" and qr.bounding_box()["width"] >= 150, "a QR code to scan"
    assert page.evaluate("JSON.stringify(AmbleQR.matrix('https://amblebee.com/me/#' + 'k'.repeat(22)).length)") == "33", "a profile link fits a small, easy code"
    assert "stays signed in" in page.inner_text(".me-qr")
    page.goto(site.base + "/contact/")   # the email given with the profile fills in the forms on this device
    page.wait_for_selector("#contact-email")
    page.wait_for_function("() => document.querySelector('#contact-email').value === 'max@example.com'")
    page.goto(site.base + "/report/")
    page.wait_for_function("() => document.querySelector('#report-email').value === 'max@example.com'")
    page.goto(site.base + "/me/settings/")
    page.click(".me-show-link")
    page.click(".me-profile .linkish:has-text('Remove the recovery email')")
    page.wait_for_selector("text=Recovery email removed")
    assert prof["email"] is False
    assert page.evaluate("localStorage.getItem('amble.email')") is None, "removing it forgets it here too"
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-start")
    assert page.evaluate("localStorage.getItem('amble.profile')") is None
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0, "signing out forgets the missions here"
    assert key in site.intake.profiles, "but the profile is still there"

    other = site.open("/me/#" + key)   # the link on another device
    other.wait_for_selector(".me-list li")
    assert mission["name"] in other.inner_text(".me-list") and other.evaluate("location.hash") == "", "it opens, and the key leaves the address"
    other.wait_for_selector(".profile-bar.is-saved")
    other.goto(site.base + "/me/settings/")
    other.click(".me-remove-btn")
    other.click(".me-remove-yes")
    other.wait_for_selector("text=Your account was removed")
    assert key not in site.intake.profiles, "Remove account removes the profile from the server"
    assert other.evaluate("localStorage.getItem('amble.profile')") is None


def t_a_full_browser_storage_keeps_the_mission_and_says_so(site, catalog):
    """When the browser won't save (its storage is full), what was just marked stays for this tab, and the page says so."""
    mission = catalog["missions"][4]
    page = site.open(f"/missions/{mission['id']}/")
    page.evaluate("""() => { localStorage.setItem('amble.done', AmbleDone.exportJson());   // something already stored here
      const set = Storage.prototype.setItem;
      Storage.prototype.setItem = function (k, v) {
        if (k === 'amble.done') throw new DOMException('full', 'QuotaExceededError');
        return set.call(this, k, v);
      }; }""")
    mark(page)
    page.wait_for_selector("[data-storage-warning]")
    bar = page.locator("[data-storage-warning]")
    assert "didn't save your change" in bar.inner_text() and bar.get_attribute("role") == "alert"
    assert page.evaluate("JSON.parse(AmbleDone.exportJson()).done.length") == 1, "the mission is still there for this tab"
    page.click('[data-rate="up"]')
    assert page.evaluate("JSON.parse(AmbleDone.exportJson()).done[0].rating") == "up", "and later changes build on it"
    assert bar.count() == 1, "said once, not on every change"


def t_signing_out_or_switching_offline_keeps_unsent_changes(site, catalog):
    """Switching profiles or signing out wipes this device's copy, so it waits until the profile has every change."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    page.goto(site.base + "/me/settings/")
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-out-yes:has-text('Sign out anyway')")
    assert "haven't reached your profile yet" in page.inner_text("body")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "still signed in"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1, "and the mission is still here"

    # another profile's link opened here: it asks before switching, and saying no changes nothing
    other = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    site.intake.profiles[other] = {"done": {}, "removed": [], "prefs": None, "email": False, "vault": {"wk": None, "we": None, "salt": None}}
    asked = []
    def answer(d):
        asked.append(d.message)
        d.accept() if len(asked) == 1 else d.dismiss()   # yes, switch; then no, don't lose the changes
    page.on("dialog", answer)
    page.goto(site.base + "/me/#" + other)
    for _ in range(150):
        if len(asked) >= 2:
            break
        page.wait_for_timeout(100)
    page.remove_listener("dialog", answer)
    assert len(asked) == 2 and "haven't reached your profile yet" in asked[1], asked
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "still the first profile"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1

    site.intake.mode = "up"                      # back online: signing out sends what waited, then signs out
    page.goto(site.base + "/me/settings/")
    page.click(".me-sign-out")
    page.click(".me-out-yes")
    page.wait_for_selector(".me-start")
    assert page.evaluate("localStorage.getItem('amble.profile')") is None
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()], "the profile got it first"


def t_notes_are_locked_with_the_link(site, catalog):
    mission = catalog["missions"][9]
    page = site.open(f"/missions/{mission['id']}/")
    page.click(".done-mark")
    start_profile(page)
    page.wait_for_selector("#profile-link")
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.click(".profile-dlg .btn.primary")
    page.fill(".done-note textarea", "Sarah's birthday, best cocoa")
    page.locator(".done-note textarea").blur()
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).dirty.length")
    stored = list(site.intake.profiles[key]["done"].values())[0]["note"]
    assert stored.startswith("n1:") and "Sarah" not in stored and "cocoa" not in stored, f"the server only gets a locked note: {stored[:40]}"
    assert site.intake.profiles[key]["vault"]["wk"], "with the notes key, locked with the link"
    other = site.open("/me/#" + key)
    other.wait_for_selector(".me-note")
    assert other.inner_text(".me-note") == "Sarah's birthday, best cocoa", "the link opens them on another device"

def t_opening_a_profile_link_keeps_its_settings(site, catalog):
    page = site.open(f"/missions/{catalog['missions'][7]['id']}/")
    page.click(".done-mark")
    start_profile(page)
    page.wait_for_selector("#profile-link")
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.goto(site.base + "/me/settings/")
    page.select_option("#me-home", "oregon")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    other = site.open("/me/#" + key)   # a fresh device has no settings of its own: it mustn't send empty ones
    other.wait_for_selector(".profile-bar.is-saved")
    other.goto(site.base + "/me/settings/")
    assert other.input_value("#me-home") == "oregon", "the profile's home state survives"
    assert site.intake.profiles[key]["prefs"]["settings"] == {"home_state": "oregon"}

def t_a_profile_link_that_stopped_working(site, catalog):
    page = site.open("/me/#" + "x" * 22)
    page.wait_for_selector(".profile-bar.is-gone")
    assert "stopped working" in page.inner_text(".profile-bar")
    page.goto(site.base + "/me/settings/")
    page.wait_for_selector(".me-profile .form-status.bad")
    page.fill("#me-lost", "max@example.com")
    page.click(".me-lost-form button")
    page.wait_for_selector("text=a new link is on its way")
    sent = [d for p, d in site.intake.posts if p == "/profile/lost"][-1]
    assert sent["email"] == "max@example.com" and sent["website"] == "" and sent["elapsed_ms"] >= 0

def t_backup_code_moves_the_list(site, catalog):
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.goto(site.base + "/me/settings/")
    give_profile(site, page)
    page.click('button:has-text("Copy a backup code")')
    page.wait_for_selector("#me-code:not([hidden])")
    code = page.input_value("#me-code")
    assert code.startswith("AMB1:")
    with page.expect_download() as saved:
        page.click('button:has-text("Download a backup file")')
    assert saved.value.suggested_filename.startswith("amblebee-missions-")
    other = site.open("/me/")   # a fresh browser: nothing there yet, so the full page
    other.wait_for_selector(".me-welcome")
    other.goto(site.base + "/me/settings/")
    give_profile(site, other)
    other.fill("#me-paste", "not a real code")
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector(".form-status.bad")
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=Added 1 mission")
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=already here")
    other.goto(site.base + "/me/")
    other.wait_for_selector(".me-list li")
    assert mission["name"] in other.inner_text(".me-list")
    assert other.locator(".me-list li").count() == 1, "the same backup twice doesn't double up"


# ---- Stamps and the stamp book (site/js/stamps.js, site/js/book.js) ----
STAMP_HELPERS = """
  window.mk = (mission, y, m, d, extra) => Object.assign({
    rid: (mission.replace(/[^a-z0-9]/g, '') + y + m + d + Math.random().toString(36).slice(2, 6)).slice(-16),
    mission: 'max/' + mission, slug: mission, name: mission,
    done_at: new Date(y, m - 1, d, 12).toISOString(),
    snapshot: { pack: 'anywhere', mode: 'adventure', setting: 'outdoor', time_of_day: 'any', themes: [] },
    as_date: false, rating: null, note: '' }, extra || {});
  window.inPack = (pack, mode) => ({ snapshot: { pack, mode: mode || 'adventure', setting: 'outdoor', time_of_day: 'any', themes: [] } });
  window.keys = (list, settings) => AmbleStamps.compute(list, settings).map(s => s.key);
"""


def t_stamp_rules_follow_the_stamp_book(site, catalog):
    page = site.open("/me/")
    page.wait_for_function("() => window.AmbleStamps")
    page.evaluate(STAMP_HELPERS)
    ev = page.evaluate
    assert ev("keys([])") == []
    assert ev("keys([mk('a', 2026, 3, 5)])") == ["first-steps", "our-year-2026"], "a first mission: First Steps and its year"
    assert ev("AmbleStamps.compute([mk('a', 2026, 3, 5)])[1].art") == "/stamps/our-year-2026.svg"
    assert ev("keys([mk('a', 2025, 3, 5)])") == ["first-steps"], "years before 2026 have passed: no year stamp"
    assert ev("AmbleStamps.compute([mk('a', 2031, 3, 5)])[1].art") == "/stamps/our-year.svg", "a year whose scene isn't drawn yet gets the plain one"
    assert ev("[2026, 2027, 2028, 2029, 2030].map(y => AmbleStamps.compute([mk('a', y, 3, 5)])[1].art)") == \
        [f"/stamps/our-year-{y}.svg" for y in range(2026, 2031)]
    assert ev("keys([mk('a', 2025, 12, 31), mk('b', 2026, 1, 1)])").count("our-year-2026") == 1
    # Lovebirds: a date mission, or a "both" mission done as a date
    assert "lovebirds" in ev("keys([mk('a', 2026, 3, 5, inPack('anywhere', 'date'))])")
    assert "lovebirds" not in ev("keys([mk('a', 2026, 3, 5, inPack('anywhere', 'both'))])")
    assert "lovebirds" in ev("keys([mk('a', 2026, 3, 5, Object.assign(inPack('anywhere', 'both'), { as_date: true }))])")
    # Road Tripper: three state packs (Anywhere isn't a state), earned on the third
    rt = ev("""AmbleStamps.compute([mk('a', 2026, 3, 1, inPack('oregon')), mk('b', 2026, 3, 2, inPack('anywhere')),
               mk('c', 2026, 3, 3, inPack('washington')), mk('d', 2026, 3, 4, inPack('oregon')), mk('e', 2026, 3, 5, inPack('idaho'))])
               .find(s => s.id === 'road-tripper')""")
    assert rt and rt["slug"] == "e", "Road Tripper is earned by the mission in the third state"
    assert rt["how"] == "Missions in three different states: Oregon, Washington and Idaho.", rt["how"]
    # Home Sweet Home: 10 different missions in your home state's pack, only once it's set
    home = "Array.from({ length: 10 }, (_, i) => mk('h' + i, 2026, 4, i + 1, inPack('oregon')))"
    assert "home-sweet-home" not in ev(f"keys({home})")
    assert "home-sweet-home" in ev(f"keys({home}, {{ home_state: 'oregon' }})")
    assert "home-sweet-home" not in ev("keys(Array.from({ length: 10 }, (_, i) => mk('same', 2026, 4, i + 1, inPack('oregon'))), { home_state: 'oregon' })"), \
        "the same mission ten times is one mission"
    # Seasons go by the day it was done; five different missions in one season
    assert "spring-has-sprung" in ev("keys(Array.from({ length: 5 }, (_, i) => mk('s' + i, 2026, 3 + (i % 3), 10)))")
    assert "spring-has-sprung" not in ev("keys(Array.from({ length: 5 }, (_, i) => mk('s0', 2026, 4, i + 1)))")
    assert "winter-wonderland" in ev("keys([mk('w1', 2025, 12, 5), mk('w2', 2026, 1, 5), mk('w3', 2026, 2, 5), mk('w4', 2027, 1, 5), mk('w5', 2027, 2, 5)])")
    assert "master-of-the-seasons" in ev("keys([mk('a', 2026, 1, 5), mk('a', 2026, 4, 5), mk('a', 2026, 7, 5), mk('a', 2026, 10, 5)])")
    assert "master-of-the-seasons" not in ev("keys([mk('a', 2026, 1, 5), mk('b', 2026, 4, 5), mk('c', 2026, 7, 5)])")
    # Our Anniversary: a date mission on the day (Feb 29 counts on Feb 28 in other years)
    assert "our-anniversary" in ev("keys([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))], { anniversary: '06-14' })")
    assert "our-anniversary" not in ev("keys([mk('a', 2025, 6, 14)], { anniversary: '06-14' })"), "it has to be a date"
    assert "our-anniversary" not in ev("keys([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))])"), "no anniversary set, no stamp"
    assert "our-anniversary" in ev("keys([mk('a', 2027, 2, 28, inPack('anywhere', 'date'))], { anniversary: '02-29' })")
    assert "anniversary, June 14" in ev("AmbleStamps.compute([mk('a', 2025, 6, 14, inPack('anywhere', 'date'))], { anniversary: '06-14' }).find(s => s.id === 'our-anniversary').how")
    assert ev("AmbleStamps.compute(Array.from({ length: 10 }, (_, i) => mk('h' + i, 2026, 4, i + 1, inPack('oregon'))), { home_state: 'oregon' }).find(s => s.id === 'home-sweet-home').how").endswith("Oregon.")
    assert all(ev("AmbleStamps.compute(Array.from({ length: 30 }, (_, i) => mk('x' + (i % 6), 2026, 1 + (i % 12), 1 + i, inPack(['oregon', 'idaho', 'utah'][i % 3], 'date')))).map(s => s.how)")), \
        "every stamp says how it was earned"
    # Old Favorites: five different missions done again
    fav = "Array.from({ length: 5 }, (_, i) => [mk('f' + i, 2026, 5, 1), mk('f' + i, 2026, 6, 1)]).flat()"
    assert "old-favorites" in ev(f"keys({fav})")
    assert "old-favorites" not in ev("keys(Array.from({ length: 9 }, (_, i) => mk('f0', 2026, 5, i + 1)))")
    # count milestones: every time out counts; First Steps is the first, then 10, 25, 50, 100, 200, 500, 1,000
    assert "milestone-25" in ev("keys(Array.from({ length: 25 }, (_, i) => mk('m' + (i % 3), 2026, 1 + (i % 12), 1 + i)))")
    assert "milestone-25" not in ev("keys(Array.from({ length: 24 }, (_, i) => mk('m' + i, 2026, 1 + (i % 12), 1 + i)))")
    many = ev("""AmbleStamps.compute(Array.from({ length: 1000 }, (_, i) => mk('m' + (i % 40), 2000 + Math.floor(i / 50), 1 + (i % 12), 1 + (i % 28))))
                 .filter(s => s.id.startsWith('milestone-')).map(s => [s.id, s.name, s.art])""")
    assert [m[0] for m in many] == ["milestone-%d" % n for n in (10, 25, 50, 100, 200, 500, 1000)], many
    assert many[-1][1] == "1,000 Missions" and many[-1][2] == "/stamps/milestone-1000.svg"
    assert "milestone-1" not in ev("keys([mk('a', 2026, 3, 5)])"), "First Steps is the first milestone"
    # Our Year of Adventures carries how many missions that year holds, and keeps counting after it's earned
    years = ev("AmbleStamps.compute([mk('a', 2027, 3, 1), mk('b', 2027, 9, 1), mk('a', 2027, 10, 1), mk('c', 2028, 1, 2)]).filter(s => s.year).map(s => [s.key, s.year_count, s.slug])")
    assert years == [["our-year-2027", 3, "a"], ["our-year-2028", 1, "c"]], years
    # in the order earned, and never a photo stamp on the website
    order = ev("AmbleStamps.compute([mk('a', 2026, 3, 5, inPack('anywhere', 'date')), mk('b', 2026, 3, 1)]).map(s => s.id + ':' + s.slug)")
    assert order == ["first-steps:b", "our-year:b", "lovebirds:a"], order
    assert not {"say-cheese", "the-scrapbook", "then-and-now"} & set(ev("AmbleStamps.all.map(s => s.id)"))


def t_a_new_stamp_lands_after_mark_done(site, catalog):
    mission = next(m for m in catalog["missions"] if m["mode"] == "date")
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.wait_for_selector(".stamp-landing")
    text = page.inner_text(".stamp-landing")
    assert "First Steps" in text and "Lovebirds" in text and "Our Year of Adventures" in text
    assert page.locator(".stamp-landing .stamp-img.lands").count() == 3, "each new stamp lands"
    assert page.locator('.stamp-landing a[href="/me/"]').count() == 1
    page.click('[data-rate="up"]')
    assert page.locator(".stamp-landing").count() == 1 and page.locator(".stamp-img.lands").count() == 0, "it stays, standing still"
    page.reload()
    page.wait_for_selector(".done-head")
    assert page.locator(".stamp-landing").count() == 0, "a stamp lands once"
    mark(page)
    page.wait_for_selector(".done-times")
    assert page.locator(".stamp-landing").count() == 0, "doing it again earns nothing new here"

    calm = site.open(f"/missions/{mission['id']}/")   # reduce motion: the stamp is just there
    calm.emulate_media(reduced_motion="reduce")
    calm.reload()
    mark(calm)
    calm.wait_for_selector(".stamp-landing")
    assert calm.evaluate("getComputedStyle(document.querySelector('.stamp-landing .stamp-img')).animationName") == "none"


def t_mark_done_lands_only_the_stamps_it_earned(site, catalog):
    """Marking a mission done once showed First Steps, Lovebirds, Had My Say, Valuable Feedback and more as new stamps,
    though they'd been earned weeks before: stamps that came in with a profile sync had never been "seen" in this browser.
    Mark done (and Did you go? on Plans) lands only the stamps that completion itself added."""
    page = site.open("/")
    key = give_profile(site, page)
    site.intake.profiles[key]["had_my_say"] = "2026-11-02"
    site.intake.profiles[key]["gifts"] = {"valuable-feedback": "2026-11-19"}
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    date = next(m for m in catalog["missions"] if m["mode"] == "date")
    other = next(m for m in catalog["missions"] if m["id"] != date["id"])
    page.goto(site.base + f"/missions/{other['id']}/")
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.gifts && p.gifts['valuable-feedback'] && p.hadMySay; }")
    # a date mission done last year, and a "seen" list from before any of it reached this browser (as after a sync)
    page.evaluate("""m => {
        localStorage.setItem('amble.done', JSON.stringify({v: 1, hidden: [], done: [{mission: m, done_at: '2025-10-04T18:00:00Z',
            snapshot: {pack: 'anywhere', mode: 'date', setting: 'any', time_of_day: 'any', themes: []}}]}));
        localStorage.setItem('amble.stamps.seen', '[]');
    }""", date["full_id"])
    page.reload()
    page.wait_for_selector(".done-mark")
    held = page.evaluate("AmbleStamps.held()")
    assert {"first-steps", "lovebirds", "had-my-say", "valuable-feedback"} <= set(held), held
    mark(page)
    page.wait_for_selector(".stamp-landing")
    text = page.inner_text(".stamp-landing")
    year = page.evaluate("new Date().getFullYear()")
    assert f"Our Year of Adventures: {year}" in text, text
    for old in ("First Steps", "Lovebirds", "Had My Say", "Valuable Feedback"):
        assert old not in text, f"{old} was already yours, so it isn't new: {text}"
    assert page.locator(".stamp-landing .stamp-img").count() == 1, "only the one stamp this time earned"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.stamps.seen'))") == [f"our-year-{year}"], \
        "what landed counts as seen; nothing else is marked seen behind your back"


def t_stamp_book_in_order_with_find_pages(site, catalog):
    page = site.open("/me/")
    use_local(page)
    page.reload()
    page.wait_for_selector(".book")
    assert page.evaluate("document.querySelector('.me-book').compareDocumentPosition(document.querySelector('.me-done')) & 4"), \
        "the stamp book comes first, then the missions done"
    assert page.locator(".book .stamp").count() == 0 and page.locator(".stamp-blank").count() == 12, "an empty book is all empty spots"
    assert "first stamp lands" in page.inner_text(".book-none")
    page.evaluate(STAMP_HELPERS)
    page.evaluate("""() => {
      const done = [];
      for (let y = 2027; y <= 2040; y++) done.push(mk('y' + y, y, 7, 4));                 // a year stamp each year
      done.push(mk('date', 2041, 2, 14, inPack('anywhere', 'date')));
      localStorage.setItem('amble.done', JSON.stringify({ v: 1, done, hidden: [], settings: {} }));
    }""")
    page.reload()
    page.wait_for_selector(".book .stamp")
    n = page.evaluate("AmbleStamps.earned().length")
    assert n == 19, n   # First Steps, 15 years, Summer Lovin' (5 Julys), 10 Missions, Lovebirds
    assert page.locator(".book .stamp").count() == 12 and "Pages 1–2 of 4" in page.inner_text(".book-where")
    first = page.locator(".book .stamp-spot").first.inner_text()
    assert "First Steps" in first and "y2027" in first and "Jul 4, 2027" in first, "the book starts with the first stamp earned"
    assert page.locator(".stamp-spot.open-spot").count() == 0
    page.click(".book-next")
    assert "Pages 3–4 of 4" in page.inner_text(".book-where") and page.locator(".book .stamp").count() == 7
    assert page.locator(".stamp-spot.open-spot").count() == 5 and page.locator(".stamp-spot.open-spot").all_inner_texts() == [""] * 5, \
        "empty spots have no names"
    assert page.is_disabled(".book-next")
    page.click(".book-back")
    page.click(".book-newest")
    assert "Pages 3–4" in page.inner_text(".book-where")
    page.wait_for_function("() => (document.activeElement.getAttribute('aria-label') || '').startsWith('Lovebirds')")   # Newest stamp goes to it
    page.click('.book-menu [data-view="seasons"]')
    page.wait_for_selector("h3#book-title:has-text('Seasons')")
    assert page.evaluate("location.hash") == "", "Find a stamp pages leave the address alone"
    assert page.locator(".book-page.find .stamp").count() == 1 and "Summer Lovin'" in page.inner_text(".book-page.find")
    assert page.inner_text('.book-menu [data-view="memories"] small') == "16"
    page.click('.book-menu [data-view="memories"]')
    page.wait_for_selector("h3#book-title:has-text('Memories')")
    assert "10 Missions" in page.inner_text(".book-page.find")
    assert "1 mission" in page.locator(".book-page.find .stamp-spot").first.inner_text(), "a year stamp says how many missions that year"
    page.click('.book-menu [data-view="places"]')
    page.wait_for_selector("h3#book-title:has-text('Places')")
    assert "None here yet" in page.inner_text(".book-view")
    page.click('.book-menu [data-view="book"]')
    page.wait_for_selector(".book .stamp")
    assert "Pages 3–4" in page.inner_text(".book-where"), "the book stays open where you left it"
    page.click(".book-back")
    page.locator(".book .stamp").first.click()
    page.wait_for_selector(".stamp-dialog[open]")
    assert "First Steps" in page.inner_text(".stamp-dialog") and page.locator('.stamp-dialog a[href="/missions/y2027/"]').count() == 1
    assert page.inner_text(".stamp-how") == "HOW YOU EARNED IT\nYour very first mission marked done." or \
        page.inner_text(".stamp-how p") == "Your very first mission marked done."
    assert page.locator(".stamp-dialog .stamp-year-count").count() == 0, "only year stamps show a count"
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.classList.contains('stamp')"), "closing goes back to the stamp"
    page.locator(".book .stamp").nth(1).click()
    page.wait_for_selector(".stamp-dialog[open]")
    assert page.inner_text(".stamp-dialog .stamp-year-count") == "1 mission in 2027."
    page.keyboard.press("Escape")
    phone = site.open("/me/", viewport={"width": 390, "height": 900})
    use_local(phone)
    phone.reload()
    phone.wait_for_selector(".book")
    assert phone.locator(".book-page").count() == 1, "one page at a time on a phone"
    phone.set_viewport_size({"width": 1100, "height": 900})   # turned sideways or a wider window: two pages, once it redraws
    phone.wait_for_function("() => document.querySelectorAll('.book-page').length === 2")
    assert page.locator('meta[name="robots"][content="noindex"]').count() == 1


def t_stamp_settings_are_kept_and_backed_up(site, catalog):
    oregon = [m for m in catalog["missions"] if m["pack"] == "oregon"][:10]
    if len(oregon) < 10:
        return
    page = site.open("/me/settings/")
    page.evaluate("ms => localStorage.setItem('amble.done', JSON.stringify({ v: 1, hidden: [], done: ms.map((m, i) => ({"
                  " rid: 'or' + String(i).padStart(4, '0'), mission: m.full_id, slug: m.id, name: m.name,"
                  " done_at: new Date(2026, 3, i + 1, 12).toISOString(),"
                  " snapshot: { pack: m.pack, mode: m.mode, setting: '', time_of_day: '', themes: [] } })) }))", oregon)
    give_profile(site, page)
    page.wait_for_selector(".me-stamps")
    page.select_option("#me-home", "oregon")
    page.wait_for_selector("text=Home state saved")
    assert "Home Sweet Home" in page.inner_text(".form-status"), "setting it says which stamp it earned"
    assert page.evaluate("document.activeElement.id") == "me-home"
    assert "The day you got together" in page.inner_text(".me-ann"), "says whose anniversary it means"
    page.select_option("#me-ann-month", "02")
    page.select_option("#me-ann-day", "31")
    page.wait_for_selector("text=Anniversary saved")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings") == {"home_state": "oregon", "anniversary": "02-29"}
    page.click('button:has-text("Copy a backup code")')
    code = page.input_value("#me-code")
    other = site.open("/me/settings/")
    give_profile(site, other)
    other.fill("#me-paste", code)
    other.click('button:has-text("Add from this code")')
    other.wait_for_selector("text=Added 10 missions")
    assert other.input_value("#me-home") == "oregon" and other.input_value("#me-ann-day") == "29", "the backup brings the settings"
    other.goto(site.base + "/me/")
    other.click('.book-menu [data-view="places"]')
    other.wait_for_selector(".book-page.find .stamp")
    assert "Home Sweet Home" in other.inner_text(".book-page.find")
    other.click(".me-settings-link")
    other.wait_for_url("**/me/settings/")
    other.select_option("#me-home", "")
    other.wait_for_selector("text=Home state cleared")
    assert "home_state" not in other.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings")
    # Remove account: one more question first, then everything on this device goes
    other.click(".me-remove-btn")
    assert other.is_visible(".me-remove-yes") and other.evaluate("document.activeElement.textContent") == "Cancel"
    assert not other.is_visible(".me-remove-btn"), "while it asks, the first button steps aside"
    other.click(".me-remove-cancel")
    assert not other.is_visible(".me-remove-yes") and other.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 10
    other.click(".me-remove-btn")
    other.click(".me-remove-yes")
    other.wait_for_selector("text=Your account was removed")
    left = other.evaluate("JSON.parse(localStorage.getItem('amble.done'))")
    assert (left["done"], left["hidden"], left["settings"]) == ([], [], {}), left
    other.wait_for_selector(".me-start")
    assert other.locator("#me-ann-month").count() == 0, "no profile any more: Settings is back to just Your profile"
    other.goto(site.base + "/me/")
    other.wait_for_selector(".me-welcome")     # nothing left here and no profile: the full page, and the stamps went too
    assert other.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0, "and the stamps with it"


# ---- Plans: Add to calendar, My plans, "Did you go?" and Planned Ahead (site/js/plans.js; docs/systems/planning.md) ----
def plan_mission(catalog):
    """A mission with a place, a short duration and no winter season, so every part of the dialog shows."""
    return next(m for m in catalog["missions"] if isinstance(m.get("season"), list) and "winter" not in m["season"]
                and (m.get("place") or {}).get("address") and m.get("duration") == "short")


JS_DAY = "n => { const t = new Date(); t.setDate(t.getDate() + n); return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0'); }"


def put_plan(page, m, day_offset, added_offset, pid="pppppp01"):
    """A plan made added_offset days ago for a day day_offset days from today, written straight into this browser."""
    page.evaluate("""([m, d, a, pid, js]) => {
        const day = eval(js);
        const added = new Date(); added.setDate(added.getDate() + a);
        const st = JSON.parse(localStorage.getItem('amble.done') || '{"v":1,"done":[],"hidden":[],"settings":{},"dirty":[],"removed":[]}');
        st.plans = (st.plans || []).concat([{ id: pid, mission: m.full_id, slug: m.id, name: m.name, day: day(d), time: null,
                                              source: 'calendar', added_at: added.toISOString(), updated_at: added.toISOString() }]);
        localStorage.setItem('amble.done', JSON.stringify(st));
    }""", [m, day_offset, added_offset, pid, JS_DAY])


def t_add_to_calendar_builds_each_calendar(site, catalog):
    from urllib.parse import urlparse, parse_qs
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    btn, skip = page.locator(".ticket .plan-btn"), page.locator(".ticket .skip-btn")
    b, k = btn.bounding_box(), skip.bounding_box()
    assert b["x"] < k["x"] and b["y"] + b["height"] <= k["y"], "Add to calendar is on the left, on its own row above Not for us"
    assert btn.evaluate("e => getComputedStyle(e).backgroundColor") != skip.evaluate("e => getComputedStyle(e).backgroundColor"), "and looks different"
    btn.click()
    page.wait_for_selector("#plan-dialog[open]")
    saturday = page.evaluate("(() => { const t = new Date(); t.setDate(t.getDate() + ((6 - t.getDay() + 7) % 7 || 7)); return t; })()")
    assert page.evaluate("document.activeElement.id") == "plan-day"
    assert page.evaluate("new Date(document.querySelector('#plan-day').value + 'T12:00').getDay()") == 6, "the day starts on the next Saturday"
    page.fill("#plan-day", "2027-07-04")                                        # all day, in season
    g = urlparse(page.get_attribute(".plan-google", "href")); gq = parse_qs(g.query)
    assert g.netloc == "calendar.google.com" and gq["action"] == ["TEMPLATE"] and gq["dates"] == ["20270704/20270705"], gq
    assert gq["text"] == [f"{m['name']} · AmbleBee"] and f"/missions/{m['id']}/" in gq["details"][0] and "ctz" not in gq
    assert m["place"]["name"] in gq["location"][0]
    o = urlparse(page.get_attribute(".plan-outlook", "href")); oq = parse_qs(o.query)
    assert (o.netloc, o.path) == ("outlook.live.com", "/calendar/0/action/compose") and oq["rru"] == ["addevent"]
    assert oq["startdt"] == ["2027-07-04"] and oq["enddt"] == ["2027-07-05"] and oq["allday"] == ["true"], oq
    assert urlparse(page.get_attribute(".plan-outlook-work", "href")).netloc == "outlook.office.com", "work and school accounts"
    assert page.inner_text(".plan-season") == "", "in season: no warning"
    page.fill("#plan-day", "2027-01-16")                                        # out of season: a warning, never a block
    assert "Out of season on Saturday, January 16, 2027" in page.inner_text(".plan-season")
    assert page.get_attribute(".plan-google", "href")
    page.check("input[name=plan-when][value=time]")
    page.fill("#plan-time", "10:30")
    assert page.input_value("#plan-length") == "2", "a short mission starts at 2 hours"
    gq = parse_qs(urlparse(page.get_attribute(".plan-google", "href")).query)
    assert gq["dates"] == ["20270116T103000/20270116T123000"] and gq.get("ctz"), "local times, read in the person's own zone"
    oq = parse_qs(urlparse(page.get_attribute(".plan-outlook", "href")).query)
    assert oq["startdt"] == [page.evaluate("new Date(2027, 0, 16, 10, 30).toISOString().replace(/\\.\\d{3}Z$/, 'Z')")] and oq["allday"] == ["false"]
    with page.expect_download() as d:
        page.click(".plan-ics")
    raw = Path(d.value.path()).read_bytes().decode("utf-8")
    assert d.value.suggested_filename == f"{m['id']}.ics"
    assert raw.startswith("BEGIN:VCALENDAR\r\n") and raw.endswith("END:VCALENDAR\r\n") and "\n" not in raw.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in raw.split("\r\n")), "lines are folded at 75 bytes"
    ics = raw.replace("\r\n ", "")
    assert "DTSTART:20270116T103000\r\n" in ics and "DTEND:20270116T123000\r\n" in ics, "floating local times, no zone pinned"
    assert "TRIGGER:-P1D\r\n" in ics, "reminded the day before"
    assert "\\," in ics.split("LOCATION:")[1].split("\r\n")[0], "commas are escaped"
    assert "Saved to My plans" in page.inner_text(".plan-done")
    page.keyboard.press("Escape")
    page.wait_for_selector("#plan-dialog", state="hidden")
    assert page.evaluate("document.activeElement.classList.contains('plan-btn')"), "focus goes back to the button"
    assert "Planned for Saturday, January 16, 2027 at 10:30 a.m." in page.inner_text(".ticket .plan-note")
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["day"] == "2027-01-16" and plans[0]["time"] == "10:30" and plans[0]["source"] == "calendar"
    # the same mission and day again only updates it
    page.click(".ticket .plan-btn")
    assert page.input_value("#plan-day") == "2027-01-16" and page.is_checked("input[name=plan-when][value=time]"), "opens on the plan"
    page.check("input[name=plan-when][value=all]")
    with page.expect_download():
        page.click(".plan-ics")
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["time"] is None, plans


def t_calendar_files_follow_the_standard(site, catalog):
    page = site.open("/search/")
    page.goto(site.base + f"/missions/{plan_mission(catalog)['id']}/")
    run = lambda plan, extra="": page.evaluate("""([plan, extra]) => {
        const m = { full_id: 'amblebee/x', id: 'x', name: 'Café, "fun"; ok' + extra, short: 'Line one\\nline two \\\\ done', duration: 'all-day', season: 'any' };
        return AmblePlans.ics(AmblePlans.event(m, plan)).replace(/\\r\\n /g, ''); }""", [plan, extra])
    ics = run({"day": "2027-07-04", "time": None, "remind": "morning"})
    assert "DTSTART;VALUE=DATE:20270704\r\nDTEND;VALUE=DATE:20270705" in ics, "all day: an exclusive end date"
    assert 'SUMMARY:Café\\, "fun"\\; ok · AmbleBee' in ics and "Line one\\nline two \\\\ done" in ics, "text is escaped"
    assert "TRIGGER:PT8H" in ics and "LOCATION" not in ics and "GEO" not in ics, "8 a.m. on the day; Anywhere missions have no place"
    assert "TRIGGER:-PT15H" in run({"day": "2027-07-04", "time": None}), "all day, the day before: 9 a.m. that day"
    assert "VALARM" not in run({"day": "2027-07-04", "time": None, "remind": "none"})
    assert "TRIGGER:-PT1H30M" in run({"day": "2027-07-04", "time": "09:30", "remind": "morning"}), "8 a.m. on the day"
    assert "TRIGGER:-PT1H" in run({"day": "2027-07-04", "time": "07:00", "remind": "morning"}), "an hour ahead of an early start"
    assert "DTEND:20270704T150000" in run({"day": "2027-07-04", "time": "07:00", "hours": 8}), "all-day missions with a time: 8 hours"
    long = page.evaluate("""() => { const m = { full_id: 'amblebee/x', id: 'x', name: '🐝'.repeat(60), short: '', duration: 'short' };
        return AmblePlans.ics(AmblePlans.event(m, { day: '2027-07-04' })); }""")
    folded = [line for line in long.split("\r\n")]
    assert all(len(line.encode()) <= 75 for line in folded) and "�" not in long.replace("\r\n ", ""), "folding never splits an emoji"


def t_my_plans_and_coming_up(site, catalog):
    m = plan_mission(catalog)
    page = site.open("/me/plans/")
    page.wait_for_selector(".plan-empty")
    assert "Plan this mission" in page.inner_text(".plan-empty")
    page.goto(site.base + "/me/")
    assert not page.is_visible(".coming-up"), "no plans, no Coming up"
    page.goto(site.base + f"/missions/{m['id']}/")
    page.click(".ticket .plan-btn")
    page.fill("#plan-day", "2027-07-04")
    with page.expect_download():
        page.click(".plan-ics")
    page.keyboard.press("Escape")
    put_plan(page, catalog["missions"][3], 400, -1, "pppppp02")
    page.goto(site.base + "/me/")
    page.wait_for_selector(".coming-up li")
    assert page.locator(".coming-up li").count() == 2 and m["name"] in page.inner_text(".coming-up li >> nth=0"), "soonest first"
    assert "null" not in page.inner_text(".coming-up"), "no past plans: nothing stray where 'Did you go?' would be"
    page.click(".coming-up a:has-text('See all my plans')")
    page.wait_for_url("**/me/plans/")
    page.wait_for_selector(".plan-item")
    first = page.inner_text(".plan-item >> nth=0")
    assert "Sunday, July 4, 2027" in first and m["name"] in first and "From your calendar" not in first, first
    assert page.locator('.nav-profile[aria-current="page"]').count() == 1
    page.click(".plan-item >> nth=0 >> .plan-again")
    page.wait_for_selector("#plan-dialog[open]")
    assert page.input_value("#plan-day") == "2027-07-04", "Add to calendar again opens on that day"
    page.keyboard.press("Escape")
    page.click(".plan-item >> nth=0 >> .plan-remove")
    page.wait_for_function("() => document.querySelectorAll('.plan-item').length === 1")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).plans_removed").count("pppppp02") == 0
    assert page.evaluate("AmbleDone.plans().length") == 1


def t_add_to_plan_someday_then_pick_a_day(site, catalog):
    """Plan this mission saves straight to My plans; No day yet saves it for later (no calendar, no "Did you go?") on the
    Saved for later tab, and picking a day there moves that same plan to My plans rather than adding a second one."""
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    assert page.inner_text(".ticket .plan-btn").strip() == "Plan this mission"
    page.click(".ticket .plan-btn")
    page.wait_for_selector("#plan-dialog[open]")
    assert not page.is_checked("#plan-someday"), "Someday starts unticked"
    page.check("#plan-someday")
    assert page.is_disabled("#plan-day") and not page.is_visible(".plan-cal-part") and not page.is_visible("#plan-remind")
    page.click(".plan-keep")
    assert "Saved for later" in page.inner_text(".plan-done")
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["day"] == "" and plans[0]["time"] is None, plans
    page.keyboard.press("Escape")
    assert "saved for later" in page.inner_text(".ticket .plan-note").lower()
    assert page.get_attribute(".ticket .want-btn", "aria-pressed") == "true", "the star shows it's saved"
    page.goto(site.base + "/me/plans/")
    page.wait_for_selector(".plans-app .plan-empty")
    assert page.locator(".plans-app .plan-item").count() == 0, "My plans keeps only dated plans"
    page.click(".plans-app a[href='/me/saved/']")
    page.wait_for_url("**/me/saved/")
    page.wait_for_selector(".saved-app .plan-item")
    item = page.inner_text(".saved-app .plan-item")
    assert "No day yet" in item and m["name"] in item and "Did you go" not in page.inner_text(".saved-app")
    page.click(".saved-app .plan-again")
    page.wait_for_selector("#plan-dialog[open]")
    page.fill("#plan-day", "2027-08-14")
    page.click(".plan-keep")
    assert page.is_visible(".plan-cal-part"), "with a day, the calendars are offered"
    plans = page.evaluate("AmbleDone.plans()")
    assert len(plans) == 1 and plans[0]["day"] == "2027-08-14", "the Someday plan got its day, not a second plan"
    page.keyboard.press("Escape")
    page.wait_for_selector(".saved-app .plan-empty")
    assert "Tap the star" in page.inner_text(".saved-app"), "an empty Saved for later says how to fill it"
    page.goto(site.base + "/me/plans/")
    page.wait_for_selector("#plans-next ~ .plan-list .plan-item")
    assert "saved for later" not in page.inner_text(".plans-app"), "nothing saved: no pointer line"


def t_did_you_go_marks_it_done_and_planned_ahead(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    put_plan(page, m, -3, -6)                                                # planned 3 days ahead, the day was 3 days ago
    page.reload()
    page.wait_for_selector(".done-box .plan-ask-box")
    assert "Did you go?" in page.inner_text(".plan-ask-box") and "You planned this for" in page.inner_text(".plan-ask-box")
    page.click(".plan-ask-box .plan-yes")
    page.wait_for_selector(".done-entry")
    c = page.evaluate("AmbleDone.list()[0]")
    want = page.evaluate(f"({JS_DAY})(-3)")
    assert c["via"] == "plan" and c["planned_at"] and page.evaluate("d => { const t = new Date(d); return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0'); }", c["done_at"]) == want, "marked on the plan's day"
    assert page.evaluate("AmbleDone.plans().length") == 0 and not page.is_visible(".plan-ask-box"), "the plan is cleared"
    assert any(s["id"] == "planned-ahead" for s in page.evaluate("AmbleStamps.earned()")), "Planned Ahead"
    assert "Planned Ahead" in page.inner_text(".done-box"), "and it lands right there"

    other = catalog["missions"][5]                                           # We didn't go: nothing marked
    page.goto(site.base + f"/missions/{other['id']}/")
    put_plan(page, other, -2, -5, "pppppp03")
    page.reload()
    page.click(".plan-ask-box .plan-no")
    page.wait_for_selector(".plan-ask-box", state="detached")
    assert page.evaluate("AmbleDone.forMission(%s).length" % json.dumps(other["full_id"])) == 0
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).plans_removed").count("pppppp03") == 1, "the removal reaches the profile"


def t_planned_ahead_needs_a_days_notice(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    put_plan(page, m, 0, 0)                                                   # planned this morning, for today
    page.reload()
    assert not page.is_visible(".plan-ask-box"), "today's plan isn't asked about yet"
    page.click(".done-mark")
    page.click(".profile-later")
    c = page.evaluate("AmbleDone.list()[0]")
    assert c["via"] == "plan", "marking it done uses the plan"
    assert not any(s["id"] == "planned-ahead" for s in page.evaluate("AmbleStamps.earned()")), "but a same-day plan isn't planning ahead"
    assert page.evaluate("AmbleDone.plans().length") == 0
    put_plan(page, m, 5, 0, "pppppp04")                                       # a later plan for the same mission stays
    put_plan(page, catalog["missions"][2], -70, -80, "pppppp05")              # 70 days past, never answered: cleared quietly
    assert [p["id"] for p in page.evaluate("AmbleDone.plans()")] == ["pppppp04"]


def t_plans_sync_with_the_profile(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    put_plan(page, catalog["missions"][4], 30, -1, "pppppp06")               # made before the profile: it moves in
    page.reload()
    page.click(".done-mark")
    start_profile(page)
    page.wait_for_selector("#profile-link")
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.click(".profile-dlg .btn.primary")
    page.click(".ticket .plan-btn")
    page.fill("#plan-day", "2027-07-04")
    with page.expect_download():
        page.click(".plan-ics")
    page.keyboard.press("Escape")
    page.wait_for_function("() => { const d = JSON.parse(localStorage.getItem('amble.done')); return !d.plans_dirty.length && !d.dirty.length; }")
    plans = site.intake.profiles[key]["plans"]
    assert sorted(p["day"] for p in plans.values()) == sorted([page.evaluate(f"({JS_DAY})(30)"), "2027-07-04"]), plans
    other = site.open("/me/#" + key)                                         # another device
    other.wait_for_selector(".profile-bar.is-saved")
    other.goto(site.base + "/me/plans/")
    other.wait_for_selector(".plan-item")
    assert other.locator(".plan-item").count() == 2 and "Sunday, July 4, 2027" in other.inner_text(".plans-app")
    other.wait_for_selector(".plans-app .saved-where:has-text('Saved to your profile')")
    other.click(".plan-item:has-text('July 4, 2027') .plan-remove")
    other.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).plans_removed.length")
    assert len(site.intake.profiles[key]["plans"]) == 1, "the removal reached the profile"
    page.evaluate("(() => { const s = JSON.parse(localStorage.getItem('amble.profile')); s.last = 0; localStorage.setItem('amble.profile', JSON.stringify(s)); })()")
    page.goto(site.base + "/me/plans/")                                      # (it checks for other devices' changes every 30 seconds)
    page.wait_for_function("() => document.querySelectorAll('.plan-item').length === 1")


def t_profile_button_goes_straight_to_the_profile(site, catalog):
    page = site.open("/about/")
    btn = page.locator(".top nav > a.nav-profile")
    assert btn.get_attribute("aria-expanded") is None and page.locator(".profile-menu").count() == 0, "no popup menu any more"
    assert page.locator('.menu-panel a[href="/contact/"]').count() == 1, "Support stays in More, as Contact"
    assert page.is_hidden(".nav-profile .nav-dot"), "no dot with nothing waiting"
    put_plan(page, catalog["missions"][1], -2, -6)                           # a plan whose day has passed: a honey dot
    page.reload()
    assert page.is_visible(".nav-profile .nav-dot") and "1 plan to check" in page.inner_text(".nav-profile .sr")
    btn.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/me/")
    page.wait_for_selector(".me-tab[data-tab='plans'] .me-tab-dot", state="visible")    # the same dot on the Plans tab
    assert "1 plan to check" in page.inner_text(".me-tab[data-tab='plans'] .me-tab-dot .sr")
    assert not page.locator(".me-tab-dot.is-reply").is_visible(), "red only for replies"
    page.click(".me-tab[data-tab='plans']")
    page.wait_for_selector(".plan-ask")
    page.click(".plan-ask .plan-no")
    page.wait_for_function("() => document.querySelector('.nav-profile .nav-dot').hidden")
    page.wait_for_selector(".me-tab[data-tab='plans'] .me-tab-dot", state="hidden")
    phone = site.open("/contact/", PHONE)
    phone.click(".top nav > a.nav-profile")
    phone.wait_for_url("**/me/")
    assert phone.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def t_no_profile_and_nothing_saved_gets_the_full_page(site, catalog):
    page = site.open("/me/")
    page.wait_for_selector(".me-welcome")
    assert page.inner_text(".me-welcome h2") == "Keep your stamps, plans and notes"
    assert [h.strip() for h in page.locator(".me-welcome h3").all_inner_texts()] == ["Start a free profile", "Open my profile", "Use this device for now"]
    assert page.is_hidden(".me-tabs") and page.is_hidden(".me-book") and page.is_hidden(".profile-bar"), "tabs and the empty book step aside"
    page.click(".me-welcome-lost")                     # Lost it? opens the recovery email form in the card
    assert page.is_visible(".me-welcome .me-lost-form") and page.evaluate("document.activeElement.id") == "me-lost"
    page.fill("#me-welcome-open", "nope")
    page.click(".me-welcome .me-open-form button")
    assert "doesn't look like a profile link" in page.inner_text(".me-welcome .form-status")
    page.click(".me-welcome-local")
    page.wait_for_selector(".me-book", state="visible")
    assert page.is_hidden(".me-welcome") and page.is_visible(".me-tabs")
    assert page.evaluate("document.activeElement.id") == "me-book-title", "focus lands on the stamp book"
    assert page.is_hidden(".profile-bar"), "nothing saved yet, so no nudge either"
    page.reload()
    page.wait_for_selector(".me-book", state="visible")
    assert page.locator(".me-welcome").count() == 0, "Use local for now is remembered"
    # a new browser: starting a profile from the full page leaves the normal profile
    other = site.open("/me/")
    other.click(".me-welcome-start")
    other.wait_for_selector(".profile-dlg[open]")
    other.click(".profile-dlg .profile-start")
    other.click(".profile-dlg .profile-continue")
    other.check("#profile-understand")
    other.click(".profile-dlg .profile-without")
    other.wait_for_selector("#profile-link")
    other.wait_for_selector(".me-welcome", state="hidden")
    other.keyboard.press("Escape")
    other.wait_for_selector(".profile-bar.is-saved")
    assert other.is_visible(".me-tabs")
    # the dialog's close event (which moves focus) is queued after Escape, so wait for it rather than read focus at once
    other.wait_for_function("() => document.activeElement && document.activeElement.tagName === 'H1'", timeout=3000)   # focus isn't lost when the full page goes


def t_local_nudge_explains_and_comes_back_with_a_new_stamp(site, catalog):
    m = catalog["missions"][2]
    page = site.open(f"/missions/{m['id']}/")
    page.evaluate("localStorage.setItem('amble.profile.declined', new Date().toISOString())")   # no offer dialog on Mark done
    mark(page)
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-nudge")
    assert page.locator(".me-welcome").count() == 0, "something saved: the normal profile with a nudge, not the full page"
    tip = page.locator(".profile-bar .toggletip")
    assert tip.get_attribute("aria-expanded") == "false"
    tip.click()
    assert page.is_visible(".toggletip-bubble") and tip.get_attribute("aria-expanded") == "true", "a tap or click opens it"
    assert "unless you keep a backup" in page.inner_text(".toggletip-bubble")
    page.mouse.move(5, 700)
    assert page.is_visible(".toggletip-bubble"), "clicked open, it stays open when the pointer leaves"
    page.keyboard.press("Escape")
    assert page.is_hidden(".toggletip-bubble")
    page.mouse.click(5, 700)
    page.hover(".profile-bar .toggletip")
    assert page.is_visible(".toggletip-bubble"), "and hover opens it"
    page.mouse.move(5, 700)
    assert page.is_hidden(".toggletip-bubble")
    phone = site.open("/me/", PHONE)
    phone.evaluate("d => localStorage.setItem('amble.done', d)", page.evaluate("localStorage.getItem('amble.done')"))
    phone.reload()
    phone.click(".profile-bar .toggletip")
    assert phone.is_visible(".toggletip-bubble"), "a tap on a phone opens it"
    box = phone.locator(".toggletip-bubble").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], "the bubble stays on screen"
    page.click(".me-nudge-keep")
    assert page.is_hidden(".profile-bar") and "earn a new stamp" in page.inner_text(".me-app .form-status")
    page.reload()
    page.wait_for_selector(".me-book")
    assert page.is_hidden(".profile-bar"), "Keep using local is remembered"
    page.goto(site.base + f"/missions/{catalog['missions'][5]['id']}/")
    mark(page)                                         # a second mission: no new stamp... unless it earns one
    page.goto(site.base + "/me/")
    page.wait_for_selector(".me-book")
    held = page.evaluate("JSON.parse(localStorage.getItem('amble.nudge.local'))")
    now = page.evaluate("AmbleStamps.held()")
    assert page.is_visible(".profile-bar.is-nudge") == any(k not in held for k in now), (held, now)
    page.evaluate("localStorage.setItem('amble.nudge.local', JSON.stringify(AmbleStamps.held().slice(1)))")   # one stamp is new since
    page.reload()
    page.wait_for_selector(".profile-bar.is-nudge")


def t_sign_out_confirm_on_the_profile_bar_clears_this_device(site, catalog):
    m = catalog["missions"][6]
    page = site.open(f"/missions/{m['id']}/")
    key = give_profile(site, page)
    mark(page)
    page.evaluate("""() => { localStorage.setItem('amble.zip', '97201');
      localStorage.setItem('amble.votes', JSON.stringify([{ pub: 'Vtestvote0000003', name: 'Picnic', role: 'voter' }]));
      localStorage.setItem('amble.voter', 'v'.repeat(22));
      localStorage.setItem('amble.submissions', JSON.stringify([{ ref: 'x1' }])); }""")
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')")
    page.click(".me-bar-out")
    chips = page.locator(".me-out-confirm .me-forget li").all_inner_texts()
    assert chips[0] == "1 mission done" and "Your list of votes" in chips and "Your ZIP code" in chips and "Forms you've sent" in chips, chips
    page.click(".me-out-yes")
    page.wait_for_selector(".me-welcome")
    assert page.evaluate("document.activeElement.id") == "me-welcome-title"
    assert "Signed out" in page.inner_text(".me-welcome .form-status")
    left = page.evaluate("['amble.profile', 'amble.zip', 'amble.votes', 'amble.voter', 'amble.submissions'].map(k => localStorage.getItem(k))")
    assert left == [None] * 5, left
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0
    assert key in site.intake.profiles and site.intake.profiles[key]["done"], "the profile, and what it holds, stay on the server"


def t_without_a_profile_delete_whats_on_this_device(site, catalog):
    m = catalog["missions"][7]
    page = site.open(f"/missions/{m['id']}/")
    page.evaluate("localStorage.setItem('amble.profile.declined', new Date().toISOString())")
    mark(page)
    page.evaluate("localStorage.setItem('amble.zip', '97201')")
    page.goto(site.base + "/me/settings/")
    assert page.locator(".me-sign-out, .me-bar-out").count() == 0 and "Sign out" not in page.inner_text(".me-app"), "no Sign out without a profile"
    assert page.inner_text("#me-remove-title") == "Delete what's on this device"
    page.click(".me-delete-open")
    assert page.is_visible(".me-delete-steps") and "Back up first" in page.inner_text(".me-delete-steps")
    assert "still count for your friends" in page.inner_text(".me-delete-local")
    assert "Your ZIP code" in page.locator(".me-delete-local .me-forget li").all_inner_texts()
    page.click(".me-delete-cancel")
    assert page.is_hidden(".me-delete-steps") and page.evaluate("document.activeElement.classList.contains('me-delete-open')")
    page.click(".me-delete-open")
    with page.expect_download() as saved:
        page.click('.me-delete-local button:has-text("Download a backup file")')
    assert saved.value.suggested_filename.startswith("amblebee-missions-")
    page.click(".me-delete-yes")
    assert "Tick the box first" in page.inner_text(".me-delete-local .form-status") and page.evaluate("document.activeElement.id") == "me-delete-ok"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 1, "nothing goes before the tick"
    page.check("#me-delete-ok")
    page.click(".me-delete-yes")
    page.wait_for_selector("text=Everything AmbleBee kept on this device is deleted")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.done')).done.length") == 0
    assert page.evaluate("localStorage.getItem('amble.zip')") is None


def t_add_to_calendar_in_the_popup(site, catalog):
    m = plan_mission(catalog)
    page = site.home()
    page.goto(site.base + "/#mission=" + m["full_id"].replace("/", "%2F") + "&from=page")
    page.wait_for_selector("#reveal-title")
    page.click(".ticket .plan-btn")
    page.wait_for_selector("#plan-dialog[open]")
    assert m["name"] in page.inner_text("#plan-dialog .gift-mission")
    page.keyboard.press("Escape")
    phone = site.open(f"/missions/{m['id']}/", PHONE)
    b = phone.locator(".ticket .plan-btn").bounding_box()
    assert b["width"] > 300, "a full-width row on phones"



def t_21_plus_badge_only_on_alcohol_missions(site, catalog):
    """min_age (Global Guidelines rule 1.6): a 21+ badge and the sober-ride note on the popup and the mission's page."""
    age = next(m for m in catalog["missions"] if m.get("min_age"))
    plain = next(m for m in catalog["missions"] if not m.get("min_age"))
    page = site.home()
    for m, want in ((age, True), (plain, False)):
        page.goto(site.base + "/#mission=" + m["full_id"].replace("/", "%2F") + "&from=page")
        page.wait_for_selector("#reveal-title")
        page.wait_for_function("t => document.querySelector('#reveal-title').textContent.includes(t)", arg=m["name"])
        badge = page.locator(".ticket .tags li.age")
        if want:
            assert badge.inner_text().strip() == f"{age['min_age']}+", "the popup shows 21+"
            assert "sober ride" in page.inner_text(".ticket .age-note")
        else:
            assert badge.count() == 0 and page.locator(".ticket .age-note").count() == 0, "no badge without min_age"
        mp = site.open(f"/missions/{m['id']}/")
        if want:
            assert mp.inner_text(".ticket .tags li.age").strip() == f"{age['min_age']}+", "the mission page shows 21+"
            assert "sober ride" in mp.inner_text(".ticket .notes")
            assert "21+" in mp.get_attribute('meta[name="description"]', "content")
        else:
            assert mp.locator(".ticket .tags li.age").count() == 0



# ---------- profiles and messages (docs/systems/profiles.md) ----------

def t_no_email_needs_i_understand(site, catalog):
    page = site.open(f"/missions/{catalog['missions'][3]['id']}/")
    page.click(".done-mark")
    page.click(".profile-dlg .profile-start")
    page.fill("#profile-name", "Max")
    page.click(".profile-dlg .profile-continue")
    page.wait_for_selector(".profile-caution", state="visible")
    assert "gone for good" in page.inner_text(".profile-caution")
    assert page.is_disabled(".profile-without"), "Continue without an email waits for I understand"
    page.click(".profile-add-email")
    assert page.locator(".profile-caution").is_hidden() and page.evaluate("document.activeElement.id") == "profile-email"
    page.click(".profile-dlg .profile-continue")
    assert not page.is_checked("#profile-understand"), "the tick isn't remembered"
    page.check("#profile-understand")
    page.click(".profile-without")
    page.wait_for_selector("#profile-link")
    assert "only way back in" in page.inner_text(".profile-dlg")
    made = [d for p_, d in site.intake.posts if p_ == "/profile"][-1]
    assert made["email"] == ""
    key = page.input_value("#profile-link").split("#", 1)[1]
    page.click(".profile-dlg .btn.primary")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    assert (site.intake.profiles[key]["prefs"] or {}).get("settings", {}).get("display_name") == "Max", "the display name goes to the profile"


def t_pin_on_a_new_device(site, catalog):
    key = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(22))
    m = catalog["missions"][2]
    site.intake.profiles[key] = {"done": {"r1": {"rid": "r1aaaa", "mission": m["full_id"], "slug": m["id"],
                                               "name": "A mission", "done_at": "2026-11-01T12:00:00Z", "snapshot": {}, "as_date": False,
                                               "rating": None, "note": "", "updated_at": "2026-11-01T12:00:00Z"}},
                                 "removed": [], "prefs": None, "email": True, "vault": {"wk": None, "we": None, "salt": None},
                                 "pin": "482913", "devices": set()}
    page = site.open("/me/#" + key)
    page.wait_for_selector(".profile-bar .me-pin-open")
    assert page.locator(".me-list li").count() == 0, "nothing comes in before the PIN"
    page.fill("#me-pin-open", "111222")
    page.click(".me-pin-open button[type=submit]")
    page.wait_for_selector(".pin-error:has-text('not the right PIN')")
    page.fill("#me-pin-open", "482913")
    page.click(".me-pin-open button[type=submit]")
    page.wait_for_selector(".profile-bar.is-saved")
    page.wait_for_selector(".me-list li")
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.profile')).device"), "this device keeps its token"


def t_settings_pin_and_devices(site, catalog):
    page = site.open("/me/settings/")
    key = give_profile(site, page)
    page.wait_for_selector(".me-pin-add")
    page.wait_for_function("() => !!JSON.parse(localStorage.getItem('amble.profile')).device")
    page.click(".me-pin-add")
    page.fill("#me-pin-new", "1234")
    page.fill("#me-pin-again", "1234")
    assert page.locator(".pin-four").is_visible(), "4 digits: 6 is safer"
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text('too easy')")
    page.fill("#me-pin-new", "5823")
    page.fill("#me-pin-again", "5832")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text(\"don't match\")")
    page.fill("#me-pin-again", "5823")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-security .form-status.bad:has-text('I understand')")   # no recovery email: the caution first
    page.check("#me-pin-understand")
    page.click(".me-pin-form button[type=submit]")
    page.wait_for_selector(".me-pin-change")
    assert site.intake.profiles[key]["pin"] == "5823"
    site.intake.profiles[key]["devices"].add("o" * 22)
    page.click(".me-devices-show")
    page.wait_for_selector(".device-list li")
    assert page.locator(".device-list li").count() == 2 and "This device" in page.inner_text(".device-list")
    page.click(".me-signout-others")
    page.wait_for_function("() => document.querySelectorAll('.device-list li').length === 1")
    assert len(site.intake.profiles[key]["devices"]) == 1


def t_messages_red_dot_and_reply(site, catalog):
    page = site.open("/me/")
    key = give_profile(site, page)
    now = datetime.now(timezone.utc)
    site.intake.profiles[key]["messages"] = {
        "c7": {"ref": "c7", "kind": "contact", "label": "Message", "title": "Winter pack?", "first_line": "Is there a winter pack?",
               "status": "Waiting on you", "created_at": (now - timedelta(days=2)).isoformat(), "last_at": now.isoformat(), "unread": True,
               "closed": False, "closed_at": None, "leaves_at": None,
               "thread": [{"who": "them", "at": (now - timedelta(days=2)).isoformat(), "body": "Is there a winter pack?"},
                          {"who": "us", "at": now.isoformat(), "body": "Not yet, but soon!"}]},
        "s3": {"ref": "s3", "kind": "idea", "label": "Suggestion", "title": "Lava caves", "first_line": "Great in winter",
               "status": "Declined", "created_at": (now - timedelta(days=100)).isoformat(), "last_at": (now - timedelta(days=85)).isoformat(),
               "unread": False, "closed": True, "closed_at": (now - timedelta(days=85)).isoformat(), "leaves_at": (now + timedelta(days=5)).isoformat(),
               "thread": [{"who": "them", "at": (now - timedelta(days=100)).isoformat(), "body": "Great in winter"}]}}
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 0; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    page.reload()
    page.wait_for_selector(".top .nav-profile .nav-dot.is-reply", state="visible")
    assert "1 new reply" in page.inner_text(".top .nav-profile .sr")
    assert page.locator(".top .nav-profile").get_attribute("aria-haspopup") is None, "the button is a plain link now"
    page.wait_for_selector(".me-tab[data-tab='messages'] .me-tab-dot.is-reply", state="visible")   # the same dot on the tab
    page.click(".me-tab[data-tab='messages']")
    page.wait_for_selector(".msg-list li")
    assert page.locator(".msg-list li").count() == 2 and "is-unread" in page.get_attribute(".msg-list li >> nth=0", "class")
    closed = page.inner_text(".msg-list li.is-closed")
    assert "removed in 5 days" in closed and page.locator(".msg-list li.is-closed .msg-countdown.is-soon").count() == 1, closed
    page.click(".msg-list a[href='#c7']")
    page.wait_for_selector(".msg-thread li >> nth=1")
    assert "AmbleBee" in page.inner_text(".msg-thread .msg-us") and "Not yet, but soon!" in page.inner_text(".msg-thread")
    page.fill("#msg-reply", "Thanks!")
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => document.querySelectorAll('.msg-thread li').length === 3")
    page.click(".msg-back a")
    page.wait_for_selector(".msg-list li")
    page.wait_for_selector(".top .nav-profile .nav-dot.is-reply", state="hidden")
    page.click(".msg-list a[href='#s3']")
    page.wait_for_selector(".msg-about")
    assert "removed from Messages" in page.inner_text(".msg-about") and page.locator("#msg-reply").count() == 0
    assert "Start a new message" in page.inner_text(".messages-app")


def t_display_name_fills_in_the_forms(site, catalog):
    page = site.open("/contact/")
    give_profile(site, page)
    # let the new profile's first sync (and its notes key) finish: a reload mid-request is reported by WebKit as an
    # "access control" error, which isn't one
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }")
    page.evaluate("AmbleDone.setSettings({ display_name: 'Max' })")
    page.wait_for_function("() => !JSON.parse(localStorage.getItem('amble.done')).prefs_dirty")
    page.reload()
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value("#contact-name") == "Max", "the display name fills in the contact name"
    assert "Filled in from your profile" in page.inner_text(".intake-form")
    page.goto(site.base + "/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.input_value(".intake-form input[name=name]") == "Max", "and the suggestion form's"


def t_forms_sign_in_box_and_link(site, catalog):
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    assert page.locator(".signin-box").is_visible(), "no profile: the sign-in box"
    page.click(".signin-skip")
    assert page.locator(".signin-box").count() == 0, "Continue without hides it"
    rep = site.open("/report/")
    rep.wait_for_selector(".intake-form", state="visible")
    assert rep.locator(".signin-box").count() == 0, "reports stay one tap away"
    key = give_profile(site, page)
    page.wait_for_selector(".intake-form", state="visible")
    assert page.locator(".signin-box").count() == 0 and "Linked to your profile" in page.inner_text(".signed-in-line")
    page.fill("#contact-name", "Max")
    page.fill("#contact-email", "max@example.com")
    page.fill("#contact-subject", "Hello")
    page.fill("#contact-message", "Is there a winter pack?")
    page.wait_for_timeout(1200)                                   # the bot check wants a person-sized pause
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done", state="visible")
    sent = [h for p_, h in site.intake.headers if p_ == "/contact"][-1]
    assert sent.get("authorization") == "Profile " + key and sent.get("x-amble-device"), sent

# ---------- votes with friends (docs/systems/voting.md) ----------

def t_start_a_vote_from_a_mission(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open(f"/missions/{m1['id']}/")
    key = give_profile(site, page)
    page.click(".plan-slot .vote-start")
    page.wait_for_selector(".vote-builder")
    assert m1["name"] in page.inner_text(".vote-picks"), "the mission comes along"
    page.fill("#v-search", m2["name"][:6])
    page.click(f".vote-add:has-text('{m2['name']}')")
    page.fill("#v-name", "4th of July plans")
    # typed by hand, digit by digit, the whole year fits (it used to stop after one digit: 05/20/1997 became 09/09/0001)
    if os.environ.get("SMOKE_ENGINE", "chromium") == "chromium":
        page.evaluate("document.getElementById('v-day').dataset.mark = 'same'")
        page.click("#v-day")
        page.keyboard.press("Home")
        page.keyboard.type(f"0520{datetime.now().year + 1}", delay=40)
        assert page.input_value("#v-day") == f"{datetime.now().year + 1}-05-20", page.input_value("#v-day")
        assert page.evaluate("document.getElementById('v-day').dataset.mark") == "same", "the box isn't rebuilt while typing"
    before = len(site.intake.votes)
    page.fill("#v-day", "0002-10-31")                             # a year typed by hand skips the picker's limits
    page.dispatch_event("#v-day", "change")
    page.click(".vote-go")
    page.wait_for_selector(".vote-builder .form-status.bad:has-text('two years ahead')")
    assert len(site.intake.votes) == before, "a day in year 2 never reaches the server"
    july4 = f"{datetime.now().year + 1}-07-04"
    page.fill("#v-day", july4)
    page.dispatch_event("#v-day", "change")
    page.click(".vote-go")
    page.wait_for_selector(".vote-shared #vote-link")
    v = list(site.intake.votes.values())[-1]
    assert v["creator"] == key and [o["mission"] for o in v["options"]] == [m1["full_id"], m2["full_id"]], v["options"]
    assert v["sent"]["for_date"] == july4 and v["sent"]["hours"] == 24 and v["sent"]["names_public"] is True
    assert page.input_value("#vote-link").endswith("/vote/?v=" + v["pub"]), "the link keeps the vote where apps like Discord can't drop it"
    assert page.evaluate("JSON.parse(localStorage.getItem('amble.vote.draft'))") is None, "the draft is cleared once it starts"


def t_vote_then_the_results_become_a_plan(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    owner = give_profile(site, page)
    pub = "Vtestvote0000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Saturday plans", "for_date": "2026-01-03",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": owner, "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    friend = site.open("/vote/#" + pub)
    friend.wait_for_selector(".vote-option")
    head = friend.inner_text(".vote-head")
    assert "You're invited to vote!" in head and "Saturday plans" in head and "Started by Max" in head, head
    assert friend.locator(".flip-clock .flip").count() == 3, "the flip-clock countdown"
    assert "0 people have voted" in friend.inner_text(".vote-count")
    friend.click(".vote-option >> nth=0 >> .vote-expand")
    friend.focus(".vote-option >> nth=1 >> .vote-option-tap")
    friend.keyboard.press("Space")                     # picking from the keyboard: focus stays on the option, details stay open
    assert friend.evaluate("document.activeElement.matches('.vote-option:nth-child(2) .vote-option-tap[aria-pressed=true]')"), \
        "the picked option keeps focus"
    assert friend.locator(".vote-option >> nth=0 >> .vote-more").is_visible(), "details opened before picking stay open"
    friend.fill("#vote-name", "Sam")
    friend.click(".vote-cast")
    friend.wait_for_selector(".vote-in")
    token = friend.evaluate("JSON.parse(localStorage.getItem('amble.voter'))")
    assert site.intake.votes[pub]["ballots"][token] == {"choice": [2], "name": "Sam"}, site.intake.votes[pub]["ballots"]
    assert "Sam" in friend.inner_text(".vote-voted"), "Voted so far shows the name"
    friend.click(".vote-option >> nth=1 >> .vote-expand")
    assert friend.locator(".vote-option >> nth=1 >> .vote-more").is_visible(), "each mission opens for its details"
    site.intake.finish_vote(site.intake.votes[pub])
    friend.reload()
    friend.wait_for_selector(".podium")
    assert "And the winner is" in friend.inner_text(".vote-head") and m2["name"] in friend.inner_text(".vote-plan")
    plans = friend.evaluate("JSON.parse(localStorage.getItem('amble.done')).plans")
    assert any(p["source"] == "vote" and p["vote_id"] == pub and p["mission"] == m2["full_id"] for p in plans), "the winner is this voter's own plan"
    assert friend.locator(".vote-didyougo").count() == 1, "the day has passed: Did you go?"
    assert friend.evaluate(f"JSON.parse(localStorage.getItem('amble.votes')).find(x => x.pub === '{pub}').seen") is True, "the ended vote's been seen"


def t_expired_vote_links(site, catalog):
    """WEB-4: a vote that was cancelled says so, and one that's gone (30 days after it ended) says it was removed.
    Both offer to start a new one, and neither is an error."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    pub = "Vcancelled000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Rainy Sunday", "for_date": "2026-01-04",
                              "status": "cancelled", "closes_at": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": "someone-else", "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page = site.open("/vote/#" + pub)
    page.wait_for_selector(".vote-head:has-text('cancelled')")
    body = page.inner_text("#vote-app") if page.locator("#vote-app").count() else page.inner_text("main")
    assert "no results" in body and page.locator("a[href='/vote/new/']").count() >= 1, body
    assert page.locator(".vote-cast").count() == 0, "no voting on a cancelled vote"
    page = site.open("/vote/#Vgone00000000001")
    page.wait_for_selector("h2:has-text('This vote has been removed')")
    assert "30 days after they end" in page.inner_text("main") and page.locator("a[href='/vote/new/']").count() >= 1
    assert page.locator(".form-status.bad").count() == 0, "a removed vote isn't shown as an error"


def t_a_failed_ballot_says_so_and_can_be_cast_again(site, catalog):
    """WEB-4: casting a vote while the server is in trouble or unreachable says what happened, never "Your vote is in",
    and the same vote goes through once it's back."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    pub = "Vfailedballot001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Friday night", "for_date": "2026-01-09",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": "someone-else", "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page = site.open("/vote/#" + pub)
    page.wait_for_selector(".vote-option")
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    try:
        site.intake.mode = "raw502"
        page.click(".vote-cast")
        page.wait_for_selector("text=hit a snag")
        site.intake.mode = "down"
        page.click(".vote-cast")
        page.wait_for_selector("text=couldn't reach our server")
        assert "Your vote is in" not in page.inner_text("main") and not site.intake.votes[pub]["ballots"]
        assert page.is_enabled(".vote-cast"), "the button is back for another try"
    finally:
        site.intake.mode = "up"
    page.click(".vote-cast")
    page.wait_for_selector(".vote-in")
    assert len(site.intake.votes[pub]["ballots"]) == 1


def t_finishing_a_vote_asks_first(site, catalog):
    """Finish is easy to tap by mistake on a phone and can't be undone (Adam), so the first tap asks, the second finishes."""
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    owner = give_profile(site, page)
    pub = "Vtestfinish00001"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Friday plans", "for_date": "2027-01-08",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": owner, "started_by": "Max", "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page.goto(site.base + "/vote/#" + pub)
    page.wait_for_selector(".vote-finish")
    page.click(".vote-finish")
    assert "Finish now?" in page.inner_text(".vote-finish"), "the first tap asks"
    assert site.intake.votes[pub]["status"] == "open", "and finishes nothing"
    page.click(".vote-finish")
    page.wait_for_selector(".vote-finish", state="detached")
    assert site.intake.votes[pub]["status"] == "finished", "the second tap finishes it"


def t_put_it_to_a_vote_stamp(site, catalog):
    m = plan_mission(catalog)
    page = site.open(f"/missions/{m['id']}/")
    put_plan(page, m, -2, -2, "vvvvvv01")
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('amble.done'));
        st.plans.forEach(p => { p.source = 'vote'; p.vote_id = 'Vtestvote0000003'; p.vote_name = 'Saturday plans'; });
        localStorage.setItem('amble.done', JSON.stringify(st)); }""")
    page.reload()
    page.wait_for_selector(".done-box .plan-ask-box")
    page.click(".plan-ask-box .plan-yes")
    page.wait_for_selector(".done-entry")
    assert page.evaluate("AmbleDone.list()[0].via") == "vote"
    earned = [s["id"] for s in page.evaluate("AmbleStamps.earned()")]
    assert "put-it-to-a-vote" in earned and "planned-ahead" not in earned, earned
    assert "Put It to a Vote" in page.inner_text(".done-box")


def t_share_a_vote_and_open_it_on_a_phone(site, catalog):
    m1, m2 = catalog["missions"][2], catalog["missions"][3]
    page = site.open("/")
    key = give_profile(site, page)
    pub = "Vtestvote0000004"
    site.intake.votes[pub] = {"pub": pub, "kind": "friends", "style": "pick", "name": "Game night", "for_date": "2027-01-09",
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                              "profiles_only": False, "names_public": True, "creator": key, "ballots": {},
                              "options": [{"id": 1, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 2, "mission": m2["full_id"], "slug": m2["id"], "name": m2["name"], "place": "", "season": ["any"]}]}
    page.goto(site.base + "/vote/#" + pub)
    page.wait_for_selector(".vote-share")
    assert page.input_value("#vote-share-link").endswith("/vote/?v=" + pub), "anyone can copy the vote's link"
    page.click(".vote-qr-show")
    assert page.locator(".vote-share .vote-qr svg").count() == 1, "and show its QR code"
    page.click(".vote-phone-show")
    phone_link = page.input_value("#vote-phone-link")
    assert "/me/?next=" in phone_link and phone_link.endswith("#" + key) and page.locator(".vote-phone svg").count() == 1, phone_link
    phone = site.open("/about/")                                      # another device
    phone.goto(phone_link)
    phone.wait_for_url("**/vote/?v=" + pub)
    phone.wait_for_selector(".vote-share")
    assert phone.evaluate("JSON.parse(localStorage.getItem('amble.profile')).key") == key, "signed in on the phone"
    assert phone.locator(".vote-phone-show").count() == 1, "as the person who started it"
    friend = site.open("/vote/?v=" + pub)                                  # the link as shared now
    friend.wait_for_selector(".vote-share")
    assert friend.locator(".vote-phone-show").count() == 0, "friends get the vote's link, never the profile one"

    # Voted so far, for the person who started it: one line of names; a tap hides one (greyed here, gone for others)
    site.intake.votes[pub]["ballots"] = {"a": {"choice": [1], "name": "Max W"}, "b": {"choice": [2], "name": "Chelsie"},
                                         "c": {"choice": [1], "name": "LE"}, "d": {"choice": [2], "name": None}}
    page.reload()
    page.wait_for_selector(".vote-voted .voted-name")
    assert page.inner_text(".vote-voted .voted-line") == "Max W, Chelsie, LE, plus 1 other person", page.inner_text(".vote-voted .voted-line")
    page.click(".voted-name:has-text('LE')")
    page.wait_for_selector(".voted-name.is-hidden:has-text('LE')")
    assert page.get_attribute(".voted-name.is-hidden", "aria-pressed") == "true"
    friend.reload()
    friend.wait_for_selector(".vote-voted .voted-line")
    assert friend.inner_text(".vote-voted .voted-line") == "Max W, Chelsie, plus 2 other people", "others don't see a hidden name"


def t_votes_in_the_menu(site, catalog):
    page = site.open("/")
    page.evaluate("""localStorage.setItem('amble.votes', JSON.stringify([{ pub: 'Vtestvote0000002', name: 'Movie night', role: 'voter',
                     closes_at: new Date(Date.now() - 60000).toISOString() }]))""")
    page.reload()
    page.wait_for_selector(".top .nav-profile .nav-dot", state="visible")
    page.click(".top .nav-profile")
    page.wait_for_url("**/me/")
    page.wait_for_selector(".me-tab[data-tab='votes'] .me-tab-dot", state="visible")   # the ended vote's dot is on Votes
    assert page.locator(".me-welcome:visible").count() == 0, "a list of votes counts as something saved here"
    page.click(".me-tab[data-tab='votes']")
    page.wait_for_selector(".vote-app .vote-row")
    assert "Movie night" in page.inner_text(".vote-app")


def t_header_stays_on_one_line(site, catalog):
    page = site.open("/about/", viewport={"width": 880, "height": 700})
    page.wait_for_function("() => document.querySelectorAll('.top nav > a.is-folded').length > 0")
    brand = page.locator(".top .brand").bounding_box()
    nav = page.locator(".top nav").bounding_box()
    assert nav["y"] < brand["y"] + brand["height"] and nav["height"] < 64, "the links sit beside the logo, not on a line below"
    folded = page.eval_on_selector_all(".top nav > a.is-folded", "els => els.map(e => e.textContent)")
    assert "Bee trail" in folded, folded
    assert page.locator(".top .menu summary .menu-burger").is_visible(), "More shows its three lines"
    page.click(".top .menu summary")
    assert page.locator(".menu-panel a.is-folded:has-text('Bee trail')").is_visible(), "what didn't fit is in More"
    wide = site.open("/about/", viewport={"width": 1400, "height": 700})
    wide.wait_for_selector(".top nav > a")
    wide.wait_for_timeout(300)
    left = wide.eval_on_selector_all(".top nav > a.is-folded", "els => els.map(e => e.textContent)")
    assert left in ([], ["Bee trail"]), f"with room, everything (or all but the last) stays in the bar: {left}"   # browsers measure text a little differently

def t_start_mission_bar(site, catalog):
    """Start mission puts a small bar at the top of every page, with the photo prompts to tick off, until the
    mission is marked done or stopped; Your profile shows it too (site/js/current.js)."""
    m = next(x for x in catalog["missions"] if len(x.get("steps") or []) >= 3 and x["pack"] != "anywhere")
    page = site.open(f"/missions/{m['id']}/")
    page.on("dialog", lambda d: d.accept())
    page.click(".mstart")
    page.wait_for_selector("#on-mission .mbar-step")
    assert m["name"] in page.inner_text("#on-mission") and page.inner_text(".mstart") == "You're on this one"
    assert page.locator(".mbar-step").count() == len(m["steps"][:12]), "the prompts show right away"
    assert "null" not in page.inner_text("body"), "no stray text"
    page.click(".mbar-step >> nth=0")
    assert page.inner_text(".mbar-prog").startswith("1 of "), page.inner_text(".mbar-prog")
    other = page
    other.goto(site.base + "/about/")   # a page without done.js: the bar still shows, with the tick
    other.wait_for_selector("#on-mission")
    assert other.inner_text(".mbar-prog").startswith("1 of ") and "null" not in other.inner_text("body")
    other.click(".mbar-done")
    other.wait_for_url(f"**/missions/{m['id']}/#done")
    other.wait_for_timeout(400)
    assert other.evaluate("document.activeElement.className").find("done-mark") >= 0, "the bar's Mark done points at the mission's own"
    other.click(".done-mark")
    other.wait_for_selector("#on-mission", state="detached")
    d = other.evaluate("JSON.parse(localStorage.getItem('amble.done'))")
    assert any(c["mission"] == m["full_id"] for c in d["done"]) and "current" not in d["settings"], "done ends the mission"
    other.keyboard.press("Escape")
    other.click(".mstart")
    other.wait_for_selector("#on-mission")
    other.goto(site.base + "/me/")
    other.wait_for_selector(".current-card")
    assert m["name"] in other.inner_text(".current-slot") and other.locator(".current-slot .mbar-step").count() == len(m["steps"][:12])
    other.click(".mbar-x")
    other.click(".mbar-stop-yes")
    other.wait_for_selector("#on-mission", state="detached")
    assert "current" not in other.evaluate("JSON.parse(localStorage.getItem('amble.done')).settings"), "stopping clears it"
    phone = site.open(f"/missions/{m['id']}/", PHONE)
    phone.click(".mstart")
    phone.wait_for_selector("#on-mission")
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the bar fits a phone"


def t_all_missions_toolbar_is_there_before_the_catalog(site, catalog):
    """The toolbar is drawn before catalog.json arrives, so the list doesn't jump down when it does; a Set made while it
    loads still counts, the moods' pill moves to the one picked, and with no catalog the toolbar goes and the list stays."""
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    held = []
    ctx.route("**/catalog.json*", lambda route: held.append(route))

    def opened():
        held.clear()
        page = ctx.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        page.on("pageerror", lambda e: site.errors.append(f"/search/: {e}"))
        page.goto(site.base + "/search/?in=missions")
        page.wait_for_selector(".pf-tray .pf-search")
        assert held and not page.locator(".pf-panel").count(), "the toolbar is there while the catalog is still on its way"
        return page

    page = opened()
    top = page.evaluate("document.querySelector('.pack-cards').getBoundingClientRect().top")
    held[0].continue_()
    page.wait_for_selector(".pf-panel", state="attached")
    assert page.evaluate("document.querySelector('.pack-cards').getBoundingClientRect().top") == top, "the list didn't move"
    assert page.locator(".pf-pack option").count() > 2, "the pack menu got its packs"
    pill = "document.querySelector('.pf-modes .seg-thumb').getBoundingClientRect().left"
    first = page.evaluate("document.querySelector('.pf-modes label > span').getBoundingClientRect().left")
    page.wait_for_selector(".pf-modes.seg-live")
    assert abs(page.evaluate(pill) - first) < 2, "the pill starts on Anything"
    page.click(".pf-modes label:has-text('An adventure')")
    page.wait_for_timeout(400)
    assert page.evaluate(pill) > first + 20, "and slides to the one picked"
    page.close()

    page = opened()
    assert page.is_disabled(".pf-sort:not(.pf-pack) option[value=near]"), "no place yet: no distance sorts"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    assert page.url == site.base + "/search/?in=missions", "the form doesn't send the page away"
    held[0].continue_()
    page.wait_for_selector(".pack-cards .pf-dist")
    assert "97201" in page.inner_text(".pf-place-msg") and page.input_value(".pf-sort:not(.pf-pack)") == "near", "the early Set counts"
    ctx.close()

    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route("**/catalog.json*", lambda route: route.fulfill(status=500, body=""))
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.goto(site.base + "/search/")
    page.wait_for_function("() => !document.querySelector('.pack-filters').children.length")
    assert page.locator(".pack-cards a.card:visible").count() > 2, "no catalog: no toolbar, the full list"
    ctx.close()


def t_pack_page_filters_and_sort(site, catalog):
    """A pack page narrows and sorts its own cards with the homepage's filters (site/js/packfilter.js), and the
    popup ticket's "Mission 3 in Amble Oregon" links to the pack page."""
    pack = max({x["pack"] for x in catalog["missions"]}, key=lambda p: sum(1 for x in catalog["missions"] if x["pack"] == p))
    ms = [x for x in catalog["missions"] if x["pack"] == pack]
    page = site.open(f"/packs/{pack}/")
    page.wait_for_selector(".pf-bar")
    total = page.locator(".pack-cards a.card").count()
    assert total == len(ms), (total, len(ms))
    page.click(".pf-modes label:has-text('A date')")
    dates = sum(1 for x in ms if x["mode"] in ("date", "both"))
    assert page.locator(".pack-cards a.card:visible").count() == dates, "mood: dates and both"
    page.click(".pf-more")
    page.click(".pf-panel [data-pf=cost] label:has-text('Free')")
    free = sum(1 for x in ms if x["mode"] in ("date", "both") and x["cost"] == "free")
    assert page.locator(".pack-cards a.card:visible").count() == free
    assert (page.inner_text(".pf-count") == f"Showing {free} of {total}") if free < total else True
    page.click(".pf-panel .filters-bar .linkish")
    assert page.locator(".pack-cards a.card:visible").count() == total and page.inner_text(".pf-count") == ""
    page.select_option(".pf-sort", "az")
    names = page.eval_on_selector_all(".pack-cards a.card h2", "e => e.map(x => x.textContent)")
    assert names == sorted(names, key=str.lower) or names[0] <= names[-1], names[:3]
    page.select_option(".pf-sort", "new")
    first = page.get_attribute(".pack-cards a.card >> nth=0", "href")
    newest = max(ms, key=lambda x: (x.get("released") or x.get("checked") or ""))
    assert (newest.get("released") or newest.get("checked") or "") == max((x.get("released") or x.get("checked") or "") for x in ms)
    assert first.strip("/").split("/")[-1] in {x["id"] for x in ms if (x.get("released") or x.get("checked") or "") == (newest.get("released") or newest.get("checked") or "")}
    home = site.home(f"/#mission={ms[0]['full_id']}")
    home.wait_for_selector(".ticket .source a")
    assert home.get_attribute(".ticket .source a", "href") == f"/packs/{pack}/"


def t_pack_page_distance_from_a_zip(site, catalog):
    """A pack page's Distance from box sorts closest or farthest first and shows each card's distance."""
    pack = "oregon" if any(x["pack"] == "oregon" for x in catalog["missions"]) else catalog["missions"][0]["pack"]
    page = site.open(f"/packs/{pack}/")
    page.wait_for_selector(".pf-place")
    assert page.is_disabled(".pf-sort option[value=near]"), "no place yet: no distance sorts"
    page.fill(".pf-place", "97201")
    page.click(".pf-from button")
    page.wait_for_selector(".pack-cards .pf-dist")
    assert page.input_value(".pf-sort") == "near" and "97201" in page.inner_text(".pf-place-msg")
    def miles():
        out = []
        for t in page.eval_on_selector_all(".pack-cards a.card", "e => e.map(c => (c.querySelector('.pf-dist') || {}).textContent || '')"):
            if t:
                out.append(0.05 if t.startswith("under") else float(t.split()[0]))
        return out
    near = miles()
    assert near == sorted(near) and len(near) > 1, near[:5]
    page.select_option(".pf-sort", "far")
    far = miles()
    assert far == sorted(far, reverse=True), far[:5]
    page.fill(".pf-place", "Nowhere Special, ZZ")
    page.click(".pf-from button")
    page.wait_for_selector(".pf-place-msg >> text=Couldn't find")


def t_contribute_page_polls(site, catalog):
    """AmbleBee's own polls live on Contribute, with suggesting a mission and a link to report a problem."""
    m1 = catalog["missions"][2]
    pub = "Opoll00000000001"
    site.intake.votes[pub] = {"pub": pub, "kind": "official", "style": "pick", "name": "Which pack next?", "for_date": None,
                              "status": "open", "closes_at": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
                              "profiles_only": False, "names_public": False, "creator": None, "ballots": {}, "allow_other": True,
                              "options": [{"id": 1, "mission": None, "slug": None, "name": "Montana", "place": None, "explain": "Big skies", "season": ["any"]},
                                          {"id": 2, "mission": m1["full_id"], "slug": m1["id"], "name": m1["name"], "place": "", "season": ["any"]},
                                          {"id": 3, "mission": None, "slug": None, "name": "Utah", "place": None, "explain": None, "season": ["any"]}]}
    page = site.open("/contribute/")
    page.wait_for_selector(".poll-rows .poll-row")
    assert page.locator(".suggest-paths a[href='/suggest/idea/']").count() == 1, "suggesting a mission moved here"
    assert page.locator(".contact-paths a[href='/report/']").count() == 1, "report a problem is linked"
    row = page.locator(".poll-row")
    assert row.count() == 1
    text = row.inner_text()
    assert "Which pack next?" in text and "Closes in" in text, "an open poll: its question and when it closes"
    assert "Montana" not in text and page.locator(".poll-pick").count() == 0, "no options on Contribute: they're on the poll's page"
    assert page.get_attribute(".poll-go", "href") == f"/poll/?p={pub}" and page.inner_text(".poll-go") == "Vote now →"
    page.goto(site.base + f"/poll/?p={pub}&pick=other")         # a shared link with a pick still fills it in
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'poll-other'")
    page.goto(site.base + "/contribute/")
    page.wait_for_selector(".poll-rows .poll-row")
    page.click(".poll-go")                                       # the whole voting process, from Contribute to a recorded vote
    page.wait_for_url("**/poll/?p=" + pub)
    page.wait_for_selector(".vote-cast")
    page.locator(".vote-option", has_text="Montana").locator("button").first.focus()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.matches('.vote-option:nth-child(1) .vote-option-tap[aria-pressed=true]')"), \
        "the picked option keeps focus"
    page.click(".vote-cast")
    for _ in range(50):
        if site.intake.votes[pub]["ballots"]: break
        page.wait_for_timeout(100)
    assert site.intake.votes[pub]["ballots"], "the vote is recorded"
    for width in (390, 1280):                                    # phone and desktop: nothing spills sideways
        page.set_viewport_size({"width": width, "height": 800})
        page.goto(site.base + "/contribute/")
        page.wait_for_selector(".poll-rows .poll-row")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"no sideways scroll at {width}px"
        box = page.locator(".poll-go").bounding_box()
        assert box and box["width"] > 40 and box["height"] >= 38, "Vote now is easy to tap"
    v = site.intake.votes[pub]
    v["opens_at"] = (datetime.now(timezone.utc) + timedelta(hours=2, minutes=5, seconds=30)).isoformat()
    page.reload()
    page.wait_for_selector(".poll-list a")
    assert "Coming up" in page.inner_text(".poll-app"), "a scheduled poll is listed as coming up"
    page.click(".poll-list a:has-text('Which pack next?')")
    page.wait_for_url("**/poll/?p=" + pub)
    page.wait_for_selector(".poll-clock")
    assert page.locator(".suggest-paths").count() == 0, "a poll has its own page, not inside Contribute"
    clock = page.inner_text(".poll-clock")
    assert "Poll opens in" in clock and page.locator(".poll-clock .flip").count() == 3, "the flip clock: hours, minutes, seconds"
    assert page.inner_text(".poll-clock .flip >> nth=0") .startswith("02"), clock
    assert page.get_attribute(".vote-share .link-box", "value").endswith("/poll/?p=" + pub), "share links to the poll itself"
    assert page.locator("meta[property='og:url']").count() == 0, "link previews open the poll that was shared, not Contribute"
    assert page.locator(".vote-cast").count() == 0 and page.locator(".vote-option").count() == 3, "options shown, no voting yet"
    assert page.locator(".vote-option.is-picked").count() == 0, "shown, not picked"
    v["opens_at"] = None
    page.reload()
    page.wait_for_selector(".vote-option")
    assert "Poll closes in" in page.inner_text(".poll-clock") and page.locator(".poll-clock .flip").count() == 4, "a days card while days are left"
    assert page.inner_text(".poll-clock .flip >> nth=0").replace("\n", " ").lower().startswith(("09 days", "10 days")), page.inner_text(".poll-clock")
    assert page.locator(".vote-expand").count() == 0, "no dropdowns on AmbleBee polls"
    assert "Big skies" in page.inner_text(".vote-option >> nth=0 >> small"), "the explanation shows right under the name"
    assert page.locator(".vote-count").count() == 0 and "voted" not in page.inner_text(".poll-app"), "no vote count on a public poll"
    head = page.inner_text(".vote-head")
    assert "AmbleBee poll" in head and "AmbleBee makes the final call" in head, head
    assert page.eval_on_selector("#poll-other", "e => getComputedStyle(e).borderTopLeftRadius") == "12px", "the Other box is rounded"
    box = page.locator(".poll-other-card #poll-other").bounding_box(); tap = page.locator(".poll-other-card .vote-option-tap").bounding_box()
    card = page.locator(".poll-other-card").bounding_box()
    assert box["y"] >= tap["y"] + tap["height"] - 2 and box["y"] + box["height"] <= card["y"] + card["height"], "two rows: Other and its line, then the box, inside the card"
    assert "your opinion matters" in page.inner_text(".poll-other-card")
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    page.fill("#poll-other", "Idaho")
    assert page.locator(".vote-option.is-picked").count() == 1 and "Other" in page.inner_text(".vote-option.is-picked"), \
        "typing an idea picks Other and drops Montana: never both"
    page.click(".vote-option >> nth=0 >> .vote-option-tap")
    assert "Montana" in page.inner_text(".vote-option.is-picked") and page.locator(".vote-option.is-picked").count() == 1, "and back"
    page.click(".vote-cast")
    page.wait_for_selector(".vote-in")
    b = list(site.intake.votes[pub]["ballots"].values())[0]
    assert b["choice"] == [1] and "other" not in b, b
    v = site.intake.votes[pub]
    v.update(status="finished", result={"scores": [{"option": 1, "points": 1, "place": 1}, {"option": 2, "points": 0, "place": 2}], "voters": 1, "winner": 1},
             staff={"pick": 2, "reason": "Closer for most of you.", "decided_at": datetime.now(timezone.utc).isoformat()})
    page.reload()
    page.wait_for_selector(".poll-results")
    text = page.inner_text(".poll-results")
    assert page.locator(".poll-results .vote-option.is-winner").count() == 1 and "Montana" in page.inner_text(".poll-results .is-winner"), "✓ on the most votes"
    assert page.locator(".poll-results button.vote-option-tap").count() == 0, "results can't be tapped"
    assert page.get_attribute(".poll-results .is-winner", "style").replace(" ", "") == "--share:100%;", "the bar shows its share"
    assert "Montana" in text and ("Staff pick: " + m1["name"]) in text and "Closer for most of you." in text, text
    assert "100%" in text and "voted" not in text and " vote" not in text, "results show shares, never how many voted"
    contact = site.open("/contact/")
    assert contact.locator(".contact-paths a[href='#message']").count() == 0, "no Send a message card: the form is right below"
    assert contact.locator(".contact-paths a[href='/report/']").count() == 1, "report a problem stays on Contact"



def t_had_my_say_stamp(site, catalog):
    """Voting in an AmbleBee poll while signed in earns Had My Say: it lands on the poll page and sits in the stamp book."""
    page = site.open("/")
    give_profile(site, page)
    # let the homepage's first sync (and its notes key) finish: leaving mid-request is reported as an error in WebKit
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0 && p.dk; }")
    pub = "Opoll00000000002"
    site.intake.votes[pub] = {"pub": pub, "kind": "official", "style": "pick", "name": "Next pack?", "for_date": None, "status": "open",
                              "closes_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), "profiles_only": False,
                              "names_public": False, "creator": None, "ballots": {},
                              "options": [{"id": 1, "mission": None, "name": "Montana", "explain": None}, {"id": 2, "mission": None, "name": "Utah", "explain": None}]}
    page.goto(site.base + "/poll/?p=" + pub)
    page.wait_for_selector(".vote-option")
    page.click(".vote-option >> nth=1 >> .vote-option-tap")
    page.click(".vote-cast")
    page.wait_for_selector(".stamp-landing")
    assert "Had My Say" in page.inner_html(".stamp-landing") or page.locator(".stamp-landing img[src='/stamps/had-my-say.svg']").count() == 1
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='had-my-say']")
    page.click(".stamp[data-key='had-my-say']")
    assert "by voting in an AmbleBee poll" in page.inner_text(".stamp-dialog-body")


def t_thank_you_stamp_lands_once(site, catalog):
    """A thank-you stamp given from the admin (Valuable Feedback, for Adam) lands on the homepage once, with its reason,
    then lives in the stamp book."""
    page = site.open("/")
    key = give_profile(site, page)
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.last > 0; }")
    site.intake.profiles[key]["gifts"] = {"valuable-feedback": "2026-11-19"}
    # a page checks for news at most every 30 seconds; pretend the last check was long ago
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    page.reload()
    page.wait_for_selector(".home-gift")
    text = page.inner_text(".home-gift")
    assert "Valuable Feedback" in text and "Your feedback made real changes to AmbleBee." in text and "Thank you!" in text, text
    assert page.locator(".home-gift img[src^='/stamps/valuable-feedback.svg']").count() == 1
    page.reload()
    page.wait_for_function("() => { const p = JSON.parse(localStorage.getItem('amble.profile') || 'null'); return p && p.gifts && p.gifts['valuable-feedback']; }")
    page.wait_for_timeout(300)
    assert page.locator(".home-gift").count() == 0, "it lands once"
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='valuable-feedback']")
    page.click(".stamp[data-key='valuable-feedback']")
    body = page.inner_text(".stamp-dialog-body")
    assert "A thank-you from AmbleBee, given Nov 19, 2026" in body and "Your feedback made real changes" in body, body


def t_stamp_share_and_counts_from_the_sync(site, catalog):
    """The sync sends the book's stamp names (only), and the pop-up shows how common a stamp is once the server has totals."""
    page = site.open("/")
    key = give_profile(site, page)
    done_list(page, [catalog["missions"][0]["full_id"]])
    page.evaluate("() => { const p = JSON.parse(localStorage.getItem('amble.profile')); p.last = 1; p.since = null; localStorage.setItem('amble.profile', JSON.stringify(p)); }")
    site.intake.stamp_counts = {"profiles": 40, "counts": {"first-steps": 10, "our-year-2026": 1}}
    page.goto(site.base + "/me/")
    page.wait_for_selector(".stamp[data-key='first-steps']")
    page.wait_for_timeout(1500)
    sent = site.intake.profiles[key].get("stamps") or []
    assert "first-steps" in sent and all(isinstance(x, str) for x in sent), sent
    page.click(".stamp[data-key='first-steps']")
    page.wait_for_selector(".stamp-share:not([hidden])")
    assert page.inner_text(".stamp-share") == "25% of AmbleBee profiles have this stamp."
    page.keyboard.press("Escape")
    site.intake.stamp_counts = {"profiles": None, "counts": None}
    page.reload()
    page.wait_for_selector(".stamp[data-key='first-steps']")
    page.click(".stamp[data-key='first-steps']")
    page.wait_for_timeout(600)
    assert page.locator(".stamp-share:not([hidden])").count() == 0, "no totals yet: no line"


def t_home_notice_when_your_vote_ends(site, catalog):
    """The homepage shows one line only when a vote you started has ended, until you open it."""
    page = site.open("/")
    assert page.locator(".home-notes").is_hidden() and "null" not in page.inner_text("main"), "nothing (and no stray text) by default"
    page.evaluate("""localStorage.setItem('amble.votes', JSON.stringify([
        {pub: 'Vtestvote0000008', role: 'voter', name: 'Not mine', closes_at: new Date(Date.now() - 60000).toISOString(), status: 'open'},
        {pub: 'Vtestvote0000009', role: 'creator', name: 'Game night', closes_at: new Date(Date.now() - 60000).toISOString(), status: 'open'}]))""")
    page.reload()
    page.wait_for_selector(".home-note-link")
    assert "Voting's over for Game night" in page.inner_text(".home-notes") and \
        page.get_attribute(".home-note-link", "href") == "/vote/?v=Vtestvote0000009", "only votes you started"
    page.evaluate("""(() => { const l = JSON.parse(localStorage.getItem('amble.votes')); l[1].seen = true;
                     localStorage.setItem('amble.votes', JSON.stringify(l)); })()""")
    page.reload()
    page.wait_for_timeout(300)
    assert page.locator(".home-notes").is_hidden(), "gone once you've opened it"


def t_feedback_after_thumbs(site, catalog):
    """Thumbs alone ask nothing; written feedback goes to AmbleBee, then asks permission with nothing pre-chosen.
    The personal note is separate and never sent."""
    mission = catalog["missions"][1]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    assert page.locator(".done-fb").count() == 0, "no feedback box before a thumbs up or down"
    page.fill(".done-note textarea", "Secret: our first kiss here.")
    page.locator(".done-note textarea").blur()
    page.click('[data-rate="down"]')
    assert page.locator(".done-fb").count() == 1 and "the AmbleBee team reads this" in page.inner_text(".done-fb")
    assert "just for you" in page.inner_text(".done-note"), "the note says it's private"
    assert page.input_value(".done-fb textarea") == "", "nothing copied from the note"
    assert page.is_disabled(".done-fb-send"), "Send only when something's typed"
    assert site.intake.feedback == [], "a thumbs alone sends no feedback and asks nothing"
    page.fill(".done-fb textarea", "Parking was full by nine.")
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb-yes")
    sent = site.intake.feedback[0]
    assert sent["text"] == "Parking was full by nine." and sent["thumb"] == "down" and sent["mission"] == mission["full_id"], sent
    assert sent["consent"] is None, "nothing pre-chosen"
    assert not any("first kiss" in json.dumps(x) for x in site.intake.feedback + [d for _, d in site.intake.posts]), "the note is never sent"
    assert "your personal notes stay private" in page.inner_text(".done-fb")
    page.click(".done-fb-no")
    page.wait_for_selector(".done-fb-thanks")
    assert site.intake.feedback[0]["consent"] == "no"


def t_every_page_may_reach_intake(site, catalog):
    """Every page gets the same <head> start from tools/build_pages.py (the homepage and the Bee trail too): the
    security policy must let the page reach amblebee-intake, and the shared helpers (util.js) must load before
    any other script, or profile sync, feedback and votes break."""
    for path in ("/", "/roadmap.html", f"/missions/{catalog['missions'][0]['id']}/", "/poll/", "/contribute/", "/vote/new/", "/me/plans/"):
        page = site.open(path)
        csp = page.get_attribute("meta[http-equiv='Content-Security-Policy']", "content") or ""
        assert "https://amblebee-intake.tail58116.ts.net" in csp.split("connect-src", 1)[-1].split(";", 1)[0], path
        srcs = page.eval_on_selector_all("script[src]", "ss => ss.map(s => s.getAttribute('src').split('?')[0])")
        first = next(i for i, x in enumerate(srcs) if x.startswith("/js/") or x.startswith("js/"))
        assert srcs[first] == "/js/util.js", (path, srcs)
        assert page.evaluate("typeof window.AmbleUtil.el") == "function", path


def t_local_preview_never_calls_the_live_intake(site, catalog):
    """tools/preview.sh builds with --intake off: the page's calls stay on the preview server, and the security policy
    doesn't allow the live Intake at all, so trying forms on your computer sends nothing to it (Field notes photos,
    which are only fetched, still show)."""
    import importlib
    sys.path.insert(0, str(ROOT / "tools"))
    import build_pages as bp
    live_head = bp.SHARED_HEAD.split("\n", 1)[0]
    bp.use_intake("off")
    off_head = bp.SHARED_HEAD.split("\n", 2)
    importlib.reload(bp)   # back to the live settings for anything else in this process
    html_ = (site.folder / "contribute" / "index.html").read_text(encoding="utf-8")
    assert live_head in html_
    html_ = html_.replace(live_head, off_head[0] + "\n" + off_head[1])
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route(site.base + "/contribute/", lambda r: r.fulfill(status=200, content_type="text/html", body=html_))
    page = ctx.new_page()
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.goto(site.base + "/contribute/")
    page.wait_for_timeout(1500)
    assert page.evaluate("window.AmbleUtil.API") == site.base + "/intake-off"
    assert not [u for u in seen if u.startswith(INTAKE)], [u for u in seen if u.startswith(INTAKE)]
    assert [u for u in seen if "/intake-off/" in u], "the page still tries the intake, on the preview server"
    csp = page.get_attribute("meta[http-equiv='Content-Security-Policy']", "content")
    assert INTAKE not in csp.split("connect-src", 1)[1].split(";", 1)[0] and INTAKE in csp.split("img-src", 1)[1].split(";", 1)[0]


def t_count_js_stays_quiet_off_the_real_site(site, catalog):
    """count.js loads on every page, but only counts on amblebee.com: test browsers and previews send nothing, not even
    for the first page a visit opens. The same pages served as amblebee.com do count, so the test can see a hit."""
    sent = []
    watch = lambda page: page.on("request", lambda r: sent.append(r.url) if r.url.startswith(INTAKE + "/hit") else None)
    page = site.open("/", watch=watch)
    page.wait_for_load_state("load")
    assert page.locator("script[src^='/js/count.js']").count() == 1
    page.goto(site.base + f"/missions/{catalog['missions'][0]['id']}/")
    page.wait_for_load_state("load")
    page.wait_for_timeout(300)
    assert not sent, sent
    assert not site.intake.hits, site.intake.hits
    assert page.evaluate("typeof window.ambleTrack") == "function", "the site's own actions still work"

    # The control: the built pages at https://amblebee.com, in a browser that doesn't say it's automated. The first
    # load sends one hit, so an empty list above means nothing was sent, not that the test wasn't looking.
    ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce", user_agent=ua)
    ctx.route(INTAKE + "/**", site.intake.handle)
    ctx.route("https://amblebee.com/**", lambda r: r.fulfill(response=r.fetch(url=r.request.url.replace("https://amblebee.com", site.base, 1))))
    ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => false})")
    real = ctx.new_page()
    real.set_default_timeout(TIMEOUT_MS)
    asked = []   # every request to /hit, with its method: a CORS check (OPTIONS) may come before the hit itself
    real.on("request", lambda r: asked.append(f"{r.method} {r.resource_type}") if r.url.startswith(INTAKE + "/hit") else None)
    real.goto("https://amblebee.com/")
    deadline = datetime.now() + timedelta(seconds=10)
    posts = lambda: [a for a in asked if a.startswith("POST")]
    while not posts() and datetime.now() < deadline:
        real.wait_for_timeout(100)
    real.wait_for_timeout(300)
    assert posts(), f"the first page load on amblebee.com sent no hit: {asked}"
    # The page view is the hit with a page (p); the home page can also count what it does, like the mission it opens.
    # WebKit doesn't show a beacon's body, so there the hits are counted but not read.
    if any(site.intake.hits):
        views = [h for h in site.intake.hits if "p" in h]
        assert len(views) == 1 and views[0]["p"] == "/", site.intake.hits


def t_profile_pages_share_tabs(site, catalog):
    """Your profile's six pages share one top with tabs; Plans counts dated plans to come, Saved for later what's saved."""
    page = site.open("/me/plans/")
    tabs = page.locator(".me-tabs .me-tab")
    assert tabs.all_inner_texts() == ["Stamps", "Plans", "Saved for later", "Messages", "Votes", "Settings"], tabs.all_inner_texts()
    assert page.inner_text('.me-tab[aria-current="page"]').startswith("Plans") and page.inner_text("h1") == "My plans"
    assert page.locator(".me-tab-n:visible").count() == 0, "no plans yet: no count"
    m = catalog["missions"][0]
    page.evaluate("m => window.AmbleDone.addPlan({mission: m.full_id, slug: m.id, name: m.name}, '', '')", m)
    page.wait_for_function("""() => document.querySelector('[data-tab="saved"] .me-tab-n').textContent === '1'
                                    && document.querySelector('[data-tab="plans"] .me-tab-n').hidden""")
    assert "1 mission saved for later" in page.inner_text(".plans-app"), "My plans points to Saved for later"
    page.click('.me-tab[data-tab="saved"]')
    page.wait_for_url("**/me/saved/")
    assert page.inner_text('.me-tab[aria-current="page"]').startswith("Saved for later") and page.inner_text("h1") == "Saved for later"
    page.wait_for_selector(".saved-app .plan-item")
    assert m["name"] in page.inner_text(".saved-app .plan-item")
    page.click('.me-tab[data-tab="settings"]')
    page.wait_for_url("**/me/settings/")
    assert page.inner_text('.me-tab[aria-current="page"]') == "Settings"


# ---------- Field notes, the blog: /fieldnotes/ and each post, read live from the intake ----------
def fn_mission(catalog):
    m = catalog["missions"][0]
    FakeIntake.FN_POSTS[1]["blocks"][5]["mission"] = m["id"]
    return m


def t_fieldnotes_list_pinned_search_and_topics(site, catalog):
    page = site.open("/fieldnotes/")
    page.wait_for_selector(".fn-feat")
    assert "Our first fall" in page.inner_text(".fn-feat h2") and "Pinned" in page.inner_text(".fn-feat")
    assert page.locator(".fn-feat img").get_attribute("src") == INTAKE + "/fieldnotes/photo/aaa.png"
    titles = page.locator("#fn-list .fn-card h3").all_inner_texts()
    assert titles == ["Five rainy-day dates that beat the couch", "The camera, take three"], titles
    assert page.locator("#fn-list .fn-card").first.get_attribute("href") == "/fieldnotes/rainy-day-dates/"
    assert page.locator("#fn-list .fn-ph").count() == 1          # no cover or header: a placeholder picture
    pic = page.locator("#fn-list .fn-card").first.locator(".fn-pic").bounding_box()
    assert page.locator("#fn-list .fn-card .fnh").count() == 1 and pic["width"] > 200 and pic["height"] > 100, pic   # the header shows on its card
    sizes = page.evaluate("[...document.querySelectorAll('.fnh img.bg')].map(i => [i.getAttribute('width'), i.getAttribute('height')])")
    assert sizes and all(w == "1200" and h == "630" for w, h in sizes), f"every backdrop says its size, so its space is kept: {sizes}"
    bg = page.locator("#fn-list .fn-card .fnh img.bg").bounding_box()
    assert abs(bg["width"] - pic["width"]) < 2 and abs(bg["height"] - pic["height"]) < 2, (bg, pic)   # and still fills the header
    assert page.locator("#fn-more").is_hidden(), "no 'See more posts' when there aren't any"
    assert page.inner_text("#fn-count") == "3 posts", "everything's showing: just the count"
    assert page.locator(".fn-chip").all_inner_texts() == ["All", "Dates", "Hive", "Oregon", "Site updates"]
    page.focus('.fn-chip:has-text("Hive")')
    page.keyboard.press("Enter")                       # from the keyboard: the posts change, focus stays on the topic
    page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 1")
    assert page.evaluate("document.activeElement.matches('.fn-chip[aria-pressed=true]') && document.activeElement.textContent === 'Hive'"), \
        "the topic just picked keeps focus"
    assert page.locator(".fn-feat").is_hidden() and "topic=Hive" in page.url
    assert page.inner_text("#fn-latest") == "Matching posts"
    page.click('.fn-chip:has-text("All")')
    page.wait_for_selector(".fn-feat")
    page.fill("#fn-search", "theater")
    page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 1 && document.querySelector('#fn-feature').hidden")
    assert page.inner_text("#fn-list .fn-card h3") == "Five rainy-day dates that beat the couch"
    page.fill("#fn-search", "zzz-nothing")
    page.wait_for_selector(".fn-empty")
    page.click(".fn-empty button")
    page.wait_for_selector(".fn-feat")
    assert page.input_value("#fn-search") == ""


def t_fieldnotes_see_more_posts(site, catalog):
    """The list shows a page of posts at a time (12 on the real intake; 1 here) with one wide See more posts button,
    and the pinned post above the grid doesn't use up a place in it."""
    site.intake.FN_PAGE = 1
    try:
        page = site.open("/fieldnotes/")
        page.wait_for_selector(".fn-feat")
        assert page.locator("#fn-list .fn-card h3").all_inner_texts() == ["Five rainy-day dates that beat the couch"]
        assert page.inner_text("#fn-count") == "Showing 2 of 3"
        more = page.locator("#fn-more")
        assert more.is_visible() and more.inner_text() == "See more posts"
        grid = page.locator("#fn-list").bounding_box()
        assert abs(more.bounding_box()["width"] - grid["width"]) < 2, "as wide as the grid"
        more.click()
        page.wait_for_function("() => document.querySelectorAll('#fn-list .fn-card').length === 2")
        assert page.locator("#fn-list .fn-card h3").all_inner_texts()[1] == "The camera, take three"
        assert more.is_hidden() and page.inner_text("#fn-count") == "3 posts"
        page.click("#fn-order")                    # oldest first: no pinned card, so one a page
        page.wait_for_function("() => document.querySelector('#fn-count').textContent === 'Showing 1 of 3'")
        assert page.locator(".fn-feat").is_hidden() and more.is_visible()
    finally:
        site.intake.FN_PAGE = FakeIntake.FN_PAGE


def t_fieldnotes_post_opens_at_its_own_address(site, catalog):
    m = fn_mission(catalog)
    page = site.open("/fieldnotes/rainy-day-dates/")
    page.wait_for_selector(".fn-post h1")
    assert page.inner_text(".fn-post h1") == "Five rainy-day dates that beat the couch"
    assert page.locator("#nf").is_hidden()                        # the "page not found" words never show
    assert page.title().startswith("Five rainy-day dates")
    meta = page.text_content(".fn-post .fn-meta")   # the words, not the small capitals they show in
    assert page.inner_text(".fn-dek.lift .fn-dek-sum") == "Indoor ideas for wet weekends."   # the summary in its card under the header
    assert "Posted November 12, 2026" in meta and "Last edited November 15, 2026" in meta and "4 min read" in meta, meta
    assert page.locator(".fn-prose h2").inner_text() == "1. The old theater"
    assert page.locator(".fn-gallery figure").count() == 3 and page.locator(".fn-gallery figcaption").all_inner_texts() == ["The marquee", "Row F"]
    assert page.locator(".fn-quote").count() == 1 and page.locator(".fn-prose li").count() == 2
    card = page.locator(".fn-mission")
    assert card.count() == 1, "a mission no longer on the site is left out"
    assert card.get_attribute("href") == f"/missions/{m['id']}/" and m["name"] in card.inner_text()
    assert page.locator(".fn-post .fn-tags a").first.get_attribute("href") == "/fieldnotes/?topic=Dates"
    assert page.locator(".fn-draft").count() == 0


def t_fieldnotes_post_formatting_is_safe(site, catalog):
    page = site.open("/fieldnotes/first-fall/")
    page.wait_for_selector(".fn-prose p")
    p = page.locator(".fn-prose p").first
    assert p.locator("strong").inner_text() == "there"
    assert p.locator("s").inner_text() == "don't" and "~~" not in p.inner_text()
    assert page.inner_text(".fn-prose h2") == "A ~~plain~~ heading"   # headings stay plain words
    assert p.locator("a").count() == 1 and p.locator("a").get_attribute("href") == "/safety/"
    assert "[evil](javascript:alert(1))" not in p.inner_text() and "evil" in p.inner_text()


def t_fieldnotes_draft_preview_and_missing_post(site, catalog):
    page = site.open("/fieldnotes/holiday-gifts/?preview=tok")
    page.wait_for_selector(".fn-draft")
    assert "Not published yet" in page.inner_text(".fn-post .fn-meta")
    img = page.locator(".fn-gallery img")
    assert img.get_attribute("src").endswith("/fieldnotes/photo/eee.png?preview=tok")
    page.wait_for_function("() => document.querySelector('.fn-gallery img').naturalWidth === 1")
    page = site.open("/fieldnotes/holiday-gifts/")
    page.wait_for_selector(".fn-post h1")
    assert page.inner_text(".fn-post h1") == "This post isn't here"
    site.missing.add("/no-such-page/")
    page = site.open("/no-such-page/")
    page.wait_for_selector("#nf h1")
    assert "doesn't go anywhere" in page.inner_text("#nf h1") and page.locator(".fn-post").count() == 0


def built_posts(site):
    """The Field notes posts this site was built with (data/fieldnotes/, sent by the intake): their folder names."""
    return sorted(f.parent.name for f in (site.folder / "fieldnotes").glob("*/index.html"))


def t_fieldnotes_when_the_intake_is_down(site, catalog):
    site.intake.mode = "down"
    try:
        page = site.open("/fieldnotes/")
        page.wait_for_function("() => !document.querySelector('#fn-list').hasAttribute('aria-busy')")
        if built_posts(site):   # the cards it was built with stay, 12 at a time like the live list
            assert page.locator("#fn-list .fn-card").count() == min(12, len(built_posts(site))) and page.locator(".fn-empty").count() == 0
            assert page.locator("#fn-more").is_hidden() == (len(built_posts(site)) <= 12)
        else:
            assert "couldn't load" in page.inner_text(".fn-empty")
        page = site.open("/fieldnotes/rainy-day-dates/")
        page.wait_for_selector(".fn-post h1")
        assert page.inner_text(".fn-post h1") == "This post couldn't load"
    finally:
        site.intake.mode = "up"


def t_fieldnotes_built_posts_open_without_the_intake(site, catalog):
    """Each published post is a real page (tools/build_fieldnotes.py): its words and its photos (small copies on this
    site) are there even when the intake is down."""
    posts = built_posts(site)
    if not posts:
        return   # nothing published yet when this was built
    site.intake.mode = "down"
    try:
        page = site.open(f"/fieldnotes/{posts[0]}/")
        page.wait_for_selector(".fn-post h1")
        assert page.locator("#fn-static").count() == 1 and page.locator(".fn-prose").count() == 1
        assert "couldn't load" not in page.inner_text(".fn-post") and "isn't here" not in page.inner_text(".fn-post")
        page.wait_for_timeout(500)
        assert page.evaluate("[...document.querySelectorAll('.fn-gallery img')].every(i => i.src.includes('/fn-photos/') && i.naturalWidth > 0)"), \
            "every photo in a built post comes from this site"
        assert page.locator(".fn-photo-miss").count() == 0
        assert page.evaluate("[...document.querySelectorAll('.fnh img.bg')].every(i => i.getAttribute('width') && i.getAttribute('height'))"), \
            "built backdrops say their size too"
    finally:
        site.intake.mode = "up"
    page = site.open(f"/fieldnotes/{posts[0]}/")   # the intake says that post doesn't exist (its fake has other posts)
    page.wait_for_function("() => /isn't here/.test(document.querySelector('.fn-post').innerText)")


def t_fieldnotes_list_without_javascript(site, catalog):
    """With scripts off, the built list is just posts: no button that does nothing, nothing left saying it's loading."""
    ctx = site.browser.new_context(viewport=DESKTOP, java_script_enabled=False)
    page = ctx.new_page()
    page.goto(site.base + "/fieldnotes/")
    assert page.locator("[aria-busy=true]").count() == 0, "nothing stays marked busy"
    assert page.locator("#fn-order").is_hidden(), "the sort button needs the script, so it waits for it"
    unnamed = page.evaluate("""[...document.querySelectorAll('button, a[href], input, select')].filter(e => e.offsetParent !== null
      && !(e.getAttribute('aria-label') || e.textContent.trim() || (e.labels && e.labels.length) || e.title)).map(e => e.outerHTML.slice(0, 80))""")
    assert not unnamed, f"every visible control has a name: {unnamed}"


def t_fieldnotes_is_in_the_header_menu_and_footer(site, catalog):
    page = site.open("/about/")
    assert page.locator('.menu-panel a[href="/fieldnotes/"]').count() == 1
    bar = page.eval_on_selector_all(".top nav > a:not(.nav-profile)", "els => els.map(e => e.getAttribute('href'))")
    assert bar[:2] == ["/about/", "/fieldnotes/"], f"Field notes sits in the header, right after About: {bar}"
    assert page.locator('.foot a[href="/fieldnotes/"]').count() == 1
    page = site.open("/fieldnotes/", viewport=PHONE)
    page.wait_for_selector(".fn-feat")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing wider than a phone"


def t_map_draws_real_shapes_and_works_on_a_phone(site, catalog):
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    states = page.eval_on_selector_all("#map-svg a.us-st:not(.tag):not(.any)", "as => as.map(a => a.getAttribute('href'))")
    assert len(states) == 50 and "#florida" in states, f"every state drawn: {len(states)}"
    if any(m["pack"] == "anywhere" for m in catalog["missions"]):   # Amble Anywhere: an island in the Gulf that opens its own list
        page.click("#map-svg a.any path")
        page.wait_for_selector("#map-side li.mi")
        assert page.url.endswith("#anywhere"), f"Amble Anywhere opens #anywhere, not {page.url}"
        n = sum(1 for m in catalog["missions"] if m["pack"] == "anywhere")
        got = page.eval_on_selector_all("#map-side li.mi", "l => l.length")
        assert got == n, f"Amble Anywhere lists {got} of {n} missions"
        page.click("#map-crumbs a")
        page.wait_for_selector("#map-svg a.us-st:not(.tag)")
    m = json.loads((site.folder / "usmap.json").read_text(encoding="utf-8"))
    by = {}
    for q, r, st, *_ in m["cells"]:
        by.setdefault(st, set()).add((q, r))
    for st, cells in by.items():      # each state is one piece: Florida hangs off the bottom of Georgia and Alabama
        if st == "hi":
            continue                   # islands
        seen, todo = set(), [next(iter(cells))]
        while todo:
            c = todo.pop()
            if c in seen or c not in cells:
                continue
            seen.add(c)
            todo += [(c[0] + a, c[1] + b) for a, b in ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))]
        assert len(seen) == len(cells) or st in ("mi", "ak"), f"{st} is in pieces"
    page.click("#map-svg a.tag[href='#rhode-island'] rect")
    page.wait_for_function("() => location.hash === '#rhode-island' && document.querySelector('#map-crumbs b')")
    tall = page.locator("#map-svg").bounding_box()["height"]
    page.locator("#map-svg a[aria-label$='mission'] path, #map-svg a[aria-label$='missions'] path").first.click()
    page.wait_for_selector("#map-side li.mi, #map-side .empty")
    page.go_back()
    page.wait_for_function("() => location.hash === '#rhode-island' && !document.getElementById('map-main').classList.contains('area')")
    assert abs(page.locator("#map-svg").bounding_box()["height"] - tall) < 2, "back from a close-up, the state map is full size again"
    phone = site.open("/map/", {"width": 390, "height": 844})
    phone.wait_for_selector("#map-jump-sel")
    phone.select_option("#map-jump-sel", "oregon")
    phone.wait_for_function("() => location.hash === '#oregon'")
    assert phone.locator("#map-jump-sel").count() == 0, "the state menu is only on the US map"
    phone.wait_for_selector("#map-svg a[aria-label*='mission']:not([aria-label*=': 0 '])")
    # click the shape inside the link, as a mouse does: Firefox and WebKit give an SVG <a> no size of its own, so
    # Playwright would wait for it to "become visible" forever
    phone.locator("#map-svg a[aria-label$='missions'] path").first.click()
    phone.wait_for_selector("#map-side li.mi")
    svg, side = phone.locator("#map-svg").bounding_box(), phone.locator("#map-side").bounding_box()
    assert side["y"] >= svg["y"] + svg["height"] - 1 and side["width"] > 300, "on a phone the missions go under the honeycomb, full width"
    assert phone.locator("#map-side li.mi .tags i").count() > 0, "each mission has its tags"



def t_scripted_scrolls_respect_reduced_motion(site, catalog):
    """A script asking for a smooth scroll isn't covered by the stylesheet's reduced-motion rule, so every one goes
    through AmbleUtil.scrollHow() (or checks the preference itself)."""
    bad = []
    for f in sorted((ROOT / "site").rglob("*.js")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"behavior:\s*['\"]smooth['\"]", line) and not re.search(r"REDUCED\(\)|scrollHow|reduced-motion", line):
                bad.append(f"{f.relative_to(ROOT)}:{n}")
    assert not bad, f"smooth scrolls that ignore reduced motion: {bad}"
    page = site.open("/")
    assert page.evaluate("AmbleUtil.scrollHow()") == "auto", "asked for less motion (these tests run that way): no smooth scrolling"
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="no-preference")
    other = ctx.new_page()
    other.goto(site.base + "/")
    assert other.evaluate("AmbleUtil.scrollHow()") == "smooth"


def t_map_works_from_the_keyboard(site, catalog):
    """Without a mouse: the states come A to Z, the state menu is there on a computer too, opening a state keeps focus
    on the page, and Tab skips the empty land in a state."""
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    assert page.is_visible("#map-jump-sel"), "the state menu, on a computer too"
    labels = page.eval_on_selector_all("#map-svg a.us-st", "as => as.map(a => a.classList.contains('any') ? '~' : a.getAttribute('aria-label'))")
    assert labels[:-1] == sorted(labels[:-1], key=str.lower) if labels[-1] == "~" else labels == sorted(labels, key=str.lower), \
        "Tab goes through the states A to Z, Amble Anywhere last"
    page.focus("#map-svg a[href='#oregon']")
    page.keyboard.press("Enter")
    page.wait_for_function("() => location.hash === '#oregon' && document.querySelector('#map-crumbs b')")
    page.wait_for_selector("#map-svg a[aria-label*='mission']")
    assert page.evaluate("document.activeElement.id") == "map-hand", "focus lands on the new heading, not the top of the page"
    empty = page.eval_on_selector_all("#map-svg a[aria-label$='no missions yet']", "as => as.map(a => a.getAttribute('tabindex'))")
    full = page.eval_on_selector_all("#map-svg a[aria-label$='mission'], #map-svg a[aria-label$='missions']", "as => as.map(a => a.getAttribute('tabindex'))")
    assert full and all(t is None for t in full), "areas with missions are in the Tab order"
    assert all(t == "-1" for t in empty), "empty land isn't"
    for _ in range(12):                     # past the crumbs and the state's card, into the map
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.closest('#map-svg') !== null"):
            break
    assert page.evaluate("/missions?$/.test(document.activeElement.getAttribute('aria-label') || '')"), \
        "Tab reaches the map, and its first stop is an area with missions"


# ---------- error handling audit follow-ups (WEB-4: WEB-9, WEB-10, WEB-34, WEB-36) ----------

def t_zip_box_says_us_and_foreign_cities_say_us_only(site, catalog):
    page = site.home()
    assert "(US)" in page.get_attribute("#zip-input", "placeholder")
    set_place(page, "London")                                    # London, OH / KY / AR…: the US towns, plus the note
    page.wait_for_selector("#zip-status:has-text('US-only for now')")
    assert "London, " in page.inner_text("#zip-status"), "the US Londons are still offered"
    set_place(page, "Portland")                                  # a US city: no note
    page.wait_for_function("!document.getElementById('zip-status').textContent.includes('Looking')")
    assert "US-only" not in page.inner_text("#zip-status")
    set_place(page, "Helsinki")                                  # no US town by that name
    page.wait_for_selector("#zip-status:has-text('in the US. Missions are US-only for now.')")
    pack = next(p for p in catalog["packs"] if p.get("count", 0) > 2 and p["id"] != "anywhere")
    page = site.open(f"/packs/{pack['id']}/")
    page.wait_for_selector(".pf-place")
    assert "(US)" in page.get_attribute(".pf-place", "placeholder")
    page.fill(".pf-place", "Paris")
    page.press(".pf-place", "Enter")
    page.wait_for_selector(".pf-place-msg:has-text('US-only for now')")


def t_vote_date_box_says_the_day(site, catalog):
    m1 = catalog["missions"][2]
    page = site.open(f"/missions/{m1['id']}/")
    give_profile(site, page)
    page.click(".plan-slot .vote-start")
    page.wait_for_selector(".vote-builder")
    assert not page.is_visible("#v-day-said"), "nothing said before a day is picked"
    year = datetime.now().year + 1                               # next year: the year is shown
    page.fill("#v-day", f"{year}-11-28")
    page.dispatch_event("#v-day", "input")
    said = datetime(year, 11, 28).strftime("%A, %b %-d, ") + str(year)
    page.wait_for_selector(f"#v-day-said:has-text('{said}')")
    assert "passed" not in page.inner_text("#v-day-said")
    assert page.get_attribute("#v-day", "aria-describedby") == "v-day-said"
    later = datetime.now() + timedelta(days=3)                   # this year: no year
    if later.year == datetime.now().year:
        page.fill("#v-day", later.strftime("%Y-%m-%d"))
        page.dispatch_event("#v-day", "input")
        page.wait_for_selector(f"#v-day-said:text-is('{later.strftime('%A, %b %-d')}')")
    past = datetime.now() - timedelta(days=2)                    # a day gone by gets a gentle warning
    page.fill("#v-day", past.strftime("%Y-%m-%d"))
    page.dispatch_event("#v-day", "input")
    page.wait_for_selector("#v-day-said.vote-day-past:has-text('already passed')")


def t_failed_sends_say_what_happened(site, catalog):
    site.intake.mode = "raw429"                                  # a busy proxy, not the intake's own JSON
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    for sel, text in (("#contact-name", "Riley"), ("#contact-email", "riley@example.com"), ("#contact-subject", "Hello"),
                      ("#contact-message", "Just saying hi.")):
        page.fill(sel, text)
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text('getting a lot right now')")
    assert "Bad Gateway" not in page.inner_text(".intake-form") and page.input_value("#contact-message") == "Just saying hi."
    site.intake.mode = "raw502"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text('hit a snag')")
    status = page.inner_text(".form-status.bad:has-text('hit a snag')")   # (the sign-in box has its own, empty, error line)
    assert "Everything you typed is still here" in status and "Bad Gateway" not in status and "100.64" not in status, status
    assert page.get_attribute(".form-status.bad:has-text('hit a snag') a", "href").startswith("https://forms.gle/"), "a 5xx offers the backup form"
    assert not page.is_visible(".intake-done"), "never a thank-you for a failed send"
    site.intake.mode = "up"


def t_a_retry_after_a_lost_answer_is_kept_once(site, catalog):
    """WEB-35: a send that arrived but whose answer was lost, sent again unchanged, carries the same request ID, so the
    intake keeps one copy and the page says so. Changing the words makes it a new send."""
    site.intake.mode = "lost"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-form", state="visible")
    for sel, text in (("#contact-name", "Riley"), ("#contact-email", "riley@example.com"), ("#contact-subject", "Hello"),
                      ("#contact-message", "Just saying hi.")):
        page.fill(sel, text)
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text(\"couldn't reach\")")
    first = site.intake.posts[-1][1]["request_id"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{16,64}", first), first
    site.intake.mode = "up"
    page.click(".intake-form button[type=submit]")             # Send again, nothing changed
    page.wait_for_selector(".intake-done", state="visible")
    assert site.intake.posts[-1][1]["request_id"] == first, "the same send keeps its ID"
    note = page.inner_text(".intake-done .repeat-note")
    assert "already reached us" in note and "email we sent" in note, note
    assert page.locator(".intake-done .link-box").count() == 0
    assert page.evaluate("sessionStorage.getItem('amble.rid.contact')") is None, "the ID is let go once it's through"

    site.intake.mode = "lost"
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find three different sea stars.")
    page.wait_for_timeout(1200)
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".form-status.bad:has-text(\"couldn't reach\")")
    first = site.intake.posts[-1][1]["request_id"]
    page.reload()                                                # the draft comes back, and so does its ID
    page.wait_for_selector(".intake-form", state="visible")
    page.fill("#idea-title", "Tide pools")
    page.fill("#idea-body", "Go at low tide and find four different sea stars.")   # changed: a new send
    site.intake.mode = "up"
    page.click(".intake-form button[type=submit]")
    page.wait_for_selector(".intake-done .link-box")
    assert site.intake.posts[-1][1]["request_id"] != first, "changed words get a new ID"
    assert page.locator(".intake-done .repeat-note").count() == 0


def t_retried_feedback_and_replies_are_kept_once(site, catalog):
    """WEB-39: like the forms (WEB-35), mission feedback, a status-page reply and a Messages reply that arrived but whose
    answer was lost carry the same request ID when sent again, so Intake keeps one copy and the page goes on as if the
    first answer had come back."""
    # mission feedback: the repeat gets the first ref back, so the permission question still works
    mission = catalog["missions"][2]
    page = site.open(f"/missions/{mission['id']}/")
    mark(page)
    page.click('[data-rate="up"]')
    page.fill(".done-fb textarea", "The view at sunset was perfect.")
    before = len(site.intake.feedback)                     # (other tests send feedback too)
    site.intake.mode = "lost"
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb .form-status.bad")
    assert len(site.intake.feedback) == before + 1, "it arrived, only the answer was lost"
    site.intake.mode = "up"
    page.click(".done-fb-send")
    page.wait_for_selector(".done-fb-yes")
    assert len(site.intake.feedback) == before + 1, "the retry isn't a second copy"
    page.click(".done-fb-yes")
    page.wait_for_selector(".done-fb-thanks")
    assert site.intake.feedback[-1]["consent"] == "yes", "the permission answer reaches the one copy"
    assert not [k for k in page.evaluate("Object.keys(sessionStorage)") if k.startswith("amble.rid.feedback")], "the ID is let go"

    # a reply on the status page
    page = site.open("/status/#msg123")
    page.wait_for_selector(".status-thread")
    before = len(site.intake.thread)
    page.fill("#status-answer", "See you there.")
    site.intake.mode = "lost"
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-answer .form-status.bad")
    first = site.intake.posts[-1][1]["request_id"]
    site.intake.mode = "up"
    page.click(".status-answer button[type=submit]")
    page.wait_for_selector(".status-thanks")
    assert site.intake.posts[-1][1]["request_id"] == first, "the same reply keeps its ID"
    assert len(site.intake.thread) == before + 1, "and is kept once"

    # a reply in Messages
    page = site.open("/me/")
    key = give_profile(site, page)
    now = datetime.now(timezone.utc).isoformat()
    site.intake.profiles[key]["messages"] = {
        "c9": {"ref": "c9", "kind": "contact", "label": "Message", "title": "Dogs?", "first_line": "Are dogs allowed?",
               "status": "Waiting on you", "created_at": now, "last_at": now, "unread": False, "closed": False,
               "closed_at": None, "leaves_at": None, "thread": [{"who": "them", "at": now, "body": "Are dogs allowed?"},
                                                                {"who": "us", "at": now, "body": "On a leash, yes."}]}}
    page.goto(site.base + "/me/messages/#c9")              # same browser, so the profile comes along
    page.wait_for_selector("#msg-reply")
    page.fill("#msg-reply", "Great, thank you!")
    site.intake.mode = "lost"
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => !document.querySelector('.msg-reply button[type=submit]').disabled")
    site.intake.mode = "up"
    page.click(".msg-reply button[type=submit]")
    page.wait_for_function("() => document.querySelectorAll('.msg-thread li').length >= 3")
    bodies = [m["body"] for m in site.intake.profiles[key]["messages"]["c9"]["thread"]]
    assert bodies.count("Great, thank you!") == 1, bodies


def t_late_errors_are_announced(site, catalog):
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route("**/catalog.json*", lambda route: route.fulfill(status=500, body=""))
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.goto(site.base + "/")
    page.wait_for_selector("#ticket-slot [role=alert]:has-text(\"The missions didn't load\")")
    ctx.close()
    site.intake.mode = "down"
    page = site.open("/contact/")
    page.wait_for_selector(".intake-down[role=alert]", state="visible")
    page = site.open("/suggest/idea/")
    page.wait_for_selector(".intake-backup[role=alert]", state="visible")
    page = site.open("/fieldnotes/not-a-post-here/")
    page.wait_for_selector("h1:has-text(\"This post\")")
    assert page.evaluate("document.activeElement && document.activeElement.tagName") == "H1", "focus moves to the message"
    site.intake.mode = "up"



def t_profile_never_says_saved_when_the_sync_failed(site, catalog):
    """WEB-33: with the intake down, nothing claims "Saved to your profile" and the bar offers Try now; once it's back,
    Try now gets through and the same lines say so."""
    mission = catalog["missions"][3]
    page = site.open(f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    hint = page.locator(".done-box .saved-where")
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('on this device')", timeout=15000)
    assert "Saved to your profile" not in hint.inner_text() and "back online" in hint.inner_text()
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-local:has-text('Not synced yet')", timeout=15000)
    bar = page.inner_text(".profile-bar")
    assert "Saved to your profile" not in bar and "✓" not in bar, bar
    page.goto(site.base + "/me/plans/")
    page.wait_for_selector(".plans-app .saved-where")
    page.wait_for_function("() => !document.querySelector('.plans-app .saved-where').textContent.includes('Saved to your profile')")
    page.goto(site.base + "/me/")                                # still down: the bar offers Try now
    page.wait_for_selector(".profile-bar.is-local:has-text('Not synced yet')", timeout=15000)
    assert "keep trying" in page.inner_text(".profile-bar")
    page.click(".profile-bar .try-now")                          # down still: it fails again, and focus comes back
    page.wait_for_function("() => document.activeElement && document.activeElement.matches('.profile-bar .try-now')", timeout=15000)
    site.intake.mode = "up"                                      # back online: Try now gets through, without a reload
    page.click(".profile-bar .try-now")
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')", timeout=15000)
    assert not page.locator(".profile-bar .try-now").count(), "no Try now once it's saved"
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()], "the waiting mission arrived"


def t_profile_retries_a_failed_sync_on_a_widening_schedule(site, catalog):
    """WEB-33: after a failed sync the profile tries again at about 1, 2, 4, 8, 15, then every 30 minutes (failed Try now
    clicks don't push that back), and the bar switches to saved on its own once a retry gets through."""
    ctx = site.browser.new_context(viewport=DESKTOP, reduced_motion="reduce")
    ctx.route(INTAKE + "/**", site.intake.handle)
    ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.clock.install()
    # counted in the page, since Playwright's request events can arrive after the clock has moved on
    page.add_init_script("""(() => { window.__syncs = 0; const f = window.fetch;
      window.fetch = function (u) { if (String(u).endsWith('/profile/sync')) window.__syncs++; return f.apply(this, arguments); }; })()""")
    tries = lambda: page.evaluate("window.__syncs")
    mission = catalog["missions"][5]
    page.goto(site.base + f"/missions/{mission['id']}/")
    key = give_profile(site, page)
    site.intake.mode = "down"
    mark(page)
    page.clock.run_for(3000)                                     # the sync after Mark done fails
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('on this device')")
    for _ in range(4):                                           # someone keeps pressing Try now while it's down
        page.evaluate("AmbleProfile.sync(true)")
    n = tries()
    page.clock.run_for(10 * 60_000)                              # still ~1, ~3 and ~7 minutes in: the clicks didn't push it back
    assert tries() - n == 3, f"{tries() - n} tries in 10 minutes"
    n = tries()
    page.clock.run_for(60 * 60_000)                              # the next hour: ~15, then every ~30 minutes
    assert 2 <= tries() - n <= 3, f"{tries() - n} tries in the next hour: twice an hour at most once it settles"
    site.intake.mode = "up"                                      # back online: the next retry gets through
    # move page time forward until a retry is on its way, then stop the clock while it gets its answer (its own 15-second
    # time limit runs on the same fake clock). Asks the page, not request events, since those can arrive late.
    for _ in range(40 * 6):
        page.clock.run_for(10_000)
        if page.evaluate("AmbleProfile.state().syncing || !AmbleProfile.state().error"):
            break
    page.wait_for_function("() => document.querySelector('.done-box .saved-where').textContent.includes('Saved to your profile')")
    assert "Saved to your profile" in page.inner_text(".done-box .saved-where"), "the bar and hints switch on their own"
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()]
    n = tries()
    page.clock.run_for(90 * 60_000)
    assert tries() == n, "once it's saved, the retries stop"
    ctx.close()

# ---------- pack maturity (docs/systems/mission-packs.md) ----------

def tier_for(catalog, pack_id):
    """The tier catalog.json gives a pack, and its row in the tier table."""
    p = next(p for p in catalog["packs"] if p["id"] == pack_id)
    return p, next(t for t in catalog["tiers"] if t["id"] == p["tier"])


def a_place_pack(catalog):
    return max((p for p in catalog["packs"] if p.get("tier")), key=lambda p: p["count"])


def t_pack_page_says_how_far_along_it_is(site, catalog):
    """A place's pack page leads with its tier and the whole pack's count; Amble Anywhere has none."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open(f"/packs/{p['id']}/")
    card = page.inner_text(".tier-card")
    assert t["name"].upper() in card.upper() and f"{p['count']} mission" in card and p["location"] in card, card
    assert (page.locator(".tier-card .tier-links a").count() == 2) == t["invite"], "the smaller tiers invite a spot"
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page = site.open("/packs/anywhere/")
        assert page.locator(".tier-card").count() == 0, "Amble Anywhere isn't a place: no tier"


def t_all_missions_picks_a_pack_and_shows_its_tier_first(site, catalog):
    """All Missions with one place's pack picked: its card leads the grid, full width, whatever the other filters leave;
    it isn't a result. Every state, or Amble Anywhere: no card."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open("/search/?in=missions")
    page.wait_for_selector(".pf-pack")
    assert page.locator(".tier-card").count() == 0, "no card for every state"
    page.select_option(".pf-pack", p["id"])
    page.wait_for_selector(".pack-cards > .tier-card")
    assert page.evaluate("document.querySelector('.pack-cards').firstElementChild.classList.contains('tier-card')")
    grid, card = page.locator(".pack-cards").first.bounding_box(), page.locator(".pack-cards > .tier-card").bounding_box()
    assert abs(card["width"] - grid["width"]) < 2, "the card spans the whole grid"
    assert t["name"].upper() in page.inner_text(".tier-card").upper() and f"{p['count']} mission" in page.inner_text(".tier-card")
    shown = page.locator(".pack-cards a.card:not([hidden])").count()
    assert f"Showing {shown} of" in page.inner_text(".pf-count"), "the count is the missions, not the card"
    page.fill(".pf-search", "zzqxv nothing like this")
    page.wait_for_timeout(400)
    assert page.locator(".pack-cards > .tier-card").is_visible(), "nothing matches: the card stays"
    assert f"{p['count']} mission" in page.inner_text(".tier-card"), "and keeps the whole pack's count"
    page.fill(".pf-search", "")
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page.select_option(".pf-pack", "anywhere")
        page.wait_for_timeout(300)
        assert page.locator(".tier-card").count() == 0, "Amble Anywhere: no tier"
    page.select_option(".pf-pack", "all")
    page.wait_for_timeout(300)
    assert page.locator(".tier-card").count() == 0


def t_map_colors_states_by_tier_and_the_state_card_sits_in_the_header(site, catalog):
    """The US map's key is the six tiers with their ranges, and each state says its tier and count without color; a
    state's own view has the card in the header, right of the title (under it on a phone); Amble Anywhere has none."""
    pack = a_place_pack(catalog)
    p, t = tier_for(catalog, pack["id"])
    page = site.open("/map/")
    page.wait_for_selector("#map-svg a.us-st")
    keys = page.eval_on_selector_all("#map-key span", "s => s.map(x => x.textContent)")
    assert keys == [f"{x['name']} ({x['min']}{'' if x['min'] == x['max'] else '+' if x['max'] is None else '–' + str(x['max'])})"
                    for x in catalog["tiers"]], keys
    label = page.get_attribute(f"#map-svg a.us-st[href='#{p['id']}']", "aria-label")
    assert label == f"{p['location']} · {t['name']} · {p['count']} mission{'' if p['count'] == 1 else 's'}", label
    page.goto(site.base + f"/map/#{p['id']}")
    page.wait_for_selector("#map-tier .tier-card")
    tier, svg, side_, h1 = (page.locator(x).bounding_box() for x in ("#map-tier", "#map-svg", "#map-side", "#map-page h1"))
    assert tier["x"] >= h1["x"] + h1["width"] - 1 and tier["y"] < h1["y"] + h1["height"], "in the header, right of the title"
    assert tier["y"] + tier["height"] <= min(svg["y"], side_["y"]) + 1, "above the map and the list, not pushing the list down"
    if any(x["id"] == "anywhere" for x in catalog["packs"]):
        page.goto(site.base + "/map/#anywhere")
        page.wait_for_selector("#map-side li.mi")
        assert page.is_hidden("#map-tier"), "Amble Anywhere: no tier card"
    phone = site.open(f"/map/#{p['id']}", PHONE)
    phone.wait_for_selector("#map-tier .tier-card")
    tier, svg = phone.locator("#map-tier").bounding_box(), phone.locator("#map-svg").bounding_box()
    assert tier["y"] + tier["height"] <= svg["y"] + 1, "on a phone the card comes before the map"
    assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing wider than a phone"


# ---------- site notice: planned maintenance (INT-29) ----------

def notice_page(site, path, notice, viewport=DESKTOP):
    """A page with /notice.json answering `notice` (None = nothing planned), counting every call to the intake."""
    ctx = site.browser.new_context(viewport=viewport, reduced_motion="reduce")
    ctx.route(INTAKE + "/**", site.intake.handle)
    box = {"notice": notice}
    ctx.route("**/notice.json", lambda route: route.fulfill(status=200, headers={"content-type": "application/json"},
                                                            body=json.dumps({"id": "t", "notice": box["notice"]})))
    ctx.add_init_script("try { localStorage.setItem('amble.asked', '1') } catch (e) {}")
    page = ctx.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    page.on("pageerror", lambda e: site.errors.append(f"{path}: {e}"))
    page.on("console", lambda m: site.errors.append(f"{path}: {said(m)}") if m.type == "error" and not expected(m, site.missing) else None)
    page.intake_calls = []
    page.on("request", lambda r: page.intake_calls.append(r.url) if r.url.startswith(INTAKE) else None)
    page.notice_box = box
    page.goto(site.base + path)
    return page


def iso(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def t_notice_heads_up_before_maintenance(site, catalog):
    """INT-29: a notice that hasn't started yet is a heads-up banner on every page, and everything still works."""
    n = {"start": iso(90), "until": iso(210), "note": "Updating our server."}
    for path in ("/", "/roadmap.html", f"/missions/{catalog['missions'][0]['id']}/", "/contact/"):
        page = notice_page(site, path, n)
        page.wait_for_selector(".site-notice.is-upcoming")
        text = page.inner_text(".site-notice")
        assert "Heads-up" in text and "Updating our server." in text and " until " in text, (path, text)
    page.wait_for_selector(".intake-form:not([hidden])")     # /contact/: the form still opens before the start


def t_notice_maintenance_stops_everything(site, catalog):
    """INT-29: during maintenance the banner says when we're back, the forms say so too (no backup Google Form, since
    it's on purpose), and not a single call goes to the intake, counting included."""
    n = {"start": iso(-5), "until": iso(60), "note": "Updating our server."}
    page = notice_page(site, "/contact/", n)
    page.wait_for_selector(".site-notice.is-active")
    assert "under maintenance" in page.inner_text(".site-notice") and "expect to be back" in page.inner_text(".site-notice")
    page.wait_for_selector(".intake-down:not([hidden])")
    assert "down for maintenance" in page.inner_text(".intake-down") and "Updating our server." in page.inner_text(".intake-down")
    assert page.is_hidden(".intake-form")
    page.goto(site.base + "/suggest/idea/")
    page.wait_for_selector(".intake-down:not([hidden])")
    assert page.is_hidden(".intake-backup"), "planned maintenance: no Google Form backup"
    page.goto(site.base + f"/missions/{catalog['missions'][1]['id']}/")
    mark(page)                                                # Mark done still works, on this device
    page.wait_for_selector(".done-head")
    page.wait_for_timeout(500)
    assert not page.intake_calls, page.intake_calls


def t_notice_until_further_notice_and_taking_longer(site, catalog):
    """INT-29: no end time says "as soon as we can"; past the end time it stays up and says it's taking longer."""
    page = notice_page(site, "/", {"start": iso(-5), "until": None, "note": ""})
    page.wait_for_selector(".site-notice.is-active")
    assert "as soon as we can" in page.inner_text(".site-notice")
    page = notice_page(site, "/", {"start": iso(-120), "until": iso(-10), "note": "Moving to a new server."})
    page.wait_for_selector(".site-notice.is-overdue")
    text = page.inner_text(".site-notice")
    assert "taking a little longer" in text and "Moving to a new server." in text, text


def t_notice_profile_waits_then_syncs(site, catalog):
    """INT-29: with a profile, a mission marked during maintenance stays on this device, Try now is greyed out, and once
    the notice is gone it reaches the profile on its own."""
    mission = catalog["missions"][2]
    page = notice_page(site, f"/missions/{mission['id']}/", None)
    key = give_profile(site, page)
    page.notice_box["notice"] = {"start": iso(-5), "until": iso(60), "note": ""}
    page.reload()
    page.wait_for_selector(".site-notice.is-active")
    before = len(page.intake_calls)
    mark(page)
    page.goto(site.base + "/me/")
    page.wait_for_selector(".profile-bar.is-local:has-text('down for maintenance')", timeout=15000)
    assert page.is_disabled(".profile-bar .try-now"), "Try now waits for the notice to go"
    assert len(page.intake_calls) == before, page.intake_calls[before:]
    assert mission["full_id"] not in [c["mission"] for c in site.intake.profiles[key]["done"].values()]
    page.notice_box["notice"] = None                          # we're back: cleared
    page.reload()
    page.wait_for_selector(".profile-bar.is-saved:has-text('Saved to your profile')", timeout=15000)
    assert not page.locator(".site-notice").count()
    assert mission["full_id"] in [c["mission"] for c in site.intake.profiles[key]["done"].values()]


def t_notice_json_is_built(site, catalog):
    """The built site has a notice.json the pages can read (nothing planned, or the notice the intake posted)."""
    got = json.loads((site.folder / "notice.json").read_text(encoding="utf-8"))
    assert "id" in got and "notice" in got, got
    n = got["notice"]
    assert n is None or (n.get("start") and "until" in n and isinstance(n.get("note", ""), str)), n


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    if not (folder / "catalog.json").exists():
        raise SystemExit(f"No built site in {folder}. Run bash tools/preview.sh or the build steps first.")
    catalog = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
    tests = [(name, fn) for name, fn in globals().items() if name.startswith("t_")]
    only = os.environ.get("SMOKE_ONLY")   # e.g. SMOKE_ONLY=stamp runs just the tests with "stamp" in the name
    if only: tests = [(n, f) for n, f in tests if only in n]
    server = serve(folder)
    failed = []
    with sync_playwright() as p:
        engine = getattr(p, os.environ.get("SMOKE_ENGINE", "chromium"))
        browser = engine.launch(channel="chrome" if os.environ.get("SMOKE_CHROME") else None)
        site = Site(browser, f"http://127.0.0.1:{server.server_address[1]}")
        site.folder = folder   # the built site, for tests that depend on what was built (Field notes posts)
        for name, fn in tests:
            label = re.sub(r"^t_", "", name).replace("_", " ")
            site.errors = []
            site.intake.mode = "up"   # a test that fails halfway can't leave the fake intake down for every test after it
            site.intake.unknown = []
            site.missing = set()
            try:
                fn(site, catalog)
                if site.intake.unknown:
                    raise AssertionError("asked Intake for a route it doesn't have: " + "; ".join(sorted(set(site.intake.unknown))[:3]))
                if site.errors:
                    raise AssertionError("browser errors: " + "; ".join(sorted(set(site.errors))[:3]))
                print(f"  ok    {label}")
            except Exception as e:  # noqa: BLE001  every failure gets reported, not just the first
                failed.append(label)
                print(f"  FAIL  {label}\n        {str(e).splitlines()[0] if str(e) else type(e).__name__}")
                if os.environ.get("SMOKE_TRACE"):
                    import traceback; traceback.print_exc()
            for ctx in browser.contexts:
                ctx.close()
        browser.close()
    server.shutdown()
    if failed:
        raise SystemExit(f"{len(failed)} of {len(tests)} browser tests failed.")
    print(f"All {len(tests)} browser tests passed.")


if __name__ == "__main__":
    main()

