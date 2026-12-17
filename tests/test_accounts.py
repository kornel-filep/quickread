"""Through the app API, with real DynamoDB transactions in moto and a Cognito contract double."""

import json

import pytest
from conftest import ALICE, OWNER, PASSWORD

from quickread import accounts, web


def request(path, data=None, session=None, **headers):
    event = {
        "requestContext": {"http": {"method": "POST" if data is not None else "GET", "sourceIp": "192.0.2.1"}},
        "rawPath": "/api/" + path,
        "headers": {"content-type": "application/json", **headers},
        "body": json.dumps(data) if data is not None else "",
    }
    if session:
        event["cookies"] = [session]
    return web.handler(event)


def body(response):
    return json.loads(response["body"])


def cookie(response):
    assert response["statusCode"] in (200, 204), response
    return response["cookies"][0].split(";")[0]


def login(email="alice@example.com", **fields):
    return request("login", {"email": email, "password": PASSWORD, **fields})


def test_login_is_reader_specific_and_revocable(pool):
    assert request("login", {"password": "correct horse battery staple"})["statusCode"] == 401
    assert login("nobody@example.com")["statusCode"] == login(password="wrong")["statusCode"] == 401
    assert (
        request("login", {"email": "alice@example.com", "password": PASSWORD}, origin="https://evil.example")["statusCode"] == 403
    )
    signed_in = login("ALICE@example.com")
    assert all(
        f in signed_in["cookies"][0]
        for f in ("__Host-reader=", "HttpOnly", "Secure", "SameSite=Strict", "Path=/", "Max-Age=604800")
    )
    a = cookie(signed_in)
    other = cookie(login())
    assert body(request("me", session=a))["name"] == "Name"
    assert request("admin", session=a)["statusCode"] == 403
    assert request("logout", {}, a)["statusCode"] == 204
    assert request("me", session=a)["statusCode"] == 401
    assert request("me", session=other)["statusCode"] == 200
    assert request("logout-all", {}, other)["statusCode"] == 204
    assert request("me", session=other)["statusCode"] == 401
    owner = login("owner@example.com")
    assert "cookies" not in owner and body(owner)["step"] == "mfa"
    assert login("owner@example.com", otp="654321")["statusCode"] == 401
    signed = cookie(login("owner@example.com", otp="123456"))
    assert body(request("me", session=signed))["admin"]


@pytest.fixture
def admin(pool):
    return cookie(login("owner@example.com", otp="123456"))


def open_registration():
    accounts.table().put_item(
        Item={
            "pk": "CONTROL",
            "sk": "migration",
            "owner": OWNER,
            "verified": True,
            "admission": True,
            "table_id": accounts.table_id(),
        }
    )


def invite(admin):
    return body(request("admin", {"action": "invite"}, admin))["code"]


def last_code():
    from conftest import sent_emails

    return sent_emails()[-1].body.strip().split()[-1]


def test_invitation_belongs_to_no_email_and_is_consumed_only_on_verification(admin, pool):
    from conftest import sent_emails

    assert request("admin", {"action": "invite"}, admin)["statusCode"] == 403
    open_registration()
    assert request("admin", {"action": "invite"}, cookie(login()))["statusCode"] == 403
    code = invite(admin)
    listing = request("admin", session=admin)["body"]
    assert code not in listing and "pending" in listing and "links" not in listing
    data = {"email": "friend@example.com", "code": code, "ui": "hu"}
    request("register", {**data, "code": "incorrect"})
    assert not sent_emails()
    assert request("register", data)["statusCode"] == 200
    verify = {**data, "proof": last_code(), "name": "Éva", "password": PASSWORD, "admin": True}
    assert request("register", {**verify, "email": "other@example.com"})["statusCode"] == 400
    assert "pending" in request("admin", session=admin)["body"]
    assert request("register", data)["statusCode"] == 200
    verify["proof"] = last_code()
    result = request("register", verify)
    assert result["statusCode"] == 200
    me = body(request("me", session=cookie(login(data["email"]))))
    assert me["name"] == "Éva" and me["ui"] == "hu" and me["mail"]
    assert not any(me[k] for k in ("admin", "ready", "consent", "podcast", "mfa"))
    assert "redeemed" in request("admin", session=admin)["body"]
    assert request("register", verify)["statusCode"] == 400
    assert len(pool.passwords) == 3


