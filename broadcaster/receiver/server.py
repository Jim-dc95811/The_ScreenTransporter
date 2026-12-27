"""The Screen Transporter: read-only LAN audience service."""
import base64
from collections import deque
import hashlib
import http.server
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit, parse_qs
from webm_index import WebMIndex
from sync_clock import GroupClock
from join_qr import qr_png

ROOT = Path(__file__).resolve().parent
MAX_CHUNK = 16 * 1024 * 1024
MAX_JSON = 8192
MAX_TARGET = 4096
MAX_QUERY_FIELDS = 8
MAX_INTEGER = (1 << 53) - 1  # lossless in browser JavaScript
MAX_READ = 768 * 1024  # bounded refill batch; never wait for future media
MAX_CHUNKS = 4096
IDLE_EXPIRY = 300
CAPTURE_CONNECTIONS = 8
VIEWER_CONNECTIONS = 64
STALE = 60
MIME = re.compile(r'^video/webm(?:\s*;\s*codecs\s*=\s*"?[a-z0-9., _-]+"?)?$', re.I)
SID = re.compile(r'^[a-zA-Z0-9-]{12,80}$')


def parse_wan_endpoint(value):
    """Explicit external HTTP authority for the optional WAN experiment."""
    value = value.strip()
    if value.startswith("http://"):
        value = value[7:]
    if value.endswith("/"):
        value = value[:-1]
    host, sep, port = value.partition(":")
    ip = ipaddress.IPv4Address(host)
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        raise ValueError("Enter a public unicast IPv4 address.")
    if not sep:
        port = "8834"
    if not re.fullmatch(r"[1-9][0-9]{0,4}", port) or int(port) > 65535:
        raise ValueError("Enter a valid external port (1–65535).")
    return f"{ip}:{port}"


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Session:
    def __init__(self, sid, mime, quality, max_bytes, seconds, now):
        self.sid, self.mime, self.quality = sid, mime, quality
        self.max_bytes, self.seconds = max_bytes, seconds
        self.created = self.last = now
        self.index = WebMIndex()
        self.chunks = deque()  # offset, bytes, received time
        self.end = 0
        self.count = 0
        self.last_hash = None
        self.finished = False
        self.finished_at = None
        self.error = ""
        self.resident = 0

    @property
    def base(self):
        return self.chunks[0][0] if self.chunks else self.end

    def append(self, seq, data, now):
        digest = hashlib.sha256(data).digest()
        if seq == self.count - 1 and self.last_hash == digest:
            return self.count  # acknowledgement lost: safe retry
        if self.finished:
            raise RequestError(409, "Recording is closed")
        if seq != self.count:
            raise RequestError(409, f"Expected sequence {self.count}; received {seq}")
        prior_media = self.index.latest_media
        prior_init = self.index.init
        prior_anchor = self.index.anchors[-1][0] if self.index.anchors else -1
        try:
            self.index.feed(data, now)
        except (ValueError, OverflowError) as e:
            self.finished = True
            self.finished_at = now
            self.error = "WebM parse failed: " + str(e)
            # Do not expose anchors or initialization discovered in a chunk
            # that was rejected. Keep only already acknowledged media.
            self.index.init = prior_init
            while self.index.anchors and self.index.anchors[-1][0] > prior_anchor:
                self.index.anchors.pop()
            self.index.latest_media = prior_media
            while self.index.media_anchors and self.index.media_anchors[-1][0] > prior_anchor:
                self.index.media_anchors.pop()
            self.index.pending.clear()
            self.index.header_bytes.clear()
            raise RequestError(422, self.error)
        self.chunks.append((self.end, data, now))
        self.end += len(data)
        self.count += 1
        self.last_hash = digest
        self.last = now
        self.resident += len(data)
        # Retain a bounded history on the VM, regardless of viewer speed.
        while len(self.chunks) > 1 and (self.resident > self.max_bytes or len(self.chunks) > MAX_CHUNKS or now-self.chunks[0][2] > self.seconds):
            _, old, _ = self.chunks.popleft()
            self.resident -= len(old)
        while self.index.anchors and self.index.anchors[0][0] < self.base:
            self.index.anchors.popleft()
        while self.index.media_anchors and self.index.media_anchors[0][0] < self.base:
            self.index.media_anchors.popleft()
        return self.count

    def describe(self, now, delay):
        anchors = self.index.anchors
        # Choose a recent random access point at least delay seconds behind live.
        chosen = None
        if anchors:
            candidates = [a for a in anchors if a[1] <= self.last - delay]
            chosen = (candidates[-1] if candidates else anchors[0])[0]
        return {"sid": self.sid, "mime": self.mime, "quality": self.quality,
                "finished": self.finished, "error": self.error, "nextSequence": self.count,
                "base": self.base, "end": self.end, "join": chosen,
                "initReady": self.index.init is not None,
                "receivedBytes": self.end, "retainedBytes": self.resident,
                "idleSeconds": round(now-self.last, 1), "historySeconds": self.seconds}

    def read(self, offset):
        if offset < self.base:
            raise RequestError(410, "Requested media aged out; rejoin the live stream")
        if offset > self.end:
            raise RequestError(416, "Offset is beyond the stream")
        if offset == self.end:
            return b"", offset
        # Fill one response from adjacent retained chunks. A WAN viewer
        # should not have to spend a round trip per WebM element. Preserve
        # every byte, absolute offset and the existing finite response cap.
        # Never wait for the publisher to create future bytes; the state lock
        # is held only during this bounded snapshot, not while sending it.
        end = min(self.end, offset + MAX_READ)
        cursor = offset
        parts = []
        for start, data, _ in self.chunks:
            stop = start + len(data)
            if stop <= cursor:
                continue
            if start > cursor:
                break
            take = min(stop, end)
            parts.append(data[cursor-start:take-start])
            cursor = take
            if cursor == end:
                return b"".join(parts), cursor
        raise RequestError(410, "Requested bytes are no longer retained")


