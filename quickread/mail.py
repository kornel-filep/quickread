"""SES sandbox recipients and the shared regional sending limit."""

import secrets
import time

from botocore.config import Config
from botocore.exceptions import ClientError

from quickread import obs
from quickread.topics import table

TAG = {"Key": "Project", "Value": "quickread-reader"}


class Unavailable(Exception):
    pass


def sender():
    # SES has no idempotency key. A lost response must not trigger a second delivery.
    return obs.private_client("ses", config=Config(retries={"total_max_attempts": 1}))


def directory():
    return obs.private_client("sesv2")


def available(account):
    quota = account.get("SendQuota", {})
    return (
        account.get("SendingEnabled")
        and quota.get("MaxSendRate", 0) >= 1
        and quota.get("SentLast24Hours", 0) < quota.get("Max24HourSend", 0)
    )


def reserve():
    """Pace all workers and security mail together. Never retry a send with an unknown outcome."""
    db = table()
    for _ in range(15):
        ms = int(time.time() * 1000)
        try:
            db.put_item(
                Item={"pk": "LIMIT", "sk": "ses", "until_ms": ms + 1100, "ttl": ms // 1000 + 60},
                ConditionExpression="attribute_not_exists(pk) OR until_ms <= :now",
                ExpressionAttributeValues={":now": ms},
            )
            break
        except db.meta.client.exceptions.ConditionalCheckFailedException:
            time.sleep(1.1 + secrets.randbelow(350) / 1000)
    else:
        raise Unavailable()
    ses = directory()
    account = ses.get_account()
    if not available(account):
        raise Unavailable()
    return None if account.get("ProductionAccessEnabled") else ses


def identity(ses, email):
    try:
        return ses.get_email_identity(EmailIdentity=email)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NotFoundException":
            raise
        return {}


def eligible(ses, email, key, now):
    """The SES link makes delivery possible. Only a separate QuickRead code proves ownership."""
    existing = identity(ses, email)
    verified = existing.get("VerifiedForSendingStatus", False)
    if not existing or (verified and TAG in existing.get("Tags", [])):
        # Record intent before calling SES so a lost response cannot orphan an address.
        db = table()
        try:
            db.put_item(
                Item={"pk": "RECIPIENT", "sk": key, "email": email, "expires": now + 22 * 3600},
                ConditionExpression="attribute_not_exists(removing)",
            )
        except db.meta.client.exceptions.ConditionalCheckFailedException as exc:
            raise Unavailable() from exc
    if not existing:
        try:
            ses.create_email_identity(EmailIdentity=email, Tags=[TAG])
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "AlreadyExistsException":
                raise
    return verified


def remove_unused(item, now):
    """Delete only an expired address created by this application. Keep pre-existing SES identities."""
    db = table()
    key = {"pk": "RECIPIENT", "sk": item["sk"]}
    try:
        db.update_item(
            Key=key,
            UpdateExpression="SET removing = :yes",
            ConditionExpression="expires <= :now",
            ExpressionAttributeValues={":yes": True, ":now": now},
        )
    except db.meta.client.exceptions.ConditionalCheckFailedException:
        return
    ses = directory()
    if TAG in identity(ses, item["email"]).get("Tags", []):
        ses.delete_email_identity(EmailIdentity=item["email"])
    db.delete_item(Key=key)