def test_revoked_and_expired_invites_cannot_be_redeemed_after_email_is_sent(admin, monkeypatch):
    open_registration()
    for flag in ("revoked", "expired"):
        data = {"email": "other@example.com", "code": invite(admin)}
        request("register", data)
        proof = last_code()
        key = accounts.hashed(data["code"])
        if flag == "revoked":
            assert request("admin", {"action": "revoke", "id": key}, admin)["statusCode"] == 200
        else:
            now = accounts.now()
            monkeypatch.setattr(accounts, "now", lambda now=now: now + 7 * 86400)
        assert request("register", {**data, "proof": proof, "name": "Other", "password": PASSWORD})["statusCode"] == 400
        assert accounts.invite_state(accounts.get("INVITE", key)) == flag


def test_registration_race_keeps_one_winner(admin, pool, monkeypatch):
    # Both users start before either email is verified. Complete the other request at the Cognito boundary.
    open_registration()
    code = invite(admin)
    attempts = []
    for name in ("One", "Two"):
        data = {"email": name.lower() + "@example.com", "code": code}
        request("register", data)
        attempts.append({**data, "name": name, "proof": last_code(), "password": PASSWORD})
    outcomes = []

    first = True

    def interleave(**kwargs):
        nonlocal first
        if first:
            first = False
            outcomes.append(request("register", attempts[1])["statusCode"])
        return pool.__getattr__("admin_set_user_password")(**kwargs)

    monkeypatch.setattr(pool, "admin_set_user_password", interleave)
    assert request("register", attempts[0])["statusCode"] == 409
    assert outcomes == [200]
    assert login("one@example.com")["statusCode"] == 401
    assert login("two@example.com")["statusCode"] == 200


def test_mfa_enrollment_recovery_and_mandatory_owner_authenticator(pool):
    pool.mfa.clear()
    accounts.save(accounts.get("ACCOUNT", OWNER), mfa=False)
    initial = login("owner@example.com")
    assert "cookies" not in initial and body(initial)["step"] == "enroll"
    setup = body(initial)
    assert setup["secret"] == "BASE32SETUP"
    assert request("mfa", {"flow": setup["flow"], "otp": "123456"})["statusCode"] == 401
    setup = body(login("owner@example.com"))
    done = request("mfa", {"flow": setup["flow"], "otp": "888888"})
    owner = cookie(done)
    recovery = body(done)["codes"][0]
    assert recovery not in str(accounts.get("ACCOUNT", OWNER))
    assert request("mfa", {"flow": setup["flow"], "otp": "888888"})["statusCode"] == 401
    assert request("security", {"action": "disable-mfa", "password": PASSWORD, "otp": "123456"}, owner)["statusCode"] == 403
    assert login("owner@example.com", recovery="invalid")["statusCode"] == 401
    recovering = login("owner@example.com", recovery=recovery)
    assert "cookies" not in recovering and body(recovering)["step"] == "enroll"
    assert request("me", session=owner)["statusCode"] == 401
    assert login("owner@example.com", recovery=recovery)["statusCode"] == 401
    assert body(login("owner@example.com")) == {"step": "recovery"}
    done = request("mfa", {"flow": body(recovering)["flow"], "otp": "888888"})
    assert body(request("me", session=cookie(done)))["mfa"]
    assert login("owner@example.com", recovery=recovery)["statusCode"] == 401


