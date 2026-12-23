import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .service import UpstreamUnavailable


class FeedServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, cfg, service, logger):
        self.cfg = cfg
        self.service = service
        self.log = logger
        super().__init__((cfg["http"]["host"], int(cfg["http"]["port"])), FeedHandler)


class FeedHandler(BaseHTTPRequestHandler):
    server_version = "webuntis-ics/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        self.server.log.debug("http_request", detail=fmt % args)

    def _send(self, status, body=b"", content_type="text/plain; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        http_cfg = self.server.cfg["http"]
        if path == http_cfg["health_path"]:
            self._send(200, "ok\n")
            return
        if path != http_cfg["path"]:
            self._send(404, "not found\n")
            return
        if not self._authorized(parsed):
            if http_cfg.get("bearer_token"):
                challenge = "Bearer"
            else:
                challenge = 'Basic realm="webuntis-ics"'
            self._send(401, "unauthorized\n", headers={"WWW-Authenticate": challenge})
            return
        max_age = int(self.server.cfg["cache"]["max_age"])
        try:
            ics, cache_status = self.server.service.get_ics()
        except UpstreamUnavailable as error:
            self.server.log.warning("feed_upstream_backoff", error=str(error))
            retry_after = int(self.server.cfg["cache"]["failure_backoff"])
            self._send(503, "upstream unavailable; retry later\n", headers={"Retry-After": str(retry_after)})
            return
        except Exception as error:
            self.server.log.error("feed_generation_failed", error=str(error))
            self._send(502, "upstream fetch failed\n")
            return
        self._send(
            200,
            ics,
            content_type="text/calendar; charset=utf-8",
            headers={"Cache-Control": f"public, max-age={max_age}"},
        )
        self.server.log.info("feed_served", path=path, cache=cache_status)

    def do_POST(self):
        self._send(404, "not found\n")

    do_PUT = do_POST
    do_DELETE = do_POST

    def _authorized(self, parsed):
        http_cfg = self.server.cfg["http"]
        auth = self.headers.get("Authorization", "")
        bearer = http_cfg.get("bearer_token")
        basic = http_cfg.get("basic_auth")
        if bearer:
            if auth.startswith("Bearer "):
                token = auth[len("Bearer "):]
            else:
                token = parse_qs(parsed.query).get("token", [""])[0]
            return bool(token) and hmac.compare_digest(token, bearer)
        if basic:
            expected = "Basic " + base64.b64encode(basic.encode("utf-8")).decode("ascii")
            return hmac.compare_digest(auth, expected)
        return True
