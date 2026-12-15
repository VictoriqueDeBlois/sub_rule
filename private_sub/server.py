"""Private Mihomo postprocessor. Only expose through the TLS reverse proxy."""
import base64
import hmac
import os
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, BoundedSemaphore
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, unquote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import yaml

AI = "💬 Ai平台"
GROUP = "MyVPS节点"
NODE = "MyVPS-JP-Oracle"
RAW = "https://raw.githubusercontent.com/VictoriqueDeBlois/sub_rule/refs/heads/master/pref_generated.ini"
MIRROR = "https://testingcf.jsdelivr.net/gh/VictoriqueDeBlois/sub_rule@master/pref_generated.ini"
UA = "clash.meta/1.19.20"
lock = Lock()
slots = BoundedSemaphore(4)
cached = None


@lru_cache
def credential(name):
    return (Path(os.environ["CREDENTIALS_DIRECTORY"]) / name).read_text().strip()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url, headers, limit, timeout):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(Request(url, headers=headers), timeout=timeout) as res:
        data = res.read(limit + 1)
        if res.status != 200 or len(data) > limit:
            raise ValueError()
        return data


def node():
    global cached
    with lock:
        if cached and monotonic() < cached[0]:
            return cached[1]
        url = urlsplit(credential("provider"))
        if url.scheme != "https":
            raise ValueError()
        headers = {"User-Agent": UA}
        if "@" in url.netloc:
            auth, host = url.netloc.rsplit("@", 1)
            headers["Authorization"] = "Basic " + base64.b64encode(unquote(auth).encode()).decode()
            url = url._replace(netloc=host)
        data = download(url.geturl(), headers, 65536, 15)
        proxy, = yaml.safe_load(data)["proxies"]
        if proxy["type"] != "trojan" or not all(proxy.get(k) for k in ("server", "port", "password")):
            raise ValueError()
        proxy.update(name=NODE, udp=True)
        proxy["dialer-proxy"] = "DIRECT"
        cached = monotonic() + 3600, proxy
        return proxy


def merge(config, proxy):
    groups = config["proxy-groups"]
    ai, = [g for g in groups if g["name"] == AI]
    if ai["type"] != "select" or not ai.get("proxies"):
        raise ValueError()
    if not any(AI in r.split(",")[2:] for r in config["rules"]):
        raise ValueError()
    proxies = config.setdefault("proxies", [])
    if any(x["name"] in (GROUP, NODE) for x in groups + proxies):
        raise ValueError()
    for g in groups:
        if g.get("include-all") or g.get("include-all-proxies"):
            raise ValueError()
        if set(g.get("proxies", [])) & {GROUP, NODE}:
            raise ValueError()
    proxies.append(proxy)
    groups.insert(groups.index(ai), {"name": GROUP, "type": "select", "proxies": [NODE]})
    ai["proxies"] = [GROUP, *ai["proxies"]]
    return config


def convert(query, agent):
    pairs = parse_qsl(query, keep_blank_values=True, max_num_fields=100)
    if [v for k, v in pairs if k == "target"] != ["clash"]:
        raise ValueError()
    if len([v for k, v in pairs if k == "url" and v]) != 1:
        raise ValueError()
    def fetch(q):
        return download("http://127.0.0.1:25500/sub?" + q, {"User-Agent": agent}, 8388608, 90)
    try:
        data = fetch(query)
    except HTTPError as exc:
        if exc.code != 400 or ("config", RAW) not in pairs or b"External configuration error" not in exc.read(512):
            raise
        data = fetch(urlencode([(k, MIRROR if (k, v) == ("config", RAW) else v) for k, v in pairs]))
    config = yaml.safe_load(data)
    return yaml.safe_dump(merge(config, node()), allow_unicode=True, sort_keys=False).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Type", "text/yaml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if not hmac.compare_digest(path.encode(), ("/private/" + credential("key") + "/sub").encode()):
            return self.reply(404)
        if not slots.acquire(False):
            return self.reply(503)
        try:
            body = convert(query, self.headers.get("User-Agent") or UA)
        except (ValueError, KeyError, TypeError, yaml.YAMLError):
            return self.reply(422, b"Expected Clash YAML with compatible AI group, rules and single Trojan provider.")
        except Exception:
            return self.reply(502, b"Conversion or provider unavailable.")
        finally:
            slots.release()
        self.reply(200, body)


if __name__ == "__main__":
    if len(credential("key")) != 64 or not credential("provider").startswith("https://"):
        raise SystemExit("Invalid credentials")
    ThreadingHTTPServer(("127.0.0.1", 18571), Handler).serve_forever()
