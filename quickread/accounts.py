"""Account directory and opaque sessions. Only Cognito checks passwords."""

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
import unicodedata
from decimal import Decimal
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from quickread import mail
from quickread.topics import table

MFA_IDLE = 3600
PUBLIC = ("name", "email", "ui", "language", "sources", "mail", "podcast", "consent", "ready", "mfa", "admin")


class Refused(Exception):
    def __init__(self, status=401, message="Sign-in failed."):
        self.status, self.message = status, message


def now():
    return int(time.time())


def hashed(text):
    return hashlib.sha256(text.encode()).hexdigest()


def get(pk, sk):
    return table().get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True).get("Item", {})


def rows(pk):
    db = table()
    args = {}
    while True:
        page = db.query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": pk}, ConsistentRead=True, **args)
        yield from page["Items"]
        if not page.get("LastEvaluatedKey"):
            return
        args["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def transact(*ops):
    db = table()
    try:
        db.meta.client.transact_write_items(TransactItems=[{op: {"TableName": db.name, **body}} for op, body in ops])
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "TransactionCanceledException":
            raise Refused(409, "The request expired or changed. Please try again.") from exc
        raise


def insert(item):
    return ("Put", {"Item": item, "ConditionExpression": "attribute_not_exists(pk)"})


def new(uid, email, name, ui):
    return dict(
        pk="ACCOUNT",
        sk=uid,
        email=email,
        name=name,
        ui=ui,
        language=ui,
        sources=ui,
        mail=True,
        podcast=False,
        consent=False,
        ready=False,
        mfa=False,
        admin=False,
        status="active",
        epoch=0,
        revision=0,
        links=secrets.token_hex(32),
    )


def email_record(email, uid):
    return {"pk": "EMAIL", "sk": hashed(email), "reader": uid}


def create(account, *ops):
    transact(insert(account), insert(email_record(account["email"], account["sk"])), *ops)


def save(account, *ops, revoke=False, **changes):
    if changes.get("consent", account["consent"]) != account["consent"]:
        changes["sharing"] = secrets.token_hex(16) if changes["consent"] else ""
    updated = {**account, **changes, "revision": account["revision"] + 1, "epoch": account["epoch"] + int(revoke)}
    if not updated["consent"]:
        updated.pop("survey", None)
    transact(
        (
            "Put",
            {"Item": updated, "ConditionExpression": "revision = :v", "ExpressionAttributeValues": {":v": account["revision"]}},
        ),
        *ops,
    )
    return updated


def by_email(email):
    key = get("EMAIL", hashed(email)).get("reader")
    account = get("ACCOUNT", key) if key else {}
    return account if account.get("email") == email and account.get("status") == "active" else {}


def public(account):
    return {key: account[key] for key in PUBLIC} | ({"firstDay": account["first_day"]} if account.get("first_day") else {})


def throttle(key, maximum, seconds=600):
    bucket = now() // seconds
    try:
        table().update_item(
            Key={"pk": "LIMIT", "sk": hashed(key) + str(bucket)},
            UpdateExpression="SET #ttl = :end ADD attempts :one",
            ExpressionAttributeNames={"#ttl": "ttl"},
            ConditionExpression="attribute_not_exists(attempts) OR attempts < :max",
            ExpressionAttributeValues={":end": (bucket + 1) * seconds, ":one": 1, ":max": maximum},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise Refused(429, "Please try again later.") from exc
        raise


def session_seconds(account):
    return 86400 if account["mfa"] else 7 * 86400


def session(account):
    token = secrets.token_hex(32)
    started = now()
    table().put_item(
        Item={
            "pk": "SESSION",
            "sk": hashed(token),
            "reader": account["sk"],
            "epoch": account["epoch"],
            "ttl": started + session_seconds(account),
            **({"idle": started + MFA_IDLE} if account["mfa"] else {}),
            "chat": secrets.token_hex(16),
        }
    )
    return token


def authenticate(token):
    if not re.fullmatch("[a-f0-9]{64}", token):
        raise Refused()
    item = get("SESSION", hashed(token))
    at = now()
    if item.get("ttl", 0) <= at:
        raise Refused()
    account = get("ACCOUNT", item["reader"])
    if (
        account.get("status") != "active"
        or account.get("changing")
        or account.get("recovering")
        or account["epoch"] != item["epoch"]
        or (account["admin"] and not account["mfa"])
    ):
        raise Refused()
    if account["mfa"]:
        if item.get("idle", 0) <= at:
            raise Refused()
        if item["idle"] < at + MFA_IDLE:
            db = table()
            try:
                db.update_item(
                    Key={"pk": "SESSION", "sk": item["sk"]},
                    UpdateExpression="SET idle = :end",
                    ConditionExpression="idle > :now",
                    ExpressionAttributeValues={":end": at + MFA_IDLE, ":now": at},
                )
            except db.meta.client.exceptions.ConditionalCheckFailedException as exc:
                raise Refused() from exc
    return account, item["chat"]


def cognito():
    return boto3.client("cognito-idp")


def user(uid):
    return {"UserPoolId": os.environ["USER_POOL"], "Username": uid}


@lru_cache(maxsize=1)
def client_secret(pool, client):
    return cognito().describe_user_pool_client(UserPoolId=pool, ClientId=client)["UserPoolClient"]["ClientSecret"]


def provider_password(value):
    # Cognito forbids whitespace. Escape the marker first so " " and "~s" remain distinct.
    text = unicodedata.normalize("NFC", value)
    if not text.isprintable() or not 1 <= len(text) <= 128:
        raise Refused()
    return text.replace("~", "~~").replace(" ", "~s")


def password_auth(account, data):
    uid = account["sk"]
    password = data.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 256:
        raise Refused()
    throttle("password:" + account["email"], 12)
    pool, client = os.environ["USER_POOL"], os.environ["CLIENT_ID"]
    signature = hmac.digest(client_secret(pool, client).encode(), (uid + client).encode(), "sha256")
    params = {"USERNAME": uid, "SECRET_HASH": base64.b64encode(signature).decode()}
    args = {"UserPoolId": pool, "ClientId": client}
    response = cognito().admin_initiate_auth(
        **args, AuthFlow="ADMIN_USER_PASSWORD_AUTH", AuthParameters={**params, "PASSWORD": provider_password(password)}
    )
    challenged = response.get("ChallengeName") == "SOFTWARE_TOKEN_MFA"
    if challenged:
        code = data.get("otp")
        if not code:
            return None, True
        if not isinstance(code, str) or not re.fullmatch("[0-9]{6}", code):
            raise Refused()
        response = cognito().admin_respond_to_auth_challenge(
            **args,
            ChallengeName="SOFTWARE_TOKEN_MFA",
            ChallengeResponses={**params, "SOFTWARE_TOKEN_MFA_CODE": code},
            Session=response["Session"],
        )
    access = response.get("AuthenticationResult", {}).get("AccessToken")
    if not access:
        raise Refused()
    if account["mfa"] and not challenged:
        return None, False  # Interrupted disable. Only a recovery code can start replacement.
    return access, challenged


def login(data):
    email = data.get("email")
    if not isinstance(email, str):
        raise Refused()
    email = email.strip().lower()
    if not (account := by_email(email)) or account.get("changing"):
        throttle("password:" + email, 12)
        raise Refused()
    recovery = data.get("recovery")
    if recovery or account.get("recovering"):
        password_auth(account, {"password": data.get("password")})
        if not recovery:
            return {"step": "recovery"}, None
        if not isinstance(recovery, str) or hashed(recovery) not in account.get("codes", []):
            raise Refused()
        # A recovery code permits replacement only. Consume it before changing Cognito.
        codes = [c for c in account["codes"] if c != hashed(recovery)]
        account = save(account, revoke=True, recovering=True, mfa=False, codes=codes)
        set_factor(account, False)
        access, _ = password_auth(account, data)
        return enroll(account, access), None
    access, challenged = password_auth(account, data)
    if not access:
        return {"step": "mfa" if challenged else "recovery"}, None
    if challenged and not account["mfa"] and account.get("enrollment"):
        return issue_codes(account)  # Cognito enabled MFA before the previous transaction finished.
    if account["admin"] and not account["mfa"]:
        return enroll(account, access), None
    return public(account), session(account)


def address(value):
    email = value.strip().lower() if isinstance(value, str) else ""
    if (
        len(email) > 254
        or ".." in email
        or email.startswith(".")
        or ".@" in email
        or not re.fullmatch(r"[a-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}@[a-z0-9.-]+\.[a-z]{2,63}", email)
        or any(
            not part or len(part) > 63 or part.startswith("-") or part.endswith("-") for part in email.split("@")[1].split(".")
        )
    ):
        raise Refused(400, "Check the email address.")
    return email


def first_name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 60 or not value.isprintable():
        raise Refused(400, "Enter a first name.")
    return value.strip()


def strong_password(value, email):
    value = unicodedata.normalize("NFC", value) if isinstance(value, str) else ""
    if not value.isprintable() or not 15 <= len(value) <= 128:
        raise Refused(400, "Use 15 to 128 printable characters.")
    # Compare complete values locally. Never send a password or hash to a checking service.
    word = value.strip().casefold()
    common = (
        "password",
        "qwerty",
        "1234567890",
        "123456789",
        "12345678",
        "12345",
        "1234",
        "123",
        "abc",
        "abcdefghij",
        "letmein",
        "jelszó",
        "quickread",
    )
    if (
        word
        in {
            email,
            email.split("@")[0],
            "correct horse battery staple",
            "qwertyuiopasdfghjkl",
            "abcdefghijklmnopqrstuvwxyz",
            "iloveyouiloveyou",
        }
        or not word
        or word == word[:1] * len(word)
        or any(word == (base * len(word))[: len(word)] for base in common)
        or re.fullmatch(r"(password|quickread|qwertyuiop|jelsz[oó]|administrator|letmein|welcome)[0-9!@#$%&.*_-]*", word)
    ):
        raise Refused(400, "This password is too common. Choose an unrelated passphrase or use a password manager.")
    return value


def send_code(email, ui, purpose, binding):
    sandbox = mail.reserve()
    # Check quota before availability. Even a full sandbox must not identify an existing account.
    if purpose == "reset":
        if not binding:
            return
    else:
        key = hashed(email)
        if get("EMAIL", key) or (sandbox and not mail.eligible(sandbox, email, key, now())):
            return
    code = secrets.token_urlsafe(18)
    table().put_item(
        Item={
            "pk": "VERIFY",
            "sk": hashed(code),
            "ttl": now() + 900,
            "purpose": purpose,
            "binding": hashed(email + "|" + binding),
        }
    )
    subject, help_text = (
        ("QuickRead ellenőrző kód", "Ha nem te kérted, hagyd figyelmen kívül ezt a levelet. A kód 15 percig érvényes.")
        if ui == "hu"
        else ("QuickRead verification code", "Ignore this message if you did not request it. Your code expires in 15 minutes.")
    )
    boto3.client("ses", config=Config(retries={"total_max_attempts": 1})).send_email(
        Source=os.environ["SENDER"],
        Destination={"ToAddresses": [email]},
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {"Text": {"Data": help_text + "\n\n" + code, "Charset": "UTF-8"}},
        },
    )


def proof(data, email, purpose, binding):
    code = data.get("proof")
    key = {"pk": "VERIFY", "sk": hashed(code) if isinstance(code, str) else "-"}
    item = get(**key)
    if item.get("ttl", 0) <= now() or item["purpose"] != purpose or item["binding"] != hashed(email + "|" + binding):
        raise Refused(400, "Invalid or expired verification code.")
    return (
        "Delete",
        {
            "Key": key,
            "ConditionExpression": "#ttl > :now",
            "ExpressionAttributeNames": {"#ttl": "ttl"},
            "ExpressionAttributeValues": {":now": now()},
        },
    )


def table_id():
    return table().table_id


def online(*, registration=False):
    """DynamoDB restores create a different table, even if the backup contains valid sessions."""
    state = get("CONTROL", "migration")
    return (
        state.get("verified") is True
        and not state.get("paused")
        and (not registration or state.get("admission") is True)
        and bool(state.get("table_id"))
        and state["table_id"] == table_id()
    )


def admission():
    return online(registration=True)


def invite_state(item):
    return "expired" if item["state"] == "pending" and item["expires"] <= now() else item["state"]


def pending(key):
    return {
        "Key": {"pk": "INVITE", "sk": key},
        "ConditionExpression": "#s = :pending AND expires > :now",
        "ExpressionAttributeNames": {"#s": "state"},
        "ExpressionAttributeValues": {":pending": "pending", ":now": now()},
    }


def admin(data):
    action = data.get("action")
    if action == "invite":
        if not admission():
            raise Refused(403, "Registration is closed.")
        code = secrets.token_urlsafe(24)
        transact(insert({"pk": "INVITE", "sk": hashed(code), "state": "pending", "created": now(), "expires": now() + 7 * 86400}))
        return {"code": code}
    if action == "revoke":
        key = data.get("id")
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
            raise Refused(400, "Invalid invitation.")
        op = pending(key)
        op["ExpressionAttributeValues"][":revoked"] = "revoked"
        transact(("Update", {**op, "UpdateExpression": "SET #s = :revoked"}))
        return {}
    if action in ("disable", "enable", "reset"):
        uid = data.get("id")
        target = get("ACCOUNT", uid) if isinstance(uid, str) and re.fullmatch("[0-9a-f]{32}", uid) else {}
        if not target or target["admin"] or target.get("synthetic") or target["status"] == "deleting":
            raise Refused(403, "Cannot manage this account.")
        if action == "reset":
            return forgot({"email": target["email"]})
        save(target, revoke=True, status="active" if action == "enable" else "disabled")
        return {}
    if action is not None:
        raise Refused(400, "Unknown action.")
    from quickread.digest import today

    totals = get("USAGE", today()[:7])
    return {
        "usage": {key: totals.get(key, 0) for key in ("published", "failed", "sent", "cost", "chat")},
        "open": admission(),
        "invites": [
            {"id": i["sk"], "state": invite_state(i), "created": i["created"], "expires": i["expires"]} for i in rows("INVITE")
        ],
        "accounts": [
            {"id": a["sk"], "email": a["email"], "name": a["name"], "status": a["status"], "admin": a["admin"]}
            for a in rows("ACCOUNT")
            if not a.get("synthetic")
        ],
    }


def provision(uid, password):
    # The directory owns the verified email. Cognito uses only the immutable ID.
    cognito().admin_create_user(
        **user(uid),
        MessageAction="SUPPRESS",
    )
    cognito().admin_set_user_password(**user(uid), Password=provider_password(password), Permanent=True)


def register(data):
    email = address(data.get("email"))
    code = data.get("code")
    key = hashed(code.strip()) if isinstance(code, str) else "-"
    invitation = get("INVITE", key)
    if not admission() or not invitation or invite_state(invitation) != "pending":
        raise Refused(400, "Invalid or expired invitation.")
    ui = "hu" if data.get("ui") == "hu" else "en"
    if not data.get("proof"):
        throttle("invite:" + key, 8, 3600)
        throttle("send:" + email, 4)
        send_code(email, ui, "register", key)
        return {"step": "verify"}
    verified = proof(data, email, "register", key)
    name = first_name(data.get("name"))
    password = strong_password(data.get("password"), email)
    uid = secrets.token_hex(16)
    # A worker removes abandoned Cognito users. No account or session exists until the transaction commits.
    table().put_item(Item={"pk": "PROVISION", "sk": uid, "created": now()})
    provision(uid, password)
    op = pending(key)
    op["ExpressionAttributeValues"][":used"] = "redeemed"
    create(
        new(uid, email, name, ui),
        verified,
        (
            "ConditionCheck",
            {
                "Key": {"pk": "CONTROL", "sk": "migration"},
                "ConditionExpression": "verified = :yes AND admission = :yes AND (attribute_not_exists(paused) OR paused <> :yes)",
                "ExpressionAttributeValues": {":yes": True},
            },
        ),
        ("Update", {**op, "UpdateExpression": "SET #s = :used"}),
        ("Delete", {"Key": {"pk": "PROVISION", "sk": uid}, "ConditionExpression": "attribute_exists(pk)"}),
    )
    return {"step": "login"}


def set_factor(account, enable):
    cognito().admin_set_user_mfa_preference(
        **user(account["sk"]), SoftwareTokenMfaSettings={"Enabled": enable, "PreferredMfa": enable}
    )


def enroll(account, access):
    if not access or account["mfa"]:
        raise Refused()
    secret = cognito().associate_software_token(AccessToken=access)["SecretCode"]
    token = secrets.token_urlsafe(32)
    flow = {
        "pk": "MFA",
        "sk": hashed(token),
        "reader": account["sk"],
        "epoch": account["epoch"],
        "ttl": now() + 300,
        "access": access,
    }
    save(account, insert(flow), enrollment=flow["sk"])
    return {"step": "enroll", "secret": secret, "flow": token, "email": account["email"]}


def issue_codes(account, *ops):
    codes = [secrets.token_hex(16) for _ in range(8)]
    updated = save(account, *ops, revoke=True, mfa=True, recovering=False, enrollment="", codes=[hashed(c) for c in codes])
    return {**public(updated), "codes": codes}, session(updated)


def verify_factor(data):
    token, code = data.get("flow"), data.get("otp")
    if not isinstance(token, str) or not isinstance(code, str) or not re.fullmatch("[0-9]{6}", code):
        raise Refused()
    key = {"pk": "MFA", "sk": hashed(token)}
    flow = get(**key)
    if flow.get("ttl", 0) <= now():
        raise Refused()
    account = get("ACCOUNT", flow["reader"])
    if account.get("status") != "active" or account.get("enrollment") != key["sk"] or account["epoch"] != flow["epoch"]:
        raise Refused()
    throttle("mfa:" + key["sk"], 6)
    result = cognito().verify_software_token(AccessToken=flow["access"], UserCode=code)
    if result["Status"] != "SUCCESS":
        raise Refused()
    set_factor(account, True)
    return issue_codes(account, ("Delete", {"Key": key, "ConditionExpression": "attribute_exists(pk)"}))


def security(account, data):
    access, _ = password_auth(account, data)
    if not access:
        raise Refused()
    action = data.get("action")
    uid = account["sk"]
    if action == "delete":
        if account["admin"]:
            raise Refused(403, "Cannot delete the administrator.")
        save(account, revoke=True, status="deleting", deleted=now(), consent=False)
        return {"deleted": True}, None
    if action == "password":
        change_password(account, data)
        return {"step": "login"}, None
    if action == "email":
        email = address(data.get("email"))
        binding = f"{uid}:{account['epoch']}"
        if not data.get("proof"):
            throttle("send:" + email, 4)
            send_code(email, account["ui"], "email", binding)
            return {"step": "verify"}, None
        updated = save(
            account,
            proof(data, email, "email", binding),
            insert(email_record(email, uid)),
            (
                "Delete",
                {
                    "Key": {"pk": "EMAIL", "sk": hashed(account["email"])},
                    "ConditionExpression": "#r = :uid",
                    "ExpressionAttributeNames": {"#r": "reader"},
                    "ExpressionAttributeValues": {":uid": uid},
                },
            ),
            email=email,
            revoke=True,
        )
        return public(updated), session(updated)
    if action == "enroll":
        return enroll(account, access), None
    if action == "codes" and account["mfa"]:
        return issue_codes(account)
    if action == "disable-mfa" and account["mfa"]:
        if account["admin"]:
            raise Refused(403, "The administrator must use MFA.")
        set_factor(account, False)
        account = save(account, revoke=True, mfa=False, codes=[])
        return public(account), session(account)
    raise Refused(400, "Unknown action.")


def change_password(account, data, *ops):
    value = strong_password(data.get("newPassword"), account["email"])
    # Block old-password sign-ins until the provider confirms the write. A fresh email reset can retry.
    account = save(account, *ops, revoke=True, changing=True)
    cognito().admin_set_user_password(**user(account["sk"]), Password=provider_password(value), Permanent=True)
    table().update_item(
        Key={"pk": "ACCOUNT", "sk": account["sk"]},
        UpdateExpression="REMOVE changing ADD revision :one",
        ConditionExpression="epoch = :epoch",
        ExpressionAttributeValues={":one": 1, ":epoch": account["epoch"]},
    )


def forgot(data):
    email = address(data.get("email"))
    account = by_email(email)
    binding = f"{account['sk']}:{account['epoch']}" if account and not account.get("synthetic") else ""
    if data.get("proof"):
        verified = proof(data, email, "reset", binding)
        change_password(account, data, verified)
        return {"step": "login"}
    throttle("send:" + email, 4)
    send_code(email, account.get("ui", "en"), "reset", binding)
    return {"step": "verify"}


def preferences(data):
    allowed = {
        "mail": (True, False),
        "podcast": (True, False),
        "consent": (True, False),
        "ui": ("hu", "en"),
        "language": ("hu", "en"),
        "sources": ("hu", "en", "both"),
    }
    updates = {}
    for key, value in data.items():
        if key == "name":
            value = first_name(value)
        elif key not in allowed or type(value) is not type(allowed[key][0]) or value not in allowed[key]:
            raise Refused(400, "Check the settings.")
        updates[key] = value
    return updates


def usage(day, **amounts):
    """Atomic monthly totals for the administrator. Never attach a reader identifier."""
    try:
        updated = table().update_item(
            Key={"pk": "USAGE", "sk": day[:7]},
            UpdateExpression="ADD " + ", ".join(f"#{k} :{k}" for k in amounts),
            ExpressionAttributeNames={"#" + k: k for k in amounts},
            ExpressionAttributeValues={":" + k: Decimal(str(v)) for k, v in amounts.items()},
            ReturnValues="ALL_NEW",
        )
        return float(updated["Attributes"].get("learning", 0))
    except Exception as exc:
        logging.warning("Usage counters unavailable (%s)", type(exc).__name__)
        return 0
