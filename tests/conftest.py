import json
from datetime import UTC, datetime

import boto3
import pytest
from moto import mock_aws

EMAIL = "owner@example.com"


@pytest.fixture
def aws(monkeypatch):
    """Moto-backed table, SES identity and web secret; fake credentials so nothing real is touched."""
    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "eu-central-1",
        "AWS_REGION": "eu-central-1",
        "TABLE_NAME": "quickread",
        "EMAIL": EMAIL,
        "WEB_SECRET_ID": "quickread/web",
        "AGENT_RUNTIME_ARN": "arn:aws:bedrock-agentcore:eu-central-1:1:runtime/x",
        "FEEDS": json.dumps(["https://feeds.example/tech.xml", "https://feeds.example/space.xml"]),
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="quickread",
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"}],
        )
        boto3.client("ses").verify_email_identity(EmailAddress=EMAIL)
        boto3.client("secretsmanager").create_secret(
            Name="quickread/web", SecretString=json.dumps({"password": "correct horse battery staple", "cookie_key": "k" * 32})
        )
        import quickread.web

        quickread.web._secret = None
        yield


def sent_emails():
    from moto.ses.models import ses_backends

    return ses_backends["123456789012"]["eu-central-1"].sent_messages


# ---- fake Bedrock Converse client: plays back scripted turns, records requests


def text(t):
    return {"text": t}


def tool(tool_name, _id="t1", **inp):
    return {"toolUse": {"toolUseId": _id, "name": tool_name, "input": inp}}


def result_text(r):
    return r["toolResult"]["content"][0]["text"]


class FakeLLM:
    def __init__(self, turns, stop=None, flag=(), ungrounded=()):
        self.turns = list(turns)  # each turn: list of content blocks
        self.stop = stop
        self.requests = []
        self.flag, self.ungrounded, self.guard_calls = flag, ungrounded, []  # fake guardrail: substrings that trip it

    def apply_guardrail(self, **kw):
        self.guard_calls.append(kw)
        texts = [c["text"]["text"] for c in kw["content"]]
        if kw["source"] == "INPUT":
            return {"action": "GUARDRAIL_INTERVENED" if any(f in texts[0] for f in self.flag) else "NONE", "assessments": []}
        hit = any(u in texts[-1] for u in self.ungrounded)
        grounding = {
            "type": "GROUNDING",
            "threshold": 0.7,
            "score": 0.31 if hit else 0.93,
            "action": "BLOCKED" if hit else "NONE",
        }
        return {
            "action": "GUARDRAIL_INTERVENED" if hit else "NONE",
            "assessments": [{"contextualGroundingPolicy": {"filters": [grounding]}}],
        }

    def converse(self, **kw):
        self.requests.append({**kw, "messages": list(kw.get("messages", []))})  # snapshot: the loop mutates the list
        content = self.turns.pop(0)
        stop = self.stop or ("tool_use" if any("toolUse" in b for b in content) else "end_turn")
        return {"output": {"message": {"role": "assistant", "content": content}}, "stopReason": stop}


NOW = datetime(2026, 11, 26, 6, 0, tzinfo=UTC)


@pytest.fixture
def guardrail(monkeypatch):
    monkeypatch.setenv("GUARDRAIL_ID", "gr-test")
