import time

import pytest

from quickread import digest as dg, topics as store, web

PASSWORD = "correct horse battery staple"


def req(method, path, body="", cookie=None):
    ev = {"requestContext": {"http": {"method": method}}, "rawPath": path, "body": body, "isBase64Encoded": False}
    if cookie:
        ev["cookies"] = [f"session={cookie}"]
    return web.handler(ev)


@pytest.fixture
def cookie(aws):
    resp = req("POST", "/login", f"password={PASSWORD.replace(' ', '+')}")
    assert resp["statusCode"] == 303
    set_cookie = resp["cookies"][0]
    assert all(flag in set_cookie for flag in ("HttpOnly", "Secure", "SameSite=Strict"))
    return set_cookie.split(";")[0].split("=", 1)[1]


@pytest.mark.parametrize("method,path", [("GET", "/"), ("GET", "/topics"), ("GET", "/digest/2026-11-26"), ("POST", "/chat"), ("POST", "/logout")])
def test_everything_needs_sign_in(aws, method, path):
    resp = req(method, path)
    assert resp["statusCode"] == 303 and resp["headers"]["Location"] == "/login"


def test_wrong_password(aws):
    resp = req("POST", "/login", "password=nope")
    assert resp["statusCode"] == 401 and "cookies" not in resp


def test_tampered_and_expired_cookies(cookie):
    exp, sid, sig = cookie.split(".")
    assert req("GET", "/", cookie=f"{int(exp) + 999}.{sid}.{sig}")["statusCode"] == 303
    assert req("GET", "/", cookie=f"{exp}.{'0' * 32}.{sig}")["statusCode"] == 303
    old = web.new_session(now=time.time() - web.SESSION_SECONDS - 10)
    assert req("GET", "/", cookie=old)["statusCode"] == 303
    assert req("GET", "/", cookie=cookie)["statusCode"] == 200


def test_pages_escape_stored_text(cookie):
    dg.store("2026-11-26", {"intro": "<script>x</script>", "fallback": False, "items": [
        {"title": "<img src=x>", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}]})
    store.add_topic("<b>Rust</b>", "Tech", "interest", ["rust"])
    home = req("GET", "/", cookie=cookie)
    assert "<script>x" not in home["body"] and "&lt;img src=x&gt;" in home["body"]
    assert "default-src 'none'" in home["headers"]["Content-Security-Policy"]
    topics = req("GET", "/topics", cookie=cookie)
    assert "&lt;b&gt;Rust&lt;/b&gt;" in topics["body"] and "add" in topics["body"]
    assert req("GET", "/digest/2026-11-26", cookie=cookie)["statusCode"] == 200
    assert req("GET", "/digest/2020-01-01", cookie=cookie)["statusCode"] == 404


def test_chat_uses_stable_session(cookie, monkeypatch):
    calls = []
    monkeypatch.setattr(web.agents, "invoke_runtime", lambda p, s: calls.append((p, s)) or {"reply": "Added <Rust>."})
    r1 = req("POST", "/chat", "message=more+on+rust", cookie=cookie)
    req("POST", "/chat", "message=thanks", cookie=cookie)
    assert "Added &lt;Rust&gt;." in r1["body"]
    assert calls[0][0] == {"agent": "topics", "message": "more on rust"}
    assert calls[0][1] == calls[1][1] and len(calls[0][1]) >= 33
    assert req("POST", "/chat", "message=", cookie=cookie)["statusCode"] == 400


def test_chat_runtime_failure_is_shown(cookie, monkeypatch):
    def boom(p, s):
        raise ConnectionError("x")
    monkeypatch.setattr(web.agents, "invoke_runtime", boom)
    assert "unavailable" in req("POST", "/chat", "message=hi", cookie=cookie)["body"]


def test_logout_clears_cookie(cookie):
    resp = req("POST", "/logout", cookie=cookie)
    assert resp["cookies"][0].startswith("session=;")