class State:
    def __init__(self, max_bytes=96*1024*1024, seconds=120, clock=time.monotonic, idle_expiry=IDLE_EXPIRY):
        self.lock = threading.RLock()
        self.session = None
        self.max_bytes, self.seconds, self.clock = max_bytes, seconds, clock
        self.idle_expiry = idle_expiry
        self.mode = "synchronized"
        self.group_delay = 10
        self.group = GroupClock()
        self.viewers = {}
        self.viewer_limit = 256

    def audience(self, now, token=None):
        # Expiring, bounded, anonymous page heartbeats; not a socket count.
        for key in list(self.viewers):
            if now-self.viewers[key] > 12:
                del self.viewers[key]
        if token and (token in self.viewers or len(self.viewers) < self.viewer_limit):
            self.viewers[token] = now
        return len(self.viewers)

    def presentation(self, now, token=None):
        s = self.session
        result = {"mode":self.mode, "delay":self.group_delay,
                  "viewers":self.audience(now,token), "sync":None}
        if self.mode == "synchronized" and s:
            first = s.index.media_anchors[0][1] if s.index.media_anchors else None
            result["sync"] = self.group.sample(now,first,s.index.latest_media,self.group_delay,s.finished)
        return result

    def configure(self, obj):
        if set(obj) != {"mode","delay","resync"} or obj["mode"] not in ("independent","synchronized") or type(obj["delay"]) is not int or obj["delay"] not in (5,10,20) or type(obj["resync"]) is not bool:
            raise RequestError(400,"Invalid presentation settings")
        with self.lock:
            now = self.clock()
            changed = self.mode != obj["mode"] or self.group_delay != obj["delay"]
            self.mode, self.group_delay = obj["mode"], obj["delay"]
            if changed or obj["resync"]:
                s = self.session
                if self.mode == "synchronized" and s and s.index.media_anchors and s.index.latest_media is not None:
                    first=s.index.media_anchors[0][1]
                    self.group.reset(now,max(first,s.index.latest_media-self.group_delay),2.5)
                else:
                    self.group.reset(now)
            return self.presentation(now)

    def start(self, info):
        sid = info.get("sid", "")
        mime = info.get("mime", "")
        quality = info.get("quality", "")
        if not isinstance(sid, str) or not SID.fullmatch(sid):
            raise RequestError(400, "Invalid session ID")
        if not isinstance(mime, str) or not MIME.fullmatch(mime) or len(mime) > 150:
            raise RequestError(400, "Expected a supported WebM video MIME type")
        if not isinstance(quality, str) or len(quality) > 100:
            raise RequestError(400, "Invalid quality")
        with self.lock:
            now = self.clock()
            s = self.session
            if s and s.sid == sid:
                return {"ok": True, "nextSequence": s.count}
            if s and not s.finished and now-s.last < STALE:
                raise RequestError(409, "A recording is already active. Stop it in the original tab.")
            self.session = Session(sid, mime, quality, self.max_bytes, self.seconds, now)
            self.group.reset(now)
            return {"ok": True, "nextSequence": 0}

    def expire(self):
        # Release the RAM history even when no new media arrives. Viewers do
        # not renew its lifetime. Preserve a grace period after a clean stop.
        with self.lock:
            s = self.session
            if s and self.clock() - max(s.last, s.finished_at or s.last) >= self.idle_expiry:
                self.session = None
                return True
            return False

    def get(self, sid):
        if not self.session or self.session.sid != sid:
            raise RequestError(404, "Recording not found or replaced")
        return self.session


def lan_ips():
    # Enumerate assigned IPv4 addresses; no external network lookup.
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                       if not x[4][0].startswith("127.")})
    except OSError:
        return []