def test_email_change_recovery_and_suspension(pool, admin):
    reader = cookie(login())
    selection = {"email": "new@example.com", "action": "email", "password": PASSWORD}
    assert request("security", selection, reader)["statusCode"] == 200
    assert login(selection["email"])["statusCode"] == 401
    updated = request("security", {**selection, "proof": last_code()}, reader)
    active = cookie(updated)
    assert request("me", session=reader)["statusCode"] == 401
    assert login()["statusCode"] == 401
    assert accounts.by_email(selection["email"])["sk"] == ALICE
    assert request("forgot", {"email": "nobody@example.com"})["body"] == request("forgot", {"email": selection["email"]})["body"]
    change = {"email": selection["email"], "proof": last_code(), "newPassword": PASSWORD + " now"}
    assert request("forgot", change)["statusCode"] == 200
    assert request("forgot", change)["statusCode"] == 400
    assert request("me", session=active)["statusCode"] == 401
    assert login(selection["email"])["statusCode"] == 401
    signed = cookie(login(selection["email"], password=change["newPassword"]))
    assert request("admin", {"action": "disable", "id": OWNER}, admin)["statusCode"] == 403
    assert request("admin", {"action": "disable", "id": ALICE}, admin)["statusCode"] == 200
    assert request("me", session=signed)["statusCode"] == 401
    assert login(selection["email"], password=change["newPassword"])["statusCode"] == 401
    assert request("admin", {"action": "enable", "id": ALICE}, admin)["statusCode"] == 200
    assert request("me", session=signed)["statusCode"] == 401
    assert cookie(login(selection["email"], password=change["newPassword"]))


def test_settings_are_typed_and_delete_requires_fresh_authentication(admin):
    reader = cookie(login())
    updates = {"name": "Ági", "sources": "both", "language": "hu", "ui": "en", "mail": False, "podcast": True}
    assert request("settings", {"admin": True}, reader)["statusCode"] == 400
    for bad in [{"mail": 1}, {"sources": ["hu"]}, {"ui": "it"}, {"language": "both"}, {"name": "\t"}]:
        assert request("settings", bad, reader)["statusCode"] == 400
    assert request("settings", updates, reader)["statusCode"] == 200
    me = body(request("me", session=reader))
    assert all(me[key] == value for key, value in updates.items())
    assert request("security", {"action": "delete", "password": "wrong"}, reader)["statusCode"] == 401
    assert request("security", {"action": "delete", "password": PASSWORD, "otp": "123456"}, admin)["statusCode"] == 403
    assert request("security", {"action": "delete", "password": PASSWORD}, reader)["statusCode"] == 200
    assert request("me", session=reader)["statusCode"] == 401
    assert login()["statusCode"] == 401
    assert accounts.get("ACCOUNT", ALICE)["status"] == "deleting"


def test_synthetic_check_is_read_only_and_pause_stops_sign_in(pool):
    accounts.save(accounts.get("ACCOUNT", ALICE), synthetic=True)
    s = cookie(login())
    assert body(request("digests", session=s)) == {"days": [], "latest": None}
    assert request("topics", session=s)["statusCode"] == 403
    assert request("security", {"password": PASSWORD, "action": "delete"}, s)["statusCode"] == 403
    assert request("logout", {}, s)["statusCode"] == 204
    accounts.table().put_item(Item={"pk": "CONTROL", "sk": "migration", "paused": True})
    assert login()["statusCode"] == 503


def test_stale_tab_cannot_act_under_a_different_cookie(pool, admin):
    reader = login()
    view = reader["headers"]["X-QuickRead-Session"]
    assert request("me", session=cookie(reader))["headers"]["X-QuickRead-Session"] == view
    assert request("topics", session=admin, **{"x-quickread-session": view})["statusCode"] == 401
    assert request("settings", {"name": "Other"}, admin, **{"x-quickread-session": view})["statusCode"] == 401
    assert accounts.get("ACCOUNT", OWNER)["name"] == "Name"


def test_passphrases_survive_cognito_constraints_without_collisions(pool):
    import unicodedata

    active = cookie(login())
    weak = ["passwordpassword", "quickread123456789", "12345678901234567890", "x" * 100, "alice@example.com"]
    for password in weak:
        response = request("security", {"action": "password", "password": PASSWORD, "newPassword": password}, active)
        assert response["statusCode"] == 400
    phrase = "szél ~s űr és újság " + "x" * 99
    response = request("security", {"action": "password", "password": PASSWORD, "newPassword": phrase}, active)
    assert response["statusCode"] == 200 and body(response) == {"step": "login"}
    assert not any(c.isspace() for c in pool.passwords[ALICE])
    assert request("me", session=active)["statusCode"] == 401
    assert login(password=phrase.replace(" ", "~s"))["statusCode"] == 401
    assert cookie(login(password=unicodedata.normalize("NFD", phrase)))


