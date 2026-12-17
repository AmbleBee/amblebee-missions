"""The link checker only ever reaches public websites (tools/mission_management/linkcheck.py). Standard library only,
no network: local addresses are refused before anything is sent, and a redirect is tested against a throwaway server
on this computer.

    python tools/mission_management/linkcheck_test.py
"""
import http.server, socket, sys, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linkcheck  # noqa: E402

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{extra}]"))
    if not ok: fails.append(name)


# ---------- addresses that never get a request ----------
for url in ("http://localhost:8765/", "http://127.0.0.1/", "http://192.168.1.20/admin", "http://10.0.0.5/", "http://172.16.0.1/",
            "http://100.100.100.100/", "http://169.254.169.254/latest/meta-data", "http://[::1]/", "http://[fd00::1]/",
            "http://[::ffff:127.0.0.1]/", "http://nas.local/", "http://router.lan/", "http://0.0.0.0/"):
    try:
        linkcheck._public_host(url)
        check(f"refused: {url}", False, "allowed")
    except linkcheck.NotPublic:
        check(f"refused: {url}", True)
r = linkcheck.check_url("http://192.168.1.20/admin", force=True)
check("a private link is reported, not checked", r["status"] == "broken" and "isn't a public website" in r["note"] and r["code"] is None, r)
try:
    linkcheck._public_host("http://203.0.113.10/")   # documentation range: not public either
    check("documentation addresses are refused too", False)
except linkcheck.NotPublic:
    check("documentation addresses are refused too", True)
linkcheck._public_host("http://93.184.215.14/")      # a public address literal passes (no look-up needed)
check("a public address passes", True)

# ---------- a redirect into a private address isn't followed ----------
hits = []


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_HEAD(self):
        hits.append(self.path)
        if self.path == "/start":
            self.send_response(302); self.send_header("Location", f"http://localhost:{port}/secret"); self.end_headers()
        elif self.path == "/hop":
            self.send_response(302); self.send_header("Location", f"http://127.0.0.1:{port}/fine"); self.end_headers()
        else:
            self.send_response(200); self.end_headers()
    do_GET = do_HEAD


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
real = linkcheck._public_host


def only_this_server(url):   # stands in for "a public site": this test server at 127.0.0.1, and nothing else
    from urllib.parse import urlsplit
    p = urlsplit(url)
    if p.hostname == "127.0.0.1" and p.port == port:
        return
    real(url)


linkcheck._public_host = only_this_server
try:
    r = linkcheck.check_url(f"http://127.0.0.1:{port}/start", force=True)
    check("a redirect to a private address is not followed", "/secret" not in hits, hits)
    check("...and is reported as not checked", r["status"] == "unknown" and "isn't a public website" in r["note"], r)
    r = linkcheck.check_url(f"http://127.0.0.1:{port}/hop", force=True)
    check("a redirect to an allowed site is still followed", "/fine" in hits and r["status"] == "moved", r)
    r = linkcheck.check_url(f"http://127.0.0.1:{port}/plain", force=True)
    check("an ordinary allowed link still works", r["status"] == "ok", r)
finally:
    linkcheck._public_host = real
    srv.shutdown()

print(f"\n{len(fails)} failed" if fails else "\nAll checks passed")
sys.exit(1 if fails else 0)
