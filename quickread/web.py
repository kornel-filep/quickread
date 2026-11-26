"""Private web view (Lambda Function URL), contracts/web.md."""

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from urllib.parse import parse_qs

import boto3

from quickread import agents, digest as dg, topics as store

SESSION_SECONDS = 7 * 86400
_secret = None
e = html.escape

CSS = ("body{font-family:system-ui,sans-serif;max-width:720px;margin:24px auto;padding:0 16px;line-height:1.45}"
       "nav a{margin-right:12px}li{margin-bottom:12px}.muted{color:#666}textarea{width:100%}"
       ".reply{white-space:pre-wrap;background:#f4f4f4;padding:12px;border-radius:6px}")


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


def page(title, body, status=200, cookies=None):
    doc = (f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>{e(title)}</title><style>{CSS}</style></head><body>{body}</body></html>")
    resp = {"statusCode": status, "body": doc, "headers": {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }}
    if cookies:
        resp["cookies"] = cookies
    return resp


def redirect(location, cookies=None):
    resp = {"statusCode": 303, "headers": {"Location": location, "Cache-Control": "no-store"}, "body": ""}
    if cookies:
        resp["cookies"] = cookies
    return resp


NAV = ("<nav><a href='/'>Digest</a><a href='/topics'>Topics</a>"
       "<form method=post action='/logout' style='display:inline'><button>Sign out</button></form></nav>")
CHAT_FORM = ("<h3>Talk to your topics assistant</h3><form method=post action='/chat'>"
             "<textarea name=message rows=3 maxlength=2000 required placeholder='e.g. more on Rust, no more crypto'></textarea>"
             "<button>Send</button></form>")


def login_page(error=""):
    msg = f"<p style='color:#b00'>{e(error)}</p>" if error else ""
    return page("Sign in", f"<h2>QuickRead</h2>{msg}<form method=post action='/login'>"
                           "<label>Password <input type=password name=password required autofocus></label> <button>Sign in</button></form>",
                status=401 if error else 200)


def digest_html(day, d):
    if not d:
        return "<p>No digest yet.</p>"
    items = "".join(
        f"<li><a href='{e(i['url'])}'>{e(i['title'])}</a> <span class=muted>{e(i.get('source', ''))}</span>"
        f"<br>{e(i['summary'])}<br><em class=muted>{e(i['reason'])}</em></li>" for i in d.get("items", []))
    return f"<h2>{e(day)}</h2><p>{e(d.get('intro', ''))}</p><ol>{items}</ol>"


def home():
    days = dg.recent_days()
    latest = digest_html(days[0], dg.get(days[0])) if days else "<p>No digest yet. Add topics below; the first one arrives tomorrow morning.</p>"
    past = "".join(f"<a href='/digest/{e(d)}'>{e(d)}</a> " for d in days[1:])
    return page("QuickRead", f"{NAV}{latest}<h3>Earlier</h3><p>{past or 'None yet.'}</p>{CHAT_FORM}")


def topics_page():
    by_cat = {}
    for t in store.list_topics():
        by_cat.setdefault(t["category"], []).append(t)
    cats = "".join(
        f"<h3>{e(c)}</h3><ul>" + "".join(
            f"<li><strong>{e(t['name'])}</strong> {'(not interested)' if t['kind'] == 'not_interested' else f'weight {t['weight']}'}"
            f"<br><span class=muted>{e(', '.join(t['keywords']))}</span></li>" for t in ts) + "</ul>"
        for c, ts in by_cat.items())
    hist = "".join(f"<li class=muted>{e(h['sk'][:19])} {e(h['action'])} {e(h['topic_id'])}{' (undone)' if h.get('undone') else ''}</li>"
                   for h in store.history())
    return page("Topics", f"{NAV}<h2>Topics</h2>{cats or '<p>No topics yet.</p>'}<h3>Recent changes</h3><ul>{hist}</ul>{CHAT_FORM}")


def handler(event, context=None):
    method = event["requestContext"]["http"]["method"]
    path = event.get("rawPath", "/")
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", "replace")
    form = {k: v[0] for k, v in parse_qs(body).items()} if method == "POST" else {}
    cookies = dict(c.split("=", 1) for c in event.get("cookies", []) if "=" in c)

    if path == "/login":
        if method == "POST":
            if hmac.compare_digest(form.get("password", "").encode(), secret()["password"].encode()):
                return redirect("/", [f"session={new_session()}; Max-Age={SESSION_SECONDS}; Path=/; Secure; HttpOnly; SameSite=Strict"])
            return login_page("Wrong password.")
        return login_page()

    sid = session_id(cookies.get("session"))
    if not sid:
        return redirect("/login")
    if path == "/logout" and method == "POST":
        return redirect("/login", ["session=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict"])
    if path == "/" and method == "GET":
        return home()
    if path == "/topics" and method == "GET":
        return topics_page()
    m = re.fullmatch(r"/digest/(\d{4}-\d{2}-\d{2})", path)
    if m and method == "GET":
        d = dg.get(m[1])
        return page(m[1], NAV + digest_html(m[1], d)) if d else page("Not found", NAV + "<p>No digest for that day.</p>", 404)
    if path == "/chat" and method == "POST":
        message = form.get("message", "").strip()
        if not 1 <= len(message) <= 2000:
            return page("Chat", NAV + "<p>Message must be 1 to 2000 characters.</p>" + CHAT_FORM, 400)
        try:
            answer = agents.invoke_runtime({"agent": "topics", "message": message}, f"web-{sid}")
            reply = answer.get("reply") or f"Sorry, that failed: {answer.get('error', 'no reply')}"
        except Exception as ex:  # noqa: BLE001 - show the owner a short reason instead of a 500
            reply = f"Sorry, the assistant is unavailable: {type(ex).__name__}"
        return page("Chat", f"{NAV}<p><strong>You:</strong> {e(message)}</p><div class=reply>{e(reply)}</div>"
                            f"<p><a href='/topics'>See topics</a></p>{CHAT_FORM}")
    return page("Not found", NAV + "<p>Not found.</p>", 404)