def test_anonymous_limits_do_not_identify_which_addresses_exist(pool):
    known, missing = "alice@example.com", "absent@example.com"
    for _ in range(5):
        a, b = [request("forgot", {"email": email}) for email in (known, missing)]
        assert (a["statusCode"], a["body"]) == (b["statusCode"], b["body"])
    assert a["statusCode"] == 429
    for _ in range(13):
        a, b = [login(email, password="no") for email in (known, missing)]
        assert (a["statusCode"], a["body"]) == (b["statusCode"], b["body"])
    assert a["statusCode"] == 429


def test_registration_cannot_complete_after_an_operator_pauses(admin, monkeypatch):
    open_registration()
    data = {"email": "other@example.com", "code": invite(admin)}
    request("register", data)
    provision = accounts.provision

    def pause(*args):
        provision(*args)
        accounts.table().update_item(
            Key={"pk": "CONTROL", "sk": "migration"}, UpdateExpression="SET paused=:yes", ExpressionAttributeValues={":yes": True}
        )

    monkeypatch.setattr(accounts, "provision", pause)
    assert request("register", {**data, "proof": last_code(), "name": "Other", "password": PASSWORD})["statusCode"] == 409
    assert not accounts.by_email(data["email"])
    assert accounts.get("INVITE", accounts.hashed(data["code"]))["state"] == "pending"


def test_recovery_interruption_requires_an_unused_code_and_new_authenticator(pool):
    active = cookie(login())
    enrollment = body(request("security", {"action": "enroll", "password": PASSWORD}, active))
    done = request("mfa", {"flow": enrollment["flow"], "otp": "888888"})
    first, second, *_ = body(done)["codes"]
    assert request("me", session=active)["statusCode"] == 401
    assert request("security", {"action": "codes", "password": PASSWORD}, cookie(done))["statusCode"] == 401
    assert "cookies" not in login(recovery=first)
    assert login(password="bad")["statusCode"] == 401
    challenge = login()
    assert "cookies" not in challenge and body(challenge) == {"step": "recovery"}
    assert login(recovery=first)["statusCode"] == 401
    fresh = login(recovery=second)
    assert "cookies" not in fresh
    replacement = request("mfa", {"flow": body(fresh)["flow"], "otp": "888888"})
    assert body(replacement)["mfa"] and cookie(replacement)
    assert login(recovery=second)["statusCode"] == 401


def test_bad_password_inputs_are_rejected_without_internal_errors(pool):
    for value in (None, {}, [], "x" * 512, "\ud800"):
        assert login(password=value)["statusCode"] in (400, 401)
    for invalid in ("a@..example.com", "a.@example.com", ".a@example.com", "a@-abc.example"):
        assert request("forgot", {"email": invalid})["statusCode"] == 400
    assert request("me", session="session=legacy")["statusCode"] == 401


def test_mfa_session_expires_after_one_hour_idle_or_one_day(admin, monkeypatch):
    start = accounts.now()
    for seconds in range(3000, 86400, 3000):
        monkeypatch.setattr(accounts, "now", lambda n=seconds: start + n)
        assert request("me", session=admin)["statusCode"] == 200
    monkeypatch.setattr(accounts, "now", lambda: start + 86401)
    assert request("me", session=admin)["statusCode"] == 401
    fresh = cookie(login("owner@example.com", otp="123456"))
    monkeypatch.setattr(accounts, "now", lambda: start + 90002)
    assert request("me", session=fresh)["statusCode"] == 401


