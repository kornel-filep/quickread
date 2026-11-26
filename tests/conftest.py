import json
from datetime import datetime, timezone
from types import SimpleNamespace

import boto3
import pytest
from moto import mock_aws

EMAIL = "owner@example.com"


@pytest.fixture
def aws(monkeypatch):
    """Moto-backed table, SES identity and web secret; fake credentials so nothing real is touched."""
    for k, v in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_SESSION_TOKEN": "testing",
                 "AWS_DEFAULT_REGION": "eu-central-1", "AWS_REGION": "eu-central-1", "TABLE_NAME": "quickread",
                 "EMAIL": EMAIL, "WEB_SECRET_ID": "quickread/web", "AGENT_RUNTIME_ARN": "arn:aws:bedrock-agentcore:eu-central-1:1:runtime/x",
                 "FEEDS": json.dumps(["https://feeds.example/tech.xml", "https://feeds.example/space.xml"])}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="quickread", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"}],
        )
        boto3.client("ses").verify_email_identity(EmailAddress=EMAIL)
        boto3.client("secretsmanager").create_secret(
            Name="quickread/web", SecretString=json.dumps({"password": "correct horse battery staple", "cookie_key": "k" * 32}))
        import quickread.web
        quickread.web._secret = None
        yield


def sent_emails():
    from moto.ses.models import ses_backends
    return ses_backends["123456789012"]["eu-central-1"].sent_messages


# ---- fake Claude client: plays back scripted turns, records requests


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool(tool_name, _id="t1", **inp):
    return SimpleNamespace(type="tool_use", name=tool_name, id=_id, input=inp)


class FakeLLM:
    def __init__(self, turns):
        self.turns = list(turns)  # each turn: list of content blocks
        self.requests = []
        self.messages = self

    def create(self, **kw):
        self.requests.append({**kw, "messages": list(kw.get("messages", []))})  # snapshot: the loop mutates the list
        content = self.turns.pop(0)
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return SimpleNamespace(content=content, stop_reason=stop)


NOW = datetime(2026, 11, 26, 6, 0, tzinfo=timezone.utc)