def page_policy(data):
    # HTML normalizes CRLF/CR to LF before hashing inline scripts. The two
    # shipped pages have only inline JS and CSS; blob: is required for MSE.
    html = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script\s*>", html, re.I | re.S)
    sources = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() + "'" for code in scripts)
    return ("default-src 'none'; script-src " + (sources or "'none'") +
            "; style-src 'unsafe-inline'; connect-src 'self'; media-src 'self' blob:; "
            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # HTTP headers and response bodies are separate writes. Prevent avoidable
    # Nagle/delayed-ACK waits on the established viewer TCP connection.
    disable_nagle_algorithm = True
    server_version = "BrowserShareTool"
    sys_version = ""

    def handle_expect_100(self):
        # Neither shipped browser page uses Expect: 100-continue.
        self.close_connection = True
        self.json(417, {"ok": False, "error": "Expect is not supported"})
        return False

    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, ssl.SSLError):
            self.close_connection = True

    def send(self, status, data=b"", ctype="application/octet-stream", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if self.close_connection:
            self.send_header("Connection", "close")
        for key, val in (extra or {}).items():
            self.send_header(key, str(val))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def json(self, status, value):
        self.send(status, json.dumps(value).encode(), "application/json; charset=utf-8")

    def content_length(self):
        # Reject ambiguous HTTP framing rather than interpreting it.
        if self.headers.get_all("Transfer-Encoding"):
            raise RequestError(400, "Transfer-Encoding is not supported")
        values = self.headers.get_all("Content-Length") or []
        if not values:
            return 0
        if len(values) != 1 or not re.fullmatch(r"[0-9]{1,10}", values[0]):
            raise RequestError(400, "Invalid or duplicate Content-Length")
        return int(values[0])

    def body(self, limit):
        n = self.content_length()
        if not 0 < n <= limit:
            raise RequestError(413, "Invalid or oversized request")
        data = self.rfile.read(n)
        if len(data) != n:
            raise RequestError(400, "Incomplete upload")
        return data

    def validate_context(self, method, path):
        # Host pinning protects the IP-based service from DNS-rebinding style
        # browser requests. The actual destination address is socket-derived.
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1:
            raise RequestError(400, "Expected exactly one Host header")
        host = hosts[0].lower()
        destination = self.connection.getsockname()[0]
        allowed = {"localhost", destination}
        if self.server.capture:
            allowed.add("127.0.0.1")
        else:
            allowed.update(self.server.viewer_hosts)
        valid = {f"{name}:{self.server.server_port}" for name in allowed}
        if self.server.server_port == 80:
            valid.update(allowed)
        # Optional experiment: permit only the explicitly configured external
        # authority, including its translated public port.
        if self.server.wan_endpoint:
            valid.add(self.server.wan_endpoint)
            if self.server.wan_endpoint.endswith(":80"):
                valid.add(self.server.wan_endpoint.removesuffix(":80"))
        if self.server.internet:
            valid = {self.server.internet.endpoint}
        if host not in valid:
            raise RequestError(403, "Host is not a configured local address")
        # Browser API requests must be same-origin. Direct native clients
        # without Fetch Metadata remain supported on the trusted LAN.
        origins = self.headers.get_all("Origin") or []
        sites = self.headers.get_all("Sec-Fetch-Site") or []
        if len(origins) > 1 or len(sites) > 1:
            raise RequestError(400, "Ambiguous browser context")
        if path.startswith("/api/"):
            scheme = "https://" if self.server.internet else "http://"
            if origins and origins[0] != scheme + host:
                # Default HTTP port is omitted in browser origins.
                if self.server.internet or not host.endswith(":80") or origins[0] != scheme + host.removesuffix(":80"):
                    raise RequestError(403, "Cross-origin API request denied")
            if sites and sites[0] not in ("same-origin", "none"):
                raise RequestError(403, "Cross-site API request denied")
        if method == "GET" and self.content_length():
            raise RequestError(400, "GET must not contain a request body")

    def run(self, method):
        try:
            if len(self.path) > MAX_TARGET:
                raise RequestError(414, "Request target too long")
            try:
                u = urlsplit(self.path)
                if u.scheme or u.netloc or u.fragment or not u.path.startswith("/"):
                    raise ValueError("Not an origin-form path")
                q = parse_qs(u.query, keep_blank_values=True, strict_parsing=True, max_num_fields=MAX_QUERY_FIELDS)
                if any(len(v) != 1 for v in q.values()):
                    raise ValueError("Duplicate query parameter")
            except ValueError:
                raise RequestError(400, "Invalid request target or query")
            self.validate_context(method, u.path)
            if self.server.internet and method == "GET" and u.path in ("/","/index.html","/filing-lady.webp","/api/presentation","/api/live","/api/init","/api/read"):
                result = self.server.internet.authorize(self.headers)
                if result != 200:
                    raise RequestError(result, "Use the ScreenTransporter Internet Receiver" if result == 403 else "One receiver is already connected; retry after 20 seconds")
            def parameters(required=(), optional=()):
                if not set(required) <= q.keys() or not q.keys() <= set(required) | set(optional):
                    raise RequestError(400, "Unexpected or missing query parameter")
            def arg(name, default=""):
                return q.get(name, [default])[0]
            def number(name, default=None):
                raw = arg(name, default)
                if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,16}", raw):
                    raise RequestError(400, "Invalid " + name)
                n = int(raw)
                if n > MAX_INTEGER:
                    raise RequestError(400, "Invalid " + name)
                return n
            state = self.server.state
            local = self.server.capture
            if method == "POST":
                self.close_connection = True
                raise RequestError(405, "Viewer server is read-only")
            if u.path == "/" or u.path == "/index.html":
                parameters()
                name = "viewer.html"
                data = (ROOT/name).read_bytes()
                return self.send(200, data, "text/html; charset=utf-8", extra={"Content-Security-Policy": page_policy(data), "Permissions-Policy": "camera=(), microphone=()"})
            if u.path == "/filing-lady.webp":
                parameters()
                return self.send(200,(ROOT/"filing-lady.webp").read_bytes(),"image/webp")
            if u.path == "/api/presentation":
                parameters()
                with state.lock:
                    info=state.presentation(state.clock())
                return self.json(200,info)
            if u.path == "/api/live":
                parameters(optional=("delay","viewer"))
                delay = min(30, max(3, number("delay", "10")))
                token = arg("viewer")
                if token and not re.fullmatch(r"[0-9a-f]{32}",token):
                    raise RequestError(400,"Invalid viewer heartbeat")
                with state.lock:
                    now=state.clock()
                    s=state.session
                    info=state.presentation(now,token if not local else None)
                    group=info["mode"] == "synchronized"
                    obj=s.describe(now,info["delay"] if group else delay) if s else None
                    sync=info["sync"]
                    if obj and group and sync and sync["position"] is not None and s.index.media_anchors:
                        # Include a preceding random-access point plus a little seek margin.
                        target=sync["position"]-2
                        candidates=[a for a in s.index.media_anchors if a[1]<=target]
                        obj["join"]=(candidates[-1] if candidates else s.index.media_anchors[0])[0]
                    if obj: obj.update(info)
                return self.json(200, {"live": obj, **info})
            if u.path == "/api/init":
                parameters(("sid",))
                with state.lock:
                    s = state.get(arg("sid"))
                    data = s.index.init
                return self.send(200, data) if data else self.send(204)
            if u.path == "/api/read":
                parameters(("sid", "offset"))
                with state.lock:
                    s = state.get(arg("sid"))
                    data, nxt = s.read(number("offset"))
                return self.send(200 if data else 204, data, extra={"X-Next-Offset": nxt})
            raise RequestError(404, "Not found")
        except RequestError as e:
            # Many errors happen before reading the request body. Do not
            # interpret its remaining bytes as another keep-alive request.
            self.close_connection = True
            try:
                self.json(e.status, {"ok": False, "error": str(e)})
            except OSError:
                pass
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            self.close_connection = True
            print("Request failed:", type(e).__name__, flush=True)
            try:
                self.json(500, {"ok": False, "error": "Server error; see VM console"})
            except OSError:
                self.close_connection = True

    def do_GET(self):
        self.run("GET")

    def do_POST(self):
        self.run("POST")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, state, capture, viewer_port=8824, max_connections=None, viewer_hosts=(), wan_endpoint=None, internet=None):
        if capture:
            raise ValueError("The audience server is read-only.")
        self.state, self.capture, self.viewer_port = state, False, viewer_port
        self.internet = internet
        if internet: state.mode = "independent"
        self.viewer_hosts = {socket.gethostname().lower(), *viewer_hosts}
        self.wan_endpoint = parse_wan_endpoint(wan_endpoint) if wan_endpoint is not None else None
        limit = max_connections if max_connections is not None else (CAPTURE_CONNECTIONS if capture else VIEWER_CONNECTIONS)
        self.slots = threading.BoundedSemaphore(limit)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        # Reserve before creating a thread; publisher and viewer have separate
        # pools, so LAN saturation cannot consume publisher worker slots.
        if not self.slots.acquire(blocking=False):
            try:
                request.settimeout(0.1)
                if not self.internet: request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\nRetry-After: 1\r\n\r\n")
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            if self.internet:
                try:
                    request.settimeout(8)
                    request = self.internet.context.wrap_socket(request, server_side=True)
                except (OSError, ssl.SSLError):
                    self.shutdown_request(request)
                    return
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def service_actions(self):
        if not self.capture:
            self.state.expire()