def test_recovery_setup_survives_a_mistyped_totp_and_is_single_use(pool):
    reader = cookie(login())
    setup = body(request("security", {"action": "enroll", "password": PASSWORD}, reader))
    challenge = {"flow": setup["flow"], "otp": "888888"}
    assert request("mfa", {**challenge, "otp": "000000"})["statusCode"] == 401
    enrolled = request("mfa", challenge)
    assert cookie(enrolled)
    assert request("mfa", challenge)["statusCode"] == 401
    replacement = body(login(recovery=body(enrolled)["codes"][0]))
    assert request("mfa", {"flow": replacement["flow"], "otp": "000000"})["statusCode"] == 401
    assert cookie(request("mfa", {"flow": replacement["flow"], "otp": "888888"}))


def test_interrupted_password_reset_blocks_old_password_until_retry(pool, monkeypatch):
    from botocore.exceptions import ClientError

    signed = cookie(login())
    data = {"email": "alice@example.com", "newPassword": "Clearest glass above the clouds 71"}
    request("forgot", {"email": data["email"]})

    def interrupt(**args):
        assert login()["statusCode"] == 401
        raise ClientError({"Error": {"Code": "InternalErrorException"}}, "AdminSetUserPassword")

    with monkeypatch.context() as m:
        m.setattr(pool, "admin_set_user_password", interrupt)
        assert request("forgot", {**data, "proof": last_code()})["statusCode"] == 503
    assert request("me", session=signed)["statusCode"] == 401
    assert login()["statusCode"] == 401
    request("forgot", {"email": data["email"]})
    assert request("forgot", {**data, "proof": last_code()})["statusCode"] == 200
    assert cookie(login(password=data["newPassword"]))
    assert login()["statusCode"] == 401


def test_recovery_after_interrupted_mfa_disable_requires_password_and_unused_code(pool, monkeypatch):
    reader = cookie(login())
    setup = body(request("security", {"action": "enroll", "password": PASSWORD}, reader))
    issued = request("mfa", {"flow": setup["flow"], "otp": "888888"})
    code = body(issued)["codes"][0]
    with monkeypatch.context() as m:

        def conflict(*_args, **_kw):
            raise accounts.Refused(409)

        m.setattr(accounts, "save", conflict)
        response = request("security", {"action": "disable-mfa", "password": PASSWORD, "otp": "123456"}, cookie(issued))
        assert response["statusCode"] == 409
    assert ALICE not in pool.mfa and accounts.get("ACCOUNT", ALICE)["mfa"]
    assert "cookies" not in login()
    assert "cookies" not in login(otp="123456")
    assert login(recovery=code, password="wrong")["statusCode"] == 401
    assert login(recovery="bad")["statusCode"] == 401
    recovery = login(recovery=code)
    assert "cookies" not in recovery and body(recovery)["step"] == "enroll"
    assert login(recovery=code)["statusCode"] == 401


def test_recover_code_issuance_after_provider_enrollment_succeeded(pool, monkeypatch):
    reader = cookie(login())
    setup = body(request("security", {"action": "enroll", "password": PASSWORD}, reader))
    assert "codes" not in body(login(otp="123456"))
    with monkeypatch.context() as m:

        def conflict(*_args, **_kw):
            raise accounts.Refused(409)

        m.setattr(accounts, "issue_codes", conflict)
        assert request("mfa", {"flow": setup["flow"], "otp": "888888"})["statusCode"] == 409
    assert ALICE in pool.mfa
    assert "cookies" not in login()
    assert "cookies" not in login(otp="654321")
    resumed = login(otp="123456")
    assert body(resumed)["mfa"] and len(body(resumed)["codes"]) == 8
    assert request("me", session=reader)["statusCode"] == 401
    assert "codes" not in body(login(otp="123456"))


