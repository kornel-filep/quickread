"""Operator-only cutover. See docs/migration.md. Never load credentials in a dry run."""

import argparse
import hashlib
import json
import os
import re
import secrets
import time

import boto3
from botocore.exceptions import ClientError

from quickread import accounts, audio, lifecycle, mail, memory, rank, readers, topics


def require(condition):
    if not condition:
        raise RuntimeError("Migration safety check failed")


def control(state, **changes):
    updated = {**state, **changes, "version": state["version"] + 1}
    topics.table().put_item(
        Item=updated, ConditionExpression="version = :old", ExpressionAttributeValues={":old": state["version"]}
    )
    return updated


def backup(state):
    client = boto3.client("dynamodb")
    if not state.get("backup"):
        details = client.create_backup(
            TableName=topics.table().name, BackupName="quickread-before-readers-" + str(accounts.now())
        )["BackupDetails"]
        state = control(state, backup=details["BackupArn"])
    for _ in range(60):
        status = client.describe_backup(BackupArn=state["backup"])["BackupDescription"]["BackupDetails"]["BackupStatus"]
        if status == "AVAILABLE":
            return state
        require(status == "CREATING")
        time.sleep(5)
    raise RuntimeError("Wait for the backup, then resume the copy")


def checksum(s3, bucket, key):
    result = hashlib.sha256()
    for chunk in s3.get_object(Bucket=bucket, Key=key)["Body"].iter_chunks(chunk_size=65536):
        result.update(chunk)
    return result.digest()


def media_target(key):
    # A previous rebuild kept a second set of pictures for the same day and item numbers.
    revised = re.fullmatch(r"images/(\d{4}-\d\d-\d\d)/[A-Za-z0-9_-]+/\d+\.(jpg|webp|gif|png)", key)
    if revised:
        return f"images/{readers.current()}/{revised[1]}/{hashlib.sha256(key.encode()).hexdigest()}.{revised[2]}"
    require(re.fullmatch(r"(audio|images)/\d{4}-\d\d-\d\d/[A-Za-z0-9._-]+\.(mp3|jpg|webp|gif|png)", key))
    folder, path = key.split("/", 1)
    return f"{folder}/{readers.current()}/{path}"


def media(s3, bucket, copy, verify):
    keys = {}
    counts = {"media_versions": 0, "media_delete_markers": 0}
    for folder in ("audio", "images"):
        old, existing = set(), set()
        prefix = f"{folder}/{readers.current()}"
        for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=folder + "/"):
            for kind, field in (("Versions", "media_versions"), ("DeleteMarkers", "media_delete_markers")):
                for obj in page.get(kind, []):
                    key = obj["Key"]
                    scoped = key.startswith(prefix + "/")
                    if not scoped:
                        media_target(key)
                        counts[field] += 1
                    if kind == "Versions" and obj["IsLatest"]:
                        (existing if scoped else old).add(key)
        for key in old:
            dest = media_target(key)
            keys[key] = dest
            if copy and dest not in existing:
                s3.copy_object(Bucket=bucket, Key=dest, CopySource={"Bucket": bucket, "Key": key})
            if verify:
                require(dest in existing and checksum(s3, bucket, dest) == checksum(s3, bucket, key))
                require(audio.url(dest).startswith("https://"))
        if verify:
            require(len(existing) == len(old))
    return keys, {**counts, "media": len(keys)}


