import base64
import json

import pytest

from quickread import accounts, digest as dg, topics as store, web

PASSWORD = "correct horse battery staple"


def req(method, path, data=None, cookie=None, content_type="application/json", body=None):
    ev = {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "isBase64Encoded": False,
        "headers": {"content-type": content_type} if method == "POST" else {},
        "body": body if body is not None else (json.dumps(data) if data is not None else ""),
    }
    if cookie:
        ev["cookies"] = [f"__Host-reader={cookie}"]
    return web.handler(ev)


def body(resp):
    return json.loads(resp["body"])


@pytest.fixture
def cookie(aws):
    account = accounts.new("a" * 32, "reader@example.com", "Name", "en")
    account.update(links="k" * 32, ready=True)
    accounts.create(account)
    return accounts.session(account)


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/digests"),
        ("GET", "/api/digests/2026-11-26"),
        ("GET", "/api/topics"),
        ("POST", "/api/chat"),
        ("POST", "/api/feedback"),
        ("POST", "/api/logout"),
        ("GET", "/api/nope"),
    ],
)
def test_every_api_route_needs_sign_in(aws, method, path):
    resp = req(method, path, {})
    assert resp["statusCode"] == 401 and "cookies" not in resp


@pytest.mark.parametrize("password", ["nope", "", None, 123])
def test_wrong_password(aws, password):
    resp = req("POST", "/api/login", {"password": password})
    assert resp["statusCode"] == 401 and "cookies" not in resp


def test_posts_must_be_json_objects(aws):
    form = req("POST", "/api/login", body=f"password={PASSWORD}", content_type="application/x-www-form-urlencoded")
    assert form["statusCode"] == 415 and "cookies" not in form
    assert req("POST", "/api/login", body="not json")["statusCode"] == 400
    assert req("POST", "/api/login", body="[1]")["statusCode"] == 400


def test_tampered_and_expired_cookies(cookie, monkeypatch):
    assert req("GET", "/api/digests", cookie="b" * 64)["statusCode"] == 401
    assert req("GET", "/api/digests", cookie=f"9999999999.{'a' * 32}.{'b' * 64}")["statusCode"] == 401
    assert req("GET", "/api/digests", cookie=cookie)["statusCode"] == 200
    monkeypatch.setattr(accounts, "now", lambda: 9999999999)
    assert req("GET", "/api/digests", cookie=cookie)["statusCode"] == 401


def test_digests(cookie):
    assert body(req("GET", "/api/digests", cookie=cookie)) == {"days": [], "latest": None}
    item = {"title": "<img src=x>", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}
    dg.store("2026-11-25", {"intro": "older", "fallback": False, "items": [item]})
    dg.store("2026-11-26", {"intro": "newest", "fallback": False, "items": [item]})
    resp = req("GET", "/api/digests", cookie=cookie)
    data = body(resp)
    assert data["days"] == ["2026-11-26", "2026-11-25"]
    assert data["latest"]["day"] == "2026-11-26" and data["latest"]["digest"]["items"][0]["title"] == "<img src=x>"
    assert resp["headers"]["Cache-Control"] == "no-store" and resp["headers"]["Content-Type"] == "application/json"
    assert body(req("GET", "/api/digests/2026-11-25", cookie=cookie))["digest"]["intro"] == "older"
    assert req("GET", "/api/digests/2020-01-01", cookie=cookie)["statusCode"] == 404


