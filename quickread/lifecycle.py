"""Remove abandoned sign-ups and private data. The hourly job can retry every step."""

import logging
import os

import boto3
from botocore.exceptions import ClientError

from quickread import accounts, mail, memory, obs, readers, topics

LEGACY = ("TOPIC", "HISTORY", "DIGEST", "FEEDBACK", "FOLLOW", "SEEN", "LEARNING", "LABEL", "RANKING", "BLIND")
PRIVATE = (*LEGACY, "RUN", "CALIBRATION")


def index():
    return {"vectorBucketName": os.environ["MEMORY_BUCKET"], "indexName": memory.INDEX}


def vectors(**fields):
    client = memory._vectors()
    while True:
        response = client.list_vectors(**index(), maxResults=500, **fields)
        yield from response["vectors"]
        if not response.get("nextToken"):
            return
        fields["nextToken"] = response["nextToken"]


def forget_identity(uid):
    try:
        accounts.cognito().admin_delete_user(**accounts.user(uid))
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "UserNotFoundException":
            raise


def remove_media(s3, bucket, uid):
    for folder in ("audio", "images"):
        while True:
            page = s3.list_object_versions(Bucket=bucket, Prefix=f"{folder}/{uid}/")
            objects = [
                {"Key": obj["Key"], "VersionId": obj["VersionId"]}
                for kind in ("Versions", "DeleteMarkers")
                for obj in page.get(kind, [])
            ]
            if not objects:
                break
            if s3.delete_objects(Bucket=bucket, Delete={"Objects": objects}).get("Errors"):
                raise RuntimeError("Incomplete media cleanup")


def erase(s3, bucket, account, marked):
    uid = account["sk"]
    if account["admin"] or account.get("synthetic"):
        raise ValueError("Protected account")
    with readers.scope(uid):
        if not marked:
            # This empty marker survives a table restore. The UID is random and never reused.
            s3.put_object(Bucket=bucket, Key="erased/" + uid, Body=b"")
        forget_identity(uid)
        keys = [v["key"] for v in vectors() if v["key"].startswith(uid + "/")]
        for n in range(0, len(keys), 500):
            memory._vectors().delete_vectors(**index(), keys=keys[n : n + 500])
        remove_media(s3, bucket, uid)
        with topics.table().batch_writer() as writer:
            for pk in [*(readers.partition(k) for k in PRIVATE), "SESSION", "CHAT", "MFA"]:
                for item in accounts.rows(pk):
                    if "#" in pk or item.get("reader") == uid:
                        writer.delete_item(Key={"pk": pk, "sk": item["sk"]})
        accounts.transact(
            (
                "Delete",
                {
                    "Key": {"pk": "EMAIL", "sk": accounts.hashed(account["email"])},
                    "ConditionExpression": "#r = :uid",
                    "ExpressionAttributeNames": {"#r": "reader"},
                    "ExpressionAttributeValues": {":uid": uid},
                },
            ),
            (
                "Delete",
                {
                    "Key": {"pk": "ACCOUNT", "sk": uid},
                    "ConditionExpression": "revision = :v",
                    "ExpressionAttributeValues": {":v": account["revision"]},
                },
            ),
        )


def handler(event, context=None):
    return cleanup() if accounts.online() else {"status": "closed"}


def cleanup():
    s3, bucket = boto3.client("s3"), os.environ["AUDIO_BUCKET"]
    markers = {
        it["Key"].split("/")[1]: it["LastModified"].timestamp()
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="erased/")
        for it in page.get("Contents", [])
    }
    # Let any in-flight Lambda (15 minutes maximum) finish before erasing its writes.
    cutoff = accounts.now() - 3600
    removed = failures = 0
    for account in accounts.rows("ACCOUNT"):
        uid = account["sk"]
        if uid not in markers and (account["status"] != "deleting" or account["deleted"] > cutoff):
            continue
        try:
            erase(s3, bucket, account, uid in markers)
            removed += 1
        except Exception as exc:
            logging.error("Erasure failed (%s)", type(exc).__name__)
            failures += 1
    for item in accounts.rows("PROVISION"):
        if item["created"] > cutoff:
            continue
        uid = item["sk"]
        try:
            if not accounts.get("ACCOUNT", uid):
                forget_identity(uid)
            topics.table().delete_item(Key={"pk": "PROVISION", "sk": uid})
        except Exception as exc:
            logging.error("Provision cleanup failed (%s)", type(exc).__name__)
            failures += 1
    for item in accounts.rows("RECIPIENT"):
        if item["expires"] > accounts.now() or accounts.get("EMAIL", item["sk"]):
            continue
        try:
            mail.remove_unused(item, accounts.now())
        except Exception as exc:
            logging.error("Recipient cleanup failed (%s)", type(exc).__name__)
            failures += 1
    # Synthesis tasks may finish after the invocation that submitted them.
    for uid, at in markers.items():
        if at > accounts.now() - 86400:
            with readers.scope(uid):
                remove_media(s3, bucket, uid)
    obs.emf({"CleanupFailed": failures})
    if failures:
        raise RuntimeError("Reader cleanup incomplete")
    return {"removed": removed}