def inventory():
    """Reject an unhandled legacy partition or index before moving the original data."""
    db = topics.table()
    require(not db.global_secondary_indexes and not db.local_secondary_indexes)
    owner = accounts.get("CONTROL", "migration").get("owner", "")
    known = {
        *lifecycle.LEGACY,
        "CONTROL",
        "ACCOUNT",
        "EMAIL",
        "SESSION",
        "MFA",
        "VERIFY",
        "LIMIT",
        "USAGE",
        "PROVISION",
        "RECIPIENT",
        "CHAT",
        "INVITE",
    }
    known.update(f"{p}#{owner}" for p in lifecycle.PRIVATE)
    options = {}
    while True:
        page = db.scan(ProjectionExpression="pk", ConsistentRead=True, **options)
        require(all(row["pk"] in known for row in page["Items"]))
        if not page.get("LastEvaluatedKey"):
            return
        options["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def store(copy, verify):
    """Keep the original data intact. Never overwrite a partially copied or changed record."""
    inventory()
    uid = readers.current()
    bucket = os.environ["AUDIO_BUCKET"]
    keys, counts = media(boto3.client("s3"), bucket, copy, verify)
    db = topics.table()
    catalogue, migrated = [], []
    for pk in lifecycle.LEGACY:
        items = {i["sk"]: i for i in accounts.rows(pk)}
        counts[pk] = len(items)
        if verify and pk == "TOPIC":
            catalogue = topics.ordered(items.values())
            migrated = topics.list_topics()
        target = readers.partition(pk)
        existing = {i["sk"]: i for i in accounts.rows(target)}
        for sk, item in items.items():
            dest = {**item, "pk": target}
            if pk == "DIGEST":
                require(not item.get("pending"))
                if item.get("audio"):
                    dest["audio"] = keys[item["audio"]]
                dest["items"] = [{**it, "image": keys[it["image"]]} if it.get("image") else it for it in item["items"]]
                if verify:
                    candidates = [{**it, "excerpt": it.get("excerpt", ""), "published": None} for it in item["items"]]
                    require(rank.rank(candidates, catalogue) == rank.rank(candidates, migrated))
            if pk == "FEEDBACK":
                d = accounts.get("DIGEST", item["day"])
                require(d["items"][int(item["item"])]["url"] == item["url"])
            if copy and sk not in existing:
                db.put_item(Item=dest, ConditionExpression="attribute_not_exists(pk)")
            elif copy or verify:
                require(existing.get(sk) == dest)
        if verify:
            require(len(existing) == len(items))
    vecs = {v["key"]: v for v in lifecycle.vectors(returnData=True, returnMetadata=True)}
    expected = []
    for key, v in vecs.items():
        if not re.fullmatch("[a-f0-9]{64}", key):
            require(key.startswith(uid + "/"))
            continue
        dest = {**v, "key": uid + "/" + key, "metadata": {**v["metadata"], "reader": uid}}
        if (copy or verify) and dest["key"] in vecs:
            require(dest == vecs[dest["key"]])
        elif verify:
            raise RuntimeError("Missing vector")
        expected.append(dest)
    if verify:
        require(len(vecs) == 2 * len(expected))
    if copy:
        missing = [v for v in expected if v["key"] not in vecs]
        for n in range(0, len(missing), 100):
            memory._vectors().put_vectors(**lifecycle.index(), vectors=missing[n : n + 100])
    return {**counts, "vectors": len(expected)}


def identity(uid, synthetic=False):
    if accounts.get("ACCOUNT", uid):
        return
    email = "monitor@quickread.invalid" if synthetic else accounts.address(os.environ["EMAIL"])
    a = accounts.new(uid, email, "Monitor" if synthetic else email.split(".")[0].split("@")[0].capitalize(), "en")
    a.update(admin=not synthetic, ready=True, mail=not synthetic, synthetic=synthetic)
    client = accounts.cognito()
    try:
        user = client.admin_get_user(**accounts.user(uid))
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "UserNotFoundException":
            raise
        user = {}
    if user.get("UserStatus") != "CONFIRMED":
        sm = boto3.client("secretsmanager")
        if synthetic:
            password = secrets.token_urlsafe(32)
            sm.put_secret_value(
                SecretId=os.environ["CANARY_SECRET_ID"], SecretString=json.dumps({"email": email, "password": password})
            )
        else:
            password = json.loads(sm.get_secret_value(SecretId=os.environ["WEB_SECRET_ID"])["SecretString"])["password"]
        if user:
            require(user["UserStatus"] == "FORCE_CHANGE_PASSWORD")
            client.admin_set_user_password(**accounts.user(uid), Password=accounts.provider_password(password), Permanent=True)
        else:
            accounts.provision(uid, password)
    accounts.create(a)


def reconcile(state):
    """Run offline on a restored table, before the operator reviews access and resumes."""
    require(state["paused"] and state["verified"] and state.get("table_id") != accounts.table_id())
    lifecycle.cleanup()
    db = topics.table()
    with db.batch_writer() as writer:
        for pk in ("SESSION", "CHAT", "VERIFY", "MFA", "INVITE"):
            for row in accounts.rows(pk):
                if pk != "INVITE" or row["state"] == "pending":
                    writer.delete_item(Key={"pk": pk, "sk": row["sk"]})
    for a in accounts.rows("ACCOUNT"):
        uid = a["sk"]
        require(a.get("admin") == (uid == state["owner"]) and bool(a.get("synthetic")) == (uid == state["canary"]))
        if a["status"] == "deleting":
            continue
        if a["admin"] or a.get("synthetic"):
            user = accounts.cognito().admin_get_user(**accounts.user(uid))
            require(user["Enabled"] and user["UserStatus"] == "CONFIRMED")
            if a["admin"]:
                require(a["mfa"] and "SOFTWARE_TOKEN_MFA" in user.get("UserMFASettingList", []))
        # A restore can predate a suspension, changed email, consent withdrawal or a used recovery code.
        status = "active" if a["admin"] or a.get("synthetic") else "disabled"
        accounts.save(a, revoke=True, status=status, consent=False, codes=[], sharing="", links=secrets.token_hex(32))
    require(accounts.get("ACCOUNT", state["owner"]).get("admin") and accounts.get("ACCOUNT", state["canary"]).get("synthetic"))
    control(state, table_id=accounts.table_id(), admission=False)
    return {"paused": True, "admission": False}


def run(action, *, isolation_checked=False):
    state = accounts.get("CONTROL", "migration")
    if action == "dry-run":
        with readers.scope(state.get("owner", "0" * 32)):
            return store(False, False)
    if action == "pause" and not state:
        accounts.transact(
            accounts.insert(
                dict(
                    pk="CONTROL",
                    sk="migration",
                    owner=secrets.token_hex(16),
                    canary=secrets.token_hex(16),
                    paused=True,
                    table_id=accounts.table_id(),
                    verified=False,
                    admission=False,
                    version=0,
                )
            )
        )
        return {"paused": True}
    require(state)
    owner = state["owner"]
    if action in ("close", "pause", "rollback"):
        if action == "rollback":
            require(not state.get("opened") and all(a["sk"] in (owner, state["canary"]) for a in accounts.rows("ACCOUNT")))
        control(state, admission=False, paused=state["paused"] or action != "close")
        return {"admission": False}
    if action == "reconcile":
        return reconcile(state)
    require(state.get("table_id") and state["table_id"] == accounts.table_id())
    if action == "resume":
        require(state["verified"] and state["paused"])
        control(state, paused=False, admission=False)
        return {"paused": False, "admission": False}
    if action == "open":
        state = control(state, admission=False)
        require(isolation_checked and state["verified"] and not state["paused"])
        require([a["sk"] for a in accounts.rows("ACCOUNT") if a["admin"]] == [owner])
        a = accounts.get("ACCOUNT", owner)
        require(a["mfa"] and a["status"] == "active" and not a.get("recovering") and not a.get("changing"))
        user = accounts.cognito().admin_get_user(**accounts.user(owner))
        require(user["Enabled"] and "SOFTWARE_TOKEN_MFA" in user.get("UserMFASettingList", []))
        monitor = accounts.get("ACCOUNT", state["canary"])
        require(monitor.get("synthetic") and monitor["status"] == "active" and not monitor["admin"])
        require(not list(accounts.rows("DIGEST#" + state["canary"])))
        ses = boto3.client("sesv2")
        sending = ses.get_account()
        require(mail.available(sending))
        if not sending.get("ProductionAccessEnabled"):
            require(ses.get_email_identity(EmailIdentity=a["email"]).get("VerifiedForSendingStatus"))
        bedrock = boto3.client("bedrock", region_name=os.environ["BEDROCK_REGION"])
        require(not bedrock.get_model_invocation_logging_configuration().get("loggingConfig"))
        control(state, admission=True, opened=True)
        return {"admission": True}
    require(state["paused"] and not state.get("opened") and action in ("copy", "verify"))
    state = backup(control(state, verified=False, admission=False))
    with readers.scope(owner):
        counts = store(action == "copy", action == "verify")
    if action == "verify":
        identity(owner)
        identity(state["canary"], synthetic=True)
        require(accounts.by_email(accounts.address(os.environ["EMAIL"])).get("sk") == owner)
        control(state, verified=True, paused=False)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("dry-run", "pause", "copy", "verify", "open", "close", "rollback", "reconcile", "resume")
    )
    parser.add_argument("--isolation-checked", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.action, isolation_checked=args.isolation_checked)))
    except Exception as exc:
        raise SystemExit(f"Migration stopped ({type(exc).__name__}). Check the runbook before retrying.") from None


if __name__ == "__main__":
    main()
