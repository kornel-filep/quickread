"""Synthetics canary (specs/007-live-quality-evals): the sign-in journey against a local stand-in for the web view."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import boto3
import pytest

from quickread import canary

PASSWORD = "only for the synthetic reader"
COOKIE = "s3cr3t-session-value"


def serve(behaviour):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body=b"", headers=()):
            self.send_response(status)
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self.send(200, b'<html><div id="root"></div></html>')
            if self.path == "/api/digests":
                if behaviour.get("digests_status"):
                    return self.send(behaviour["digests_status"], b'{"error": "boom"}')
                if behaviour.get("private"):
                    return self.send(200, b'{"days": ["2026-12-01"], "latest": "private marker"}')
                ok = self.headers.get("Cookie") == f"__Host-reader={COOKIE}"
                return self.send(200, b'{"days": [], "latest": null}') if ok else self.send(401, b'{"error": "sign in"}')
            self.send(404)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/logout" and self.headers.get("Cookie") == f"__Host-reader={COOKIE}":
                behaviour["logout"] = True
                return self.send(204)
            if (
                self.path == "/api/login"
                and data.get("email") == "monitor@quickread.invalid"
                and data.get("password") == PASSWORD
            ):
                return self.send(200, headers=[("Set-Cookie", f"__Host-reader={COOKIE}; Max-Age=60; HttpOnly; Secure")])
            self.send(401, b'{"error": "Wrong password."}')

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def web(aws, monkeypatch):
    monkeypatch.delenv("WEB_SECRET_ID")
    monkeypatch.setenv("CANARY_SECRET_ID", "synthetics")
    boto3.client("secretsmanager").create_secret(
        Name="synthetics", SecretString=json.dumps({"password": PASSWORD, "email": "monitor@quickread.invalid"})
    )
    behaviour = {}
    server = serve(behaviour)
    monkeypatch.setenv("WEB_URL", f"http://127.0.0.1:{server.server_port}/")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")  # sandboxes and CI may set an HTTP proxy
    yield behaviour
    server.shutdown()


def test_journey_passes(web):
    assert canary.handler().startswith("signed in and listed digests in ")


def fails(match):
    with pytest.raises(canary.CanaryFail, match=match) as e:
        canary.handler()
    assert PASSWORD not in str(e.value) and COOKIE not in str(e.value)  # never in a Synthetics log or report


def test_wrong_password_fails_at_sign_in(web):
    boto3.client("secretsmanager").put_secret_value(SecretId="synthetics", SecretString=json.dumps({"password": "wrong"}))
    fails("^sign-in: HTTP 401$")


def test_broken_digest_list_fails_at_digests(web):
    web["digests_status"] = 500
    fails("^digests: HTTP 500$")


def test_nonempty_list_stops_the_monitor_and_signs_out(web):
    web["private"] = True
    fails("^digests: HTTP 200, expected an empty account$")
    assert web["logout"]


def test_unreachable_site_fails_at_page(web, monkeypatch):
    monkeypatch.setenv("WEB_URL", "http://127.0.0.1:9/")
    fails("^page: ")


def test_slow_journey_fails(web, monkeypatch):
    ticks = iter([0.0, canary.MAX_SECONDS + 1.5])
    monkeypatch.setattr(canary.time, "monotonic", lambda: next(ticks))
    fails(r"^journey took 11\.5 s \(limit 10 s\)$")