def test_sandbox_inbox_link_is_not_account_proof(admin, media, monkeypatch):
    from conftest import sent_emails

    from quickread import lifecycle

    open_registration()
    code = invite(admin)
    data = {"code": code, "email": "member@example.net", "ui": "hu"}
    client = sandbox(monkeypatch)
    assert request("register", {**data, "code": "bad"})["statusCode"] == 400
    assert not client.boxes
    response = request("register", data)
    assert body(response) == {"step": "verify"}
    assert not sent_emails()
    assert request("register", data)["body"] == response["body"]
    assert client.created == [data["email"]]
    assert request("register", {**data, "email": "alice@example.com"})["body"] == response["body"]
    assert not sent_emails()
    client.boxes[data["email"]]["VerifiedForSendingStatus"] = True
    fields = {**data, "name": "Éva", "password": PASSWORD}
    assert request("register", {**fields, "proof": "clicked link"})["statusCode"] == 400
    assert not accounts.by_email(data["email"])
    assert body(request("register", data)) == {"step": "verify"}
    assert len(sent_emails()) == 1
    assert request("register", {**fields, "proof": last_code()})["statusCode"] == 200
    user = accounts.by_email(data["email"])
    assert user and not user["admin"]
    old = accounts.now()
    monkeypatch.setattr(accounts, "now", lambda: old + 86400)
    lifecycle.cleanup()
    assert data["email"] in client.boxes
    accounts.save(user, status="deleting", deleted=old)
    lifecycle.cleanup()
    assert not client.boxes
    assert not list(accounts.rows("RECIPIENT"))


def sandbox(monkeypatch):
    from botocore.exceptions import ClientError

    from quickread import mail

    class Client:
        def __init__(self):
            self.boxes = {}
            self.created = []

        def get_email_identity(self, EmailIdentity):
            if EmailIdentity not in self.boxes:
                raise ClientError({"Error": {"Code": "NotFoundException"}}, "GetEmailIdentity")
            return self.boxes[EmailIdentity]

        def create_email_identity(self, EmailIdentity, Tags):
            assert Tags == [{"Key": "Project", "Value": "quickread-reader"}]
            self.created.append(EmailIdentity)
            self.boxes[EmailIdentity] = {"Tags": Tags, "VerifiedForSendingStatus": False}

        def delete_email_identity(self, EmailIdentity):
            assert self.boxes[EmailIdentity].get("Tags")
            del self.boxes[EmailIdentity]

    ses = Client()
    monkeypatch.setattr(mail, "directory", lambda: ses)
    monkeypatch.setattr(mail, "reserve", lambda: ses)
    return ses


def test_sandbox_change_cleanup_and_unowned_identity(admin, media, monkeypatch):
    from conftest import sent_emails

    from quickread import lifecycle

    ses = sandbox(monkeypatch)
    session = cookie(login())
    data = {"action": "email", "email": "new@example.net", "password": PASSWORD}
    assert request("security", {**data, "password": "wrong"}, session)["statusCode"] == 401
    assert not ses.created
    assert body(request("security", data, session)) == {"step": "verify"}
    assert len(ses.created) == 1 and not sent_emails()
    assert accounts.get("ACCOUNT", ALICE)["email"] == "alice@example.com"
    ses.boxes[data["email"]]["VerifiedForSendingStatus"] = True
    request("security", data, session)
    session = cookie(request("security", {**data, "proof": last_code()}, session))
    assert accounts.by_email(data["email"])["sk"] == ALICE
    other = "existing@example.net"
    ses.boxes[other] = {"VerifiedForSendingStatus": True}
    data["email"] = other
    request("security", data, session)
    assert request("security", {**data, "proof": last_code()}, session)["statusCode"] == 200
    open_registration()
    request("register", {"code": invite(admin), "email": "abandoned@example.net"})
    assert len(ses.created) == 2
    before = accounts.now()
    monkeypatch.setattr(accounts, "now", lambda: before + 86400)
    lifecycle.cleanup()
    assert list(ses.boxes) == [other]
    assert not list(accounts.rows("RECIPIENT"))


def test_sandbox_quota_cannot_reveal_accounts(pool, admin, monkeypatch):
    from quickread import mail

    open_registration()
    code = invite(admin)

    def full():
        raise mail.Unavailable()

    monkeypatch.setattr(mail, "reserve", full)
    for endpoint, params in [("forgot", {}), ("register", {"code": code})]:
        known, unknown = [request(endpoint, {**params, "email": email}) for email in ("alice@example.com", "nobody@example.com")]
        assert (known["statusCode"], known["body"]) == (unknown["statusCode"], unknown["body"])
        assert "example.com" not in known["body"]
        assert known["statusCode"] == 429
