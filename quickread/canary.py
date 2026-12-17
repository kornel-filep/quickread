"""CloudWatch Synthetics canary (specs/007-live-quality-evals/contracts/telemetry.md): the web view's sign-in journey.

Runs on the Synthetics Python runtime, packed alone as python/canary.py (scripts/build.sh), so it imports nothing from
quickread. Raising fails the run. Messages name the step and status only: never a body, header, password or cookie.
"""

import json
import os
import time
import urllib.error
import urllib.request

import boto3

MAX_SECONDS = 10  # a cold web function with the tracing layer takes a few seconds; 10 still catches a slowdown
TIMEOUT = 8


class CanaryFail(Exception):
    pass


def _call(step, url, method="GET", data=None, cookie=None):
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if cookie:
        headers["Cookie"] = cookie
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers=headers)  # noqa: S310 - our own https Function URL
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310 - same
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        raise CanaryFail(f"{step}: HTTP {e.code}") from None
    except OSError as e:
        raise CanaryFail(f"{step}: {type(e).__name__}") from None


def handler(event=None, context=None):
    base = os.environ["WEB_URL"].rstrip("/")
    started = time.monotonic()

    status, _, page = _call("page", base + "/")
    if status != 200 or b'id="root"' not in page:
        raise CanaryFail(f"page: HTTP {status}, app root missing" if status == 200 else f"page: HTTP {status}")

    secret = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["CANARY_SECRET_ID"])["SecretString"]
    status, headers, _ = _call("sign-in", base + "/api/login", "POST", json.loads(secret))
    session = next((c.split(";", 1)[0] for c in headers.get_all("Set-Cookie") or [] if c.startswith("__Host-reader=")), None)
    if status != 200 or not session:
        raise CanaryFail(f"sign-in: HTTP {status}" + ("" if session else ", no session cookie"))

    try:
        status, _, body = _call("digests", base + "/api/digests", cookie=session)
        try:
            ok = status == 200 and json.loads(body) == {"days": [], "latest": None}
        except ValueError:
            ok = False
        if not ok:
            raise CanaryFail(f"digests: HTTP {status}, expected an empty account")
    finally:
        _call("logout", base + "/api/logout", "POST", {}, session)
    seconds = time.monotonic() - started
    if seconds > MAX_SECONDS:
        raise CanaryFail(f"journey took {seconds:.1f} s (limit {MAX_SECONDS} s)")
    return f"signed in and listed digests in {seconds:.1f} s"
