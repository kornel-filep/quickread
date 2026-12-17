"""Private web view (Lambda Function URL): the built UI plus a JSON API, specs/004-web-ui-shadcn/contracts/web-api.md."""

import base64
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import time
from decimal import Decimal
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from quickread import (
    accounts,
    agents,
    audio,
    calibration,
    comparisons,
    digest as dg,
    feedback,
    learning,
    obs,
    readers,
    stories,
    topics as store,
)

SESSION_SECONDS = 7 * 86400
STATIC = Path(__file__).parent / "static"  # web/dist, copied in by scripts/build.sh
_secret = None
_files = None

# presigned MP3s (specs/007) and article pictures (specs/012) come from the audio bucket
BUCKET = audio.bucket_origin() if os.environ.get("AUDIO_BUCKET") else ""
MEDIA_SRC = f"media-src {BUCKET}; " if BUCKET else ""
SECURITY_HEADERS = {
    # 'unsafe-inline' styles: motion animates inline style attributes. No inline scripts; other origins: the audio bucket.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    f"img-src 'self' {BUCKET}; {MEDIA_SRC}connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
COOKIE = "Path=/; Secure; HttpOnly; SameSite=Strict"


def secret():
    global _secret
    if _secret is None:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["WEB_SECRET_ID"])["SecretString"]
        _secret = json.loads(raw)
    return _secret


def _sign(value):
    return hmac.new(secret()["cookie_key"].encode(), value.encode(), hashlib.sha256).hexdigest()


def new_session(now=None):
    value = f"{int(now or time.time()) + SESSION_SECONDS}.{secrets.token_hex(16)}"
    return f"{value}.{_sign(value)}"


def session_id(cookie, now=None):
    """The session id if the cookie is valid and unexpired, else None."""
    m = re.fullmatch(r"(\d+)\.([0-9a-f]{32})\.([0-9a-f]{64})", cookie or "")
    if not m or not hmac.compare_digest(_sign(f"{m[1]}.{m[2]}"), m[3]) or int(m[1]) < (now or time.time()):
        return None
    return m[2]


