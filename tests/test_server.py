import base64
import http.client
import threading
import unittest

from app.logutil import JsonLogger
from app.server import FeedServer
from app.service import UpstreamUnavailable

from helpers import make_cfg

LOGGER = JsonLogger("ERROR")
ICS_BODY = "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"


class FakeService:
    def __init__(self):
        self.calls = 0
        self.error = None

    def get_ics(self):
        self.calls += 1
        if self.error:
            raise self.error
        return ICS_BODY, "miss"


class ServerTest(unittest.TestCase):
    def start(self, mutate=None):
        def apply(cfg):
            cfg["http"].update({"host": "127.0.0.1", "port": 0})
            if mutate:
                mutate(cfg)

        cfg = make_cfg(mutate=apply)
        service = FakeService()
        server = FeedServer(cfg, service, LOGGER)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server, service

    def request(self, server, path, headers=None, method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        status = response.status
        response_headers = dict(response.getheaders())
        connection.close()
        return status, response_headers, body

    def test_health_check_without_upstream_call(self):
        server, service = self.start()
        status, _, body = self.request(server, "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"ok\n")
        self.assertEqual(service.calls, 0)

    def test_unknown_path_404(self):
        server, _ = self.start()
        status, _, _ = self.request(server, "/nope")
        self.assertEqual(status, 404)

    def test_feed_serves_ics(self):
        server, service = self.start()
        status, headers, body = self.request(server, "/calendar.ics")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/calendar; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "public, max-age=3600")
        self.assertEqual(body.decode("utf-8"), ICS_BODY)
        self.assertEqual(service.calls, 1)

    def test_post_is_404(self):
        server, _ = self.start()
        status, _, _ = self.request(server, "/calendar.ics", method="POST")
        self.assertEqual(status, 404)

    def test_upstream_backoff_returns_503(self):
        server, service = self.start()
        service.error = UpstreamUnavailable("down")
        status, headers, _ = self.request(server, "/calendar.ics")
        self.assertEqual(status, 503)
        self.assertEqual(headers["Retry-After"], "3600")

    def test_bearer_token_required(self):
        server, _ = self.start(mutate=lambda c: c["http"].update({"bearer_token": "tok"}))
        status, _, _ = self.request(server, "/calendar.ics")
        self.assertEqual(status, 401)
        status, _, _ = self.request(server, "/calendar.ics", {"Authorization": "Bearer wrong"})
        self.assertEqual(status, 401)
        status, _, _ = self.request(server, "/calendar.ics", {"Authorization": "Bearer tok"})
        self.assertEqual(status, 200)
        status, _, _ = self.request(server, "/calendar.ics?token=tok")
        self.assertEqual(status, 200)

    def test_basic_auth_required(self):
        server, _ = self.start(mutate=lambda c: c["http"].update({"basic_auth": "user:pass"}))
        status, _, _ = self.request(server, "/calendar.ics")
        self.assertEqual(status, 401)
        credentials = base64.b64encode(b"user:pass").decode("ascii")
        status, _, _ = self.request(server, "/calendar.ics", {"Authorization": f"Basic {credentials}"})
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