def test_digest_with_audio_gets_a_presigned_url(cookie, monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    item = {"title": "t", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}
    dg.store("2026-11-25", {"intro": "no audio", "fallback": False, "items": [item]})
    dg.store(
        "2026-11-26",
        {
            "intro": "audio",
            "fallback": False,
            "items": [item],
            "audio": "audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3",
        },
    )
    latest = body(req("GET", "/api/digests", cookie=cookie))["latest"]["digest"]
    assert latest["audio_url"].startswith(
        "https://qr-audio.s3.eu-central-1.amazonaws.com/audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3?"
    )
    assert "audio_url" in body(req("GET", "/api/digests/2026-11-26", cookie=cookie))["digest"]
    assert "audio_url" not in body(req("GET", "/api/digests/2026-11-25", cookie=cookie))["digest"]


def test_stored_pictures_become_presigned_urls(cookie, monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    items = [{"title": "t", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "image": "images/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/0.jpg"},
             {"title": "u", "url": "https://a.example/2", "source": "s", "summary": "ok", "reason": "r"}]  # fmt: skip
    dg.store("2026-11-26", {"intro": "pictures", "fallback": False, "items": items})
    got = body(req("GET", "/api/digests/2026-11-26", cookie=cookie))["digest"]["items"]
    assert got[0]["image"].startswith(
        "https://qr-audio.s3.eu-central-1.amazonaws.com/images/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/0.jpg?"
    )
    assert "X-Amz-Signature=" in got[0]["image"] and "image" not in got[1]


def test_csp_allows_media_only_from_the_audio_bucket(monkeypatch):
    import importlib

    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    csp = importlib.reload(web).SECURITY_HEADERS["Content-Security-Policy"]
    monkeypatch.delenv("AUDIO_BUCKET")
    assert "media-src https://qr-audio.s3.eu-central-1.amazonaws.com;" in csp
    assert "img-src 'self' https://qr-audio.s3.eu-central-1.amazonaws.com;" in csp  # article pictures (specs/012)
    without = importlib.reload(web).SECURITY_HEADERS["Content-Security-Policy"]
    assert "media-src" not in without and "img-src 'self' ;" in without


def test_topics_and_history(cookie):
    store.add_topic("Rust", "Tech", "interest", ["rust"], weight=3)
    store.add_topic("Crypto", "Finance", "not_interested", ["bitcoin"])
    data = body(req("GET", "/api/topics", cookie=cookie))
    rust = next(t for t in data["topics"] if t["name"] == "Rust")
    assert rust == {"id": "rust", "name": "Rust", "category": "Tech", "kind": "interest", "weight": 3, "keywords": ["rust"]}
    assert [h["action"] for h in data["history"]] == ["add", "add"]
    assert set(data["history"][0]) == {"at", "action", "topic_id", "undone"}


def test_chat_uses_stable_session(cookie, monkeypatch):
    calls = []
    monkeypatch.setattr(web.agents, "invoke_runtime", lambda p, s: calls.append((p, s)) or {"reply": "Added <Rust>."})
    r1 = req("POST", "/api/chat", {"message": " more on rust "}, cookie=cookie)
    req("POST", "/api/chat", {"message": "thanks"}, cookie=cookie)
    assert body(r1) == {"reply": "Added <Rust>."}
    assert calls[0][0]["message"] == "more on rust" and calls[0][0]["agent"] == "topics"
    assert calls[0][0]["grant"] != calls[1][0]["grant"]
    assert calls[0][1] == calls[1][1] and len(calls[0][1]) >= 33
    for bad in ["", "   ", "x" * 2001, None, 5]:
        assert req("POST", "/api/chat", {"message": bad}, cookie=cookie)["statusCode"] == 400
    assert len(calls) == 2


def test_chat_runtime_failure_is_a_reply(cookie, monkeypatch):
    def boom(p, s):
        raise ConnectionError("x")

    monkeypatch.setattr(web.agents, "invoke_runtime", boom)
    assert "unavailable" in body(req("POST", "/api/chat", {"message": "hi"}, cookie=cookie))["reply"]
    monkeypatch.setattr(web.agents, "invoke_runtime", lambda p, s: {"error": "boom"})
    assert body(req("POST", "/api/chat", {"message": "hi"}, cookie=cookie))["reply"] == "Sorry, the assistant is unavailable."


def test_logout_clears_cookie(cookie):
    resp = req("POST", "/api/logout", {}, cookie=cookie)
    assert resp["statusCode"] == 204 and resp["cookies"][0].startswith("__Host-reader=; Max-Age=0")


@pytest.fixture
def built(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>QuickRead</title>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("nope")
    monkeypatch.setattr(web, "STATIC", tmp_path)
    monkeypatch.setattr(web, "_files", None)


def text(resp):
    assert resp["isBase64Encoded"]
    return base64.b64decode(resp["body"]).decode()


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/login",
        "/topics",
        "/chat",
        "/digest/2026-11-26",
        "/no/such/page",
        "/../secret.txt",
        "/assets/../../secret.txt",
        "/%2e%2e/secret.txt",
    ],
)
def test_ui_routes_and_unknown_paths_get_index(built, path):
    resp = req("GET", path)
    assert resp["statusCode"] == 200 and "<title>QuickRead" in text(resp)
    assert resp["headers"]["Cache-Control"] == "no-store"
    assert resp["headers"]["Content-Type"] == "text/html"
    assert "script-src 'self'" in resp["headers"]["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in resp["headers"]["Content-Security-Policy"]


def test_hashed_assets_are_cached(built):
    resp = req("GET", "/assets/index-abc123.js")
    assert text(resp) == "console.log(1)"
    assert "javascript" in resp["headers"]["Content-Type"]
    assert "immutable" in resp["headers"]["Cache-Control"]


def test_non_get_outside_api_is_refused(built):
    assert req("POST", "/login", body="password=x", content_type="application/x-www-form-urlencoded")["statusCode"] == 405


def emf_lines(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]


def test_failed_chat_emits_a_metric_without_secrets(cookie, monkeypatch, capsys):
    monkeypatch.setattr(web.agents, "invoke_runtime", lambda p, s: {"reply": "Done."})
    req("POST", "/api/chat", {"message": "hi"}, cookie=cookie)
    assert emf_lines(capsys) == []  # a good chat is not a failure

    def boom(p, s):
        raise ConnectionError("x")

    monkeypatch.setattr(web.agents, "invoke_runtime", boom)
    req("POST", "/api/chat", {"message": "my secret message"}, cookie=cookie)
    monkeypatch.setattr(web.agents, "invoke_runtime", lambda p, s: {"error": "boom"})
    req("POST", "/api/chat", {"message": "hi"}, cookie=cookie)
    lines = emf_lines(capsys)
    assert [(m["ChatFailed"], m["reason"]) for m in lines] == [(1, "ConnectionError"), (1, "agent")]
    raw = json.dumps(lines)
    assert PASSWORD not in raw and cookie not in raw and "secret message" not in raw


def test_rating_from_email_link_needs_session_and_valid_signature(cookie, capsys):
    from quickread import feedback

    item = {"title": "Story", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}
    dg.store("2026-11-26", {"intro": "i", "fallback": False, "items": [item]})
    good = {"day": "2026-11-26", "item": 0, "rating": "up", "sig": feedback.sig("k" * 32, "2026-11-26", 0, "up")}
    for bad in [
        {**good, "rating": "down"},
        {**good, "item": 1},
        {**good, "sig": "0" * 32},
        {k: good[k] for k in ("day", "item", "rating")},
    ]:
        resp = req("POST", "/api/rate", bad, cookie)
        assert resp["statusCode"] == 403 and body(resp)["error"] == "This rating link is not valid."
    assert feedback.for_day("2026-11-26")["feedback"] == {}
    assert req("POST", "/api/rate", good)["statusCode"] == 401
    resp = req("POST", "/api/rate", good, cookie)
    assert resp["statusCode"] == 200 and body(resp) == {"day": "2026-11-26", "item": 0, "rating": "up", "title": "Story"}
    assert feedback.for_day("2026-11-26")["feedback"] == {"0": "up"}
    other = {"day": "2026-11-20", "item": 0, "rating": "up", "sig": feedback.sig("k" * 32, "2026-11-20", 0, "up")}
    assert req("POST", "/api/rate", other, cookie)["statusCode"] == 404
    assert req("POST", "/api/rate", good, content_type="text/plain")["statusCode"] == 415
    assert "k" * 32 not in capsys.readouterr().out


def test_rating_in_web_view(cookie):
    item = {"title": "Story", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}
    dg.store("2026-11-26", {"intro": "i", "fallback": False, "items": [item, item]})
    assert req("POST", "/api/feedback", {"day": "2026-11-26", "item": 1, "rating": "down"})["statusCode"] == 401
    resp = req("POST", "/api/feedback", {"day": "2026-11-26", "item": 1, "rating": "down"}, cookie=cookie)
    assert resp["statusCode"] == 200 and body(resp)["rating"] == "down"
    assert req("POST", "/api/feedback", {"day": "2026-11-26", "item": 1, "rating": "x"}, cookie=cookie)["statusCode"] == 400
    assert req("POST", "/api/feedback", {"day": "2026-11-26", "item": 5, "rating": "up"}, cookie=cookie)["statusCode"] == 404
    assert body(req("GET", "/api/digests", cookie=cookie))["latest"]["feedback"] == {"1": "down"}
    assert body(req("GET", "/api/digests/2026-11-26", cookie=cookie))["feedback"] == {"1": "down"}


def test_opening_a_rating_link_only_serves_the_page(aws, built):
    """A mail scanner that fetches the link without running scripts saves nothing (FR-003)."""
    from quickread import feedback

    item = {"title": "Story", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "t"}
    dg.store("2026-11-26", {"intro": "i", "fallback": False, "items": [item]})
    resp = req("GET", f"/rate/2026-11-26/0/up/{feedback.sig('k' * 32, '2026-11-26', 0, 'up')}")
    assert resp["statusCode"] == 200 and "<title>QuickRead" in text(resp)
    assert feedback.for_day("2026-11-26")["feedback"] == {}


def test_follow_and_detach_preserve_digest(cookie):
    day = "2026-11-25"
    item = {"title": "Rust preview", "url": "https://eval.example/a", "summary": "Preview", "source": "Rust"}
    dg.store(day, {"items": [item]})
    dg.store("2026-11-26", {"items": [{**item, "title": "Rust ships", "story": day + "#0", "change": "Released"}]})

    def action(name, when=day):
        return req("POST", "/api/stories", {"action": name, "day": when, "item": 0}, cookie)

    assert action("follow")["statusCode"] == 200

    def following():
        return body(req("GET", "/api/following", cookie=cookie))["items"]

    assert following()[0]["title"] == "Rust ships"
    assert action("detach", "2026-11-26")["statusCode"] == 200
    assert following()[0]["title"] == "Rust preview"
    assert dg.get("2026-11-26")["items"][0]["title"] == "Rust ships"
    assert action("unfollow")["statusCode"] == 200
    assert following() == []


def test_expiry_renewal_pause_and_invalid_actions(cookie):
    from quickread import stories

    day = "2026-01-01"
    dg.store(day, {"items": [{"title": "Atlas", "url": "https://eval.example/1"}]})
    item = {"day": day, "item": 0, "action": "follow"}
    assert stories.action(item, day)["until"] == "2026-04-01"
    assert stories.reader(dg.get(day), "2026-04-01")["items"][0]["expired"]
    assert stories.action({**item, "action": "renew"}, "2026-04-02")["until"] == "2026-07-01"
    store.add_topic("Atlas", "Tech", "not_interested", ["atlas"], 1)
    assert body(req("GET", "/api/following", cookie=cookie))["items"][0]["paused"] == "Atlas"
    for extra in ({"item": True}, {"item": 1}, {"action": "detach"}, {"action": "merge"}):
        assert req("POST", "/api/stories", {**item, **extra}, cookie)["statusCode"] == 400


def test_renewed_history_survives_unfollow(cookie):
    from quickread import stories

    day = "2026-01-01"
    item = {"title": "Atlas", "url": "https://eval.example/1"}
    dg.store(day, {"items": [item]})
    action = {"day": day, "item": 0, "action": "follow"}
    stories.action(action, day)
    stories.action({**action, "action": "renew"}, "2026-04-02")
    dg.store("2026-05-01", {"items": [{**item, "story": day + "#0", "title": "Atlas in Rome"}]})
    store.add_topic("Rome", "Tech", "not_interested", ["rome"], 1)
    assert body(req("GET", "/api/following", cookie=cookie))["items"][0]["paused"] == "Rome"
    stories.action({**action, "action": "unfollow"}, "2026-05-02")
    d = body(req("GET", "/api/digests/2026-05-01", cookie=cookie))["digest"]
    assert d["items"][0]["earlier"][0]["day"] == day


def test_reader_can_explain_and_clear_one_rating(cookie):
    from quickread import feedback

    day = "2026-11-26"
    item = {"title": "Story", "url": "https://a.example/1", "summary": "ok", "reason": "digest explanation"}
    dg.store(day, {"intro": "i", "items": [item, {**item, "url": "https://a.example/2"}]})
    vote = {"day": day, "item": 1, "rating": "down"}
    assert req("POST", "/api/feedback", {**vote, "reason": "too_shallow"}, cookie)["statusCode"] == 200
    assert body(req("GET", "/api/digests", cookie=cookie))["latest"]["reasons"] == {"1": "too_shallow"}
    assert req("POST", "/api/feedback", {**vote, "reason": "practical"}, cookie)["statusCode"] == 400
    signed = {**vote, "sig": feedback.sig("k" * 32, day, 1, "down")}
    assert req("POST", "/api/rate", signed, cookie)["statusCode"] == 200
    assert body(req("GET", f"/api/digests/{day}", cookie=cookie))["reasons"] == {"1": "too_shallow"}
    assert req("POST", "/api/feedback", {"day": day, "item": 1}, cookie)["statusCode"] == 400
    assert req("POST", "/api/feedback", {**vote, "rating": None}, cookie)["statusCode"] == 204
    latest = body(req("GET", "/api/digests", cookie=cookie))["latest"]
    assert latest["feedback"] == latest["reasons"] == {}


def test_learning_controls_require_owner_and_valid_commands(cookie):
    assert req("GET", "/api/learning")["statusCode"] == 401
    assert req("POST", "/api/learning", {"action": "resetAll"})["statusCode"] == 401
    assert body(req("GET", "/api/learning", cookie=cookie))["mode"] == "shadow"
    assert req("POST", "/api/learning", {"action": "mode", "mode": "unknown"}, cookie)["statusCode"] == 400
    assert body(req("POST", "/api/learning", {"action": "pause", "paused": True}, cookie))["paused"]
    assert req("POST", "/api/learning", {"action": "accept", "key": "made up", "percent": 99}, cookie)["statusCode"] == 400
    assert req("POST", "/api/learning", {"action": "mode", "mode": "personalized", "revision": 0}, cookie)["statusCode"] == 400
    assert body(req("GET", "/api/comparisons", cookie=cookie)) == []