def _num(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(type(o).__name__)


def respond(status, data=None, cookies=None):
    resp = {"statusCode": status, "headers": {**SECURITY_HEADERS, "Cache-Control": "no-store"}, "body": ""}
    if data is not None:
        resp["headers"]["Content-Type"] = "application/json"
        resp["body"] = json.dumps(data, default=_num)
    if cookies:
        resp["cookies"] = cookies
    return resp


def static(path):
    """A built file by exact name, else index.html so the UI's own routes work when opened directly."""
    global _files
    if _files is None:  # fixed list: a request path is only ever a key into it, never joined onto the filesystem
        _files = {p.relative_to(STATIC).as_posix(): p for p in STATIC.rglob("*") if p.is_file()} if STATIC.is_dir() else {}
    name = path.lstrip("/")
    if name not in _files:
        name = "index.html"
    if name not in _files:
        return {"statusCode": 404, "headers": SECURITY_HEADERS, "body": "UI not built"}
    hashed = name.startswith("assets/")  # Vite puts a content hash in every assets/ file name
    return {
        "statusCode": 200,
        "body": base64.b64encode(_files[name].read_bytes()).decode(),
        "isBase64Encoded": True,
        "headers": {
            **SECURITY_HEADERS,
            "Content-Type": mimetypes.guess_type(name)[0] or "application/octet-stream",
            "Cache-Control": "public, max-age=31536000, immutable" if hashed else "no-store",
        },
    }


def signed(d):
    """The stored digest with short-lived URLs: audio_url when it has audio (specs/007-polly-audio-digest), and each
    item's stored picture key swapped for its URL (specs/012-article-pictures)."""
    if not d:
        return d
    stories.reader(d, dg.today())
    d = {**d, "items": [{**it, "image": audio.url(it["image"])} if it.get("image") else it for it in d.get("items", [])]}
    return {**d, "audio_url": audio.url(d["audio"])} if d.get("audio") else d


def api(method, path, data, sid, account):
    if path == "/api/digests" and method == "GET":
        days = dg.recent_days()
        latest = {"day": days[0], "digest": signed(dg.get(days[0])), **feedback.for_day(days[0])} if days else None
        preparing = account.get("first_day") == dg.today() and account["first_day"] not in days
        return respond(200, {"days": days, "latest": latest, **({"preparing": True} if preparing else {})})
    m = re.fullmatch(r"/api/digests/(\d{4}-\d{2}-\d{2})", path)
    if m and method == "GET":
        d = dg.get(m[1])
        if not d:
            return respond(404, {"error": "No digest for that day."})
        return respond(200, {"day": m[1], "digest": signed(d), **feedback.for_day(m[1])})
    if path in ("/api/learning", "/api/comparisons") and method in ("GET", "POST"):
        day = dg.today()
        try:
            if path == "/api/learning":
                return respond(200, learning.change(data, day) if method == "POST" else learning.view(day))
            if method == "POST":
                comparisons.judge(data, day)
                return respond(204)
            return respond(200, comparisons.queue(day))
        except ValueError as exc:
            return respond(400, {"error": str(exc)})
    if path == "/api/stories" and method == "POST":
        try:
            return respond(200, stories.action(data, dg.today()))
        except ValueError as e:
            return respond(400, {"error": str(e)})
    if path == "/api/following" and method == "GET":
        day = dg.today()
        lines = stories.history(day, store.list_topics(), archive=True)
        return respond(
            200,
            {"items": [{**line[-1], "expired": line[-1]["until"] <= day} for line in lines.values() if line[-1]["following"]]},
        )
    if path == "/api/feedback" and method == "POST":
        return rate(data, "web")
    if path == "/api/topics" and method == "GET":
        topics = [{k: t[k] for k in ("id", "name", "category", "kind", "weight", "keywords")} for t in store.list_topics()]
        history = [
            {"at": h["sk"][:19], "action": h["action"], "topic_id": h["topic_id"], "undone": bool(h.get("undone"))}
            for h in store.history()
        ]
        return respond(200, {"topics": topics, "history": history})
    if path == "/api/chat" and method == "POST":
        message = data.get("message")
        message = message.strip() if isinstance(message, str) else ""
        if not 1 <= len(message) <= 2000:
            return respond(400, {"error": "Message must be 1 to 2000 characters."})
        failure = None
        try:
            session = f"web-{sid}"
            answer = agents.invoke_runtime(agents.chat_request(message, session, account["ui"]), session)
            accounts.usage(dg.today(), chat=1, cost=obs.agent_usage("Chat", answer)["ChatCostUsd"])
            reply = answer.get("reply")
            failure = None if answer.get("reply") else "agent"
        except Exception as ex:  # noqa: BLE001 - provide a safe localized error
            failure = type(ex).__name__
        if failure:
            reply = "Az asszisztens most nem érhető el." if account["ui"] == "hu" else "Sorry, the assistant is unavailable."
            obs.emf({"ChatFailed": 1}, reason=failure)  # the reason only: never the message, cookie or password
        return respond(
            200, {"reply": reply, **({"proposal": answer["proposal"]} if not failure and answer.get("proposal") else {})}
        )
    return respond(404, {"error": "Not found."})


def rate(data, channel):
    """Save one rating (specs/007-digest-feedback/contracts/web-api.md)."""
    day, item, rating = data.get("day"), data.get("item"), data.get("rating")
    try:
        if channel == "web" and "rating" in data and rating is None and "reason" not in data:
            feedback.clear(day, item)
            return respond(204)
        story = feedback.record(day, item, rating, channel, data.get("reason"))
    except feedback.FeedbackError as e:
        return respond(e.status, {"error": str(e)})
    return respond(200, {"day": day, "item": item, "rating": rating, "title": story["title"]})


def json_body(event):
    """(the POST body as a dict, None) or (None, an error response). Also used by the QA app (specs/016-qa-dashboard)."""
    # JSON only: a cross-site form cannot send application/json without a CORS preflight (CSRF guard,
    # on top of SameSite=Strict).
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return None, respond(415, {"error": "Send JSON."})
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", "replace")
    try:
        data = json.loads(body or "{}")
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode()  # reject unpaired surrogates and non-finite numbers
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return None, respond(400, {"error": "Body must be a JSON object."})
    return data, None


def login(data):
    password = data.get("password")
    if isinstance(password, str) and hmac.compare_digest(password.encode(), secret()["password"].encode()):
        return respond(204, cookies=[f"session={new_session()}; Max-Age={SESSION_SECONDS}; {COOKIE}"])
    return respond(401, {"error": "Wrong password."})


def signed_in(result):
    data, token = result
    cookies = [f"__Host-reader={token}; Max-Age={SESSION_SECONDS}; {COOKIE}"] if token else None
    response = respond(200, data, cookies)
    if token:
        response["headers"]["X-QuickRead-Session"] = accounts.hashed("view:" + token)
    return response


def route(event):
    http = event["requestContext"]["http"]
    method = http["method"]
    path = event.get("rawPath", "/")
    if not path.startswith("/api/"):
        return static(path) if method == "GET" else respond(405, {"error": "Method not allowed."})
    if accounts.get("CONTROL", "migration").get("paused"):
        return respond(503, {"error": "Service unavailable."})
    post = method == "POST"
    data = {}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if post:
        if headers.get("sec-fetch-site", "same-origin") != "same-origin" or (
            "origin" in headers and headers["origin"] != os.getenv("WEB_URL", "").rstrip("/")
        ):
            return respond(403, {"error": "Invalid origin."})
        if len(event.get("body") or "") > 65536:
            return respond(413, {"error": "Request too large."})
        data, error = json_body(event)
        if error:
            return error
        if path in ("/api/login", "/api/register", "/api/mfa", "/api/forgot"):
            accounts.throttle("access:" + http.get("sourceIp", ""), 40)
            if path == "/api/forgot":
                return respond(200, accounts.forgot(data))
            if path == "/api/mfa":
                return signed_in(accounts.verify_factor(data))
            if path == "/api/register":
                return respond(200, accounts.register(data))
            return signed_in(accounts.login(data))
    cookies = dict(c.split("=", 1) for c in event.get("cookies", []) if "=" in c)
    token = cookies.get("__Host-reader", "")
    account, sid = accounts.authenticate(token)
    view = accounts.hashed("view:" + token)
    if headers.get("x-quickread-session", view) != view:
        raise accounts.Refused()
    if post and path in ("/api/logout", "/api/logout-all"):
        if path == "/api/logout-all":
            accounts.save(account, revoke=True)
        store.table().delete_item(Key={"pk": "SESSION", "sk": accounts.hashed(token)})
        return respond(204, cookies=[f"__Host-reader=; Max-Age=0; {COOKIE}"])
    if account.get("synthetic"):
        if path == "/api/digests" and method == "GET":
            with readers.scope(account["sk"]):
                if not dg.recent_days():
                    return respond(200, {"days": [], "latest": None})
        return respond(403, {"error": "Restricted account."})
    if path == "/api/me" and method == "GET":
        response = respond(200, accounts.public(account))
        response["headers"]["X-QuickRead-Session"] = view
        return response
    if path == "/api/settings" and post:
        return respond(200, accounts.public(accounts.save(account, **accounts.preferences(data))))
    if path == "/api/security" and post:
        return signed_in(accounts.security(account, data))
    if path == "/api/admin" and method in ("GET", "POST"):
        if not account["admin"] or not account["mfa"]:
            return respond(403, {"error": "Administrator required."})
        return respond(200, accounts.admin(data))
    with readers.scope(account["sk"]):
        if path == "/api/calibration" and method in ("GET", "POST"):
            try:
                return respond(200, calibration.handle(account, data if post else None))
            except store.TopicError:
                return respond(400, {"error": "Check the topic list."})
        if not account["ready"]:
            return respond(403, {"error": "Finish calibration."})
        if post and path == "/api/unsubscribe":
            if not feedback.valid(account["links"], "-", 0, "unsubscribe", data.get("sig")):
                return respond(403, {"error": "Invalid link."})
            return respond(200, accounts.public(accounts.save(account, mail=False)))
        if post and path == "/api/rate":
            args = (data.get("day"), data.get("item"), data.get("rating"))
            if not feedback.valid(account["links"], *args, data.get("sig")):
                return respond(403, {"error": "This rating link is not valid."})
            return rate(data, "email")
        if post and path == "/api/chat":
            accounts.throttle("chat:" + account["sk"], 30)
        return api(method, path, data, sid, account)


def handler(event, context=None):
    try:
        return route(event)
    except accounts.Refused as exc:
        return respond(exc.status, {"error": exc.message})
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code in ("NotAuthorizedException", "CodeMismatchException", "UserNotFoundException", "ExpiredCodeException"):
            return respond(401, {"error": "Sign-in failed."})
        if code in ("InvalidPasswordException", "InvalidParameterException", "PasswordHistoryPolicyViolationException"):
            return respond(400, {"error": "Check the account details or use another password."})
        if code in ("TooManyRequestsException", "LimitExceededException"):
            return respond(429, {"error": "Please try again later."})
        obs.emf({"AccountError": 1}, reason=code)
        return respond(503, {"error": "Service unavailable."})
