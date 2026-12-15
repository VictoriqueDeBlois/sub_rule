"""Short subscriptions. Never redirect clients or accept arbitrary backend URLs."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.error import HTTPError

from cryptography.fernet import Fernet
from server import RAW, MIRROR, UA, credential, download, slots

SITE = "https://s.graywolf.top"
WEB = "https://sub.graywolf.top"
ROOT = Path(__file__).parent
TOKEN = re.compile(r"[A-Za-z0-9_-]{22}")


def db():
    conn = sqlite3.connect(Path(os.environ["STATE_DIRECTORY"]) / "links.sqlite", timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def check(value, name):
    return isinstance(value, str) and hmac.compare_digest(value.encode(), credential(name).encode())


def parse_target(link):
    if not isinstance(link, str) or len(link) > 7900 or not link.isascii() or any(ord(c) < 33 for c in link):
        raise ValueError()
    url = urlsplit(link)
    if url.scheme != "https" or url.netloc != "sub.graywolf.top" or url.fragment:
        raise ValueError()
    private = url.path != "/sub"
    if private and not check_path(url.path):
        raise PermissionError()
    pairs = parse_qsl(url.query, keep_blank_values=True, max_num_fields=30, errors="strict")
    args = dict(pairs)
    allowed = {"target", "url", "config", "include", "exclude", "emoji", "udp", "sort", "scv", "list"}
    if len(args) != len(pairs) or args.keys() - allowed or not args.get("target") or not args.get("url"):
        raise ValueError()
    if private and (args["target"] != "clash" or args.get("list") == "true"):
        raise ValueError()
    for item in args["url"].split("|") + ([args["config"]] if args.get("config") else []):
        if urlsplit(item).scheme not in ("https", "http") or not urlsplit(item).hostname:
            raise ValueError()
    return private, urlencode(pairs)


def check_path(path):
    match = re.fullmatch("/private/([a-f0-9]{64})/sub", path)
    return match and check(match[1], "key")


def encrypt(token, query):
    return Fernet(credential("cipher")).encrypt(json.dumps([token, query]).encode())


def decrypt(row):
    token, query = json.loads(Fernet(credential("cipher")).decrypt(row["data"]))
    if digest(token) != row["id"]:
        raise ValueError()
    return token, query


def save(conn, body, existing=None):
    name = body.get("name", "").strip()
    if len(name) > 80:
        raise ValueError()
    expires = int(body.get("expires", 0))
    if not 0 <= expires <= 253402300799:
        raise ValueError()
    token = decrypt(existing)[0] if existing else secrets.token_urlsafe(16)
    if not existing or body.get("url"):
        private, query = parse_target(body["url"])
        if not existing and not private and not check(body.get("key"), "key"):
            raise PermissionError()
        data = encrypt(token, query)
    else:
        private, data = existing["private"], existing["data"]
    if existing:
        conn.execute("UPDATE links SET name=?,expires=?,private=?,data=? WHERE id=?",
                     (name, expires, private, data, existing["id"]))
    else:
        conn.execute("INSERT INTO links(id,name,expires,private,data,created) VALUES(?,?,?,?,?,?)",
                     (digest(token), name, expires, private, data, int(time.time())))
    return {"url": SITE + "/" + token}


def fetch(row, query):
    if row["private"]:
        url = "http://127.0.0.1:18571/private/" + credential("key") + "/sub?"
    else:
        url = "http://127.0.0.1:25500/sub?"
    def get(q):
        return download(url + q, {"User-Agent": UA}, 8388608, 205)
    try:
        return get(query)
    except HTTPError as exc:
        args = dict(parse_qsl(query, keep_blank_values=True))
        if row["private"] or exc.code != 400 or args.get("config") != RAW or b"External configuration error" not in exc.read(512):
            raise
        args["config"] = MIRROR
        return get(urlencode(args))


def active(row):
    return row and row["enabled"] and (not row["expires"] or row["expires"] > time.time())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data=b"", mime="text/plain; charset=utf-8"):
        if isinstance(data, (list, dict)):
            data, mime = json.dumps(data).encode(), "application/json"
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        if self.path == "/api/create":
            self.send_header("Access-Control-Allow-Origin", WEB)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.reply(204 if self.path == "/api/create" else 404)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if self.path not in ("/api/create", "/api/manage"):
            return self.reply(404)
        if origin and origin != (WEB if self.path == "/api/create" else SITE):
            return self.reply(403)
        if self.headers.get_content_type() != "application/json":
            return self.reply(415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                return self.reply(413)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
            with closing(db()) as conn, conn:
                if self.path == "/api/create":
                    result = save(conn, body)
                else:
                    if not check(body.get("admin"), "admin"):
                        raise PermissionError()
                    result = self.manage(conn, body)
        except PermissionError:
            return self.reply(403)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return self.reply(400)
        except Exception:
            return self.reply(500)
        self.reply(200, result)

    def manage(self, conn, body):
        op = body["op"]
        if op == "list":
            return [dict(r) for r in conn.execute(
                "SELECT id,name,private,created,expires,enabled,hits,last FROM links ORDER BY created DESC")]
        row = conn.execute("SELECT * FROM links WHERE id=?", (body["id"],)).fetchone()
        if not row:
            raise ValueError()
        if op == "copy":
            return {"url": SITE + "/" + decrypt(row)[0]}
        if op == "save":
            save(conn, body, row)
        elif op == "delete":
            conn.execute("DELETE FROM links WHERE id=?", (row["id"],))
        elif op in ("enable", "disable"):
            conn.execute("UPDATE links SET enabled=? WHERE id=?", (op == "enable", row["id"]))
        else:
            raise ValueError()
        return {}

    def do_GET(self):
        if self.path in ("/", "/admin.js", "/admin.css"):
            name = self.path[1:] or "admin.html"
            mime = {"html": "text/html", "js": "application/javascript", "css": "text/css"}
            return self.reply(200, (ROOT / name).read_bytes(), mime[name.split(".")[1]] + "; charset=utf-8")
        token = self.path[1:]
        if not TOKEN.fullmatch(token):
            return self.reply(404)
        with closing(db()) as conn:
            row = conn.execute("SELECT * FROM links WHERE id=?", (digest(token),)).fetchone()
            if not active(row):
                return self.reply(404)
            if not slots.acquire(False):
                return self.reply(503)
            try:
                payload = fetch(row, decrypt(row)[1])
            except Exception:
                return self.reply(502)
            finally:
                slots.release()
            now = int(time.time())
            with conn:
                changed = conn.execute("UPDATE links SET hits=hits+1,last=? WHERE id=? AND data=? "
                                       "AND enabled=1 AND (expires=0 OR expires>?)",
                                       (now, row["id"], row["data"], now)).rowcount
        if not changed:
            return self.reply(404)
        self.reply(200, payload, "application/octet-stream")


if __name__ == "__main__":
    Fernet(credential("cipher"))
    if any(len(credential(n)) != 64 for n in ("key", "admin")):
        raise SystemExit("Check credentials")
    with closing(db()) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS links(
            id TEXT PRIMARY KEY, name TEXT, private INTEGER, data BLOB, created INTEGER,
            expires INTEGER, enabled INTEGER DEFAULT 1, hits INTEGER DEFAULT 0, last INTEGER DEFAULT 0)""")
    ThreadingHTTPServer(("127.0.0.1", 18572), Handler).serve_forever()
