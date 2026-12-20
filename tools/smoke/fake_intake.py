"""FakeIntake: a hand-written stand-in for AmbleBee Intake's public API, so the browser tests never reach the real one.
It answers only the routes in tools/fake_intake_routes.json, which Intake's CI checks against its real API
(docs/systems/intake-integration.md). Update it in the same PR as any Intake call the site makes.
"""
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path


INTAKE = "https://amblebee-intake.tail58116.ts.net"   # API in site/js/intake.js; the tests stand in for it
# The Intake routes FakeIntake answers. Intake's CI checks each against its real public API (tests/fake_api_test.py
# there), so the fake can't drift onto a route or method the real one doesn't have. A route not listed fails the test.
FAKE_ROUTES = json.loads((Path(__file__).resolve().parent.parent / "fake_intake_routes.json").read_text(encoding="utf-8"))["routes"]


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
