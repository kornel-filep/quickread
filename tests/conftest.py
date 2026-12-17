import hashlib
import io
import json
import math
import re
import threading
import time
from datetime import UTC, datetime

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.session import get_session
from botocore.validate import validate_parameters
from moto import mock_aws

from quickread import accounts, readers


@pytest.fixture(autouse=True)
def reader():
    with readers.scope("a" * 32):
        yield


EMAIL = "owner@example.com"
SENDER = "quickread@quickread.example"


@pytest.fixture(autouse=True)
def no_prompt_cache(monkeypatch):
    """Model requests in tests carry no cache points unless a test turns them on (specs/022-prompt-caching tests)."""
    from quickread import agents

    monkeypatch.setattr(agents, "CACHE", False)


# ---- fake semantic memory (moto has no S3 Vectors): bag-of-words embeddings and an in-memory index


def bow_embed(text, dim=64):
    """Deterministic stand-in for Titan: hashed word counts, normalized. Same words -> distance 0."""
    v = [0.0] * dim
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1  # noqa: S324 - a bucket index, not security
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FakeBedrock:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def invoke_model(self, modelId, body, **kw):
        self.calls += 1
        if self.fail:
            raise TimeoutError("bedrock down")
        return {"body": io.BytesIO(json.dumps({"embedding": bow_embed(json.loads(body)["inputText"])}).encode())}


class FakeVectors:
    """In-memory S3 Vectors index: put_vectors and query_vectors with a sent_at >= filter and cosine distances."""

    def __init__(self, fail=False):
        self.fail, self.items = fail, {}

    def put_vectors(self, vectorBucketName, indexName, vectors):
        if self.fail:
            raise TimeoutError("s3vectors down")
        self.items.update({v["key"]: v for v in vectors})

    def list_vectors(self, **kw):
        if self.fail:
            raise TimeoutError("s3vectors down")
        return {"vectors": list(self.items.values())}

    def delete_vectors(self, keys, **kw):
        for key in keys:
            self.items.pop(key, None)

    def query_vectors(self, queryVector, topK, filter, **kw):
        if self.fail:
            raise TimeoutError("s3vectors down")
        q, since = queryVector["float32"], filter["$and"][1]["sent_at"]["$gte"]
        hits = [
            {
                "key": k,
                "distance": 1 - sum(a * b for a, b in zip(q, v["data"]["float32"], strict=True)),
                "metadata": v["metadata"],
            }
            for k, v in self.items.items()
            if v["metadata"]["sent_at"] >= since and v["metadata"].get("reader") == filter["$and"][0]["reader"]["$eq"]
        ]
        return {"vectors": sorted(hits, key=lambda h: h["distance"])[:topK]}

    def age(self, days):
        """Pretend every stored story was sent `days` earlier."""
        for v in self.items.values():
            v["metadata"]["sent_at"] -= days * 86400


@pytest.fixture
def fake_memory(monkeypatch):
    from quickread import memory

    bedrock, vectors = FakeBedrock(), FakeVectors()
    monkeypatch.setattr(memory, "_bedrock", lambda: bedrock)
    monkeypatch.setattr(memory, "_vectors", lambda: vectors)
    monkeypatch.setenv("MEMORY_BUCKET", "quickread-memory")
    return bedrock, vectors


@pytest.fixture
def aws(monkeypatch, fake_memory):
    """Moto-backed table, SES identity and web secret; fake credentials so nothing real is touched."""
    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "eu-central-1",
        "AWS_REGION": "eu-central-1",
        "TABLE_NAME": "quickread",
        "EMAIL": EMAIL,
        "SENDER": SENDER,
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
        # moto does not implement DescribeTable.TableId.
        monkeypatch.setattr(accounts, "table_id", lambda: "fixture-table")
        accounts.table().put_item(Item={"pk": "CONTROL", "sk": "migration", "table_id": "fixture-table", "verified": True})
        boto3.client("ses").verify_email_identity(EmailAddress=EMAIL)
        boto3.client("ses").verify_domain_identity(Domain=SENDER.split("@")[1])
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


@pytest.fixture
def ledger_bucket(aws, monkeypatch):
    """A moto bucket for the quality ledger (specs/009); returns records(suite) -> every record written for it."""
    boto3.client("s3").create_bucket(Bucket="ledger", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    monkeypatch.setenv("LEDGER_BUCKET", "ledger")
    monkeypatch.setenv("GIT_SHA", "abc1234")

    def records(suite):
        s3 = boto3.client("s3")
        keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="ledger", Prefix=f"ledger/suite={suite}/").get("Contents", []))
        return [json.loads(line) for k in keys for line in s3.get_object(Bucket="ledger", Key=k)["Body"].read().splitlines()]

    return records


# ---- fake AgentCore Evaluate (specs/023-agentcore-evaluations)

AGENTCORE_MODEL = get_session().get_service_model("bedrock-agentcore")
EVALUATE, START_REC, GET_REC = (
    AGENTCORE_MODEL.operation_model(op) for op in ("Evaluate", "StartRecommendation", "GetRecommendation")
)


class FakeAgentCore:
    """Evaluate as the service model shapes it: each request is validated, each answer too (one result per target)."""

    def __init__(self, value=1.0, fail=None, delay=0.0, omit=(), **extra):
        self.value, self.fail, self.delay, self.omit, self.extra = value, fail, delay, omit, extra
        self.requests, self.lock = [], threading.Lock()

    def evaluate(self, **req):
        validate_parameters(req, EVALUATE.input_shape)
        with self.lock:
            self.requests.append(req)
        time.sleep(self.delay)
        if self.fail:
            raise self.fail
        target = req.get("evaluationTarget", {})
        ids = [("traceId", t) for t in target.get("traceIds", [])] + [("spanId", s) for s in target.get("spanIds", [])] or [
            (None, None)
        ]
        session = req["evaluationInput"]["sessionSpans"][0]["attributes"]["session.id"]
        value = self.value(req) if callable(self.value) else self.value
        results = [{"evaluatorArn": f"arn:aws:bedrock-agentcore:::evaluator/{req['evaluatorId']}", "evaluatorId": req["evaluatorId"],
                    "evaluatorName": req["evaluatorId"][:48], "context": {"spanContext": {"sessionId": session, **({k: v} if k else {})}},
                    "value": value, "label": "Yes" if value >= 1 else "No", "explanation": f"because {k or 'session'}",
                    "tokenUsage": {"inputTokens": 100, "outputTokens": 10, "totalTokens": 110}, **self.extra}
                   for k, v in ids]  # fmt: skip
        answer = {"evaluationResults": [{k: v for k, v in r.items() if k not in self.omit} for r in results]}
        validate_parameters(answer, EVALUATE.output_shape)
        return answer


class FakeOptimizer(FakeAgentCore):
    """FakeAgentCore plus StartRecommendation and GetRecommendation (specs/024-agentcore-optimization), requests and
    answers validated against the service model. Each poll answers the next entry of `polls` (the last one repeats): a
    status, a (status, systemPromptRecommendationResult) pair, or an exception to raise."""

    DONE = ("COMPLETED", {"recommendedSystemPrompt": "A better prompt.", "explanation": "Summaries added context."})

    def __init__(self, polls=(DONE,), start_fail=None, **kw):
        super().__init__(**kw)
        self.polls, self.start_fail, self.started, self.gets = list(polls), start_fail, [], []

    def _answer(self, status, result=None):
        when = datetime(2026, 11, 30, tzinfo=UTC)
        req = self.started[-1]
        return {"recommendationId": "rec-0123456789", "name": req["name"], "type": req["type"], "status": status,
                "recommendationArn": "arn:aws:bedrock-agentcore:eu-central-1:123456789012:recommendation/rec-0123456789",
                "recommendationConfig": req["recommendationConfig"], "createdAt": when, "updatedAt": when,
                **({"recommendationResult": {"systemPromptRecommendationResult": result}} if result else {})}  # fmt: skip

    def start_recommendation(self, **req):
        validate_parameters(req, START_REC.input_shape)
        self.started.append(req)
        if self.start_fail:
            raise self.start_fail
        answer = self._answer("PENDING")
        validate_parameters(answer, START_REC.output_shape)
        return answer

    def get_recommendation(self, **req):
        validate_parameters(req, GET_REC.input_shape)
        self.gets.append(req)
        poll = self.polls[min(len(self.gets), len(self.polls)) - 1]
        if isinstance(poll, Exception):
            raise poll
        answer = self._answer(*poll) if isinstance(poll, tuple) else self._answer(poll)
        validate_parameters(answer, GET_REC.output_shape)
        return answer


POOL = "eu-central-1_testing"
APP = "testingclient"
PASSWORD = "eight random words in a safe test password"
OWNER = "a" * 32
ALICE = "b" * 32


class Pool:
    model = get_session().get_service_model("cognito-idp")

    def __init__(self):
        self.passwords = {uid: accounts.provider_password(PASSWORD) for uid in (OWNER, ALICE)}
        self.mfa = {OWNER}

    def __getattr__(self, attr):
        operation = self.model.operation_model("".join(w.title() for w in attr.split("_")).replace("Mfa", "MFA"))

        def call(**kw):
            validate_parameters(kw, operation.input_shape)
            uid = kw.get("Username") or kw.get("AuthParameters", {}).get("USERNAME")
            if attr == "describe_user_pool_client":
                return {"UserPoolClient": {"ClientSecret": "test-client-secret"}}
            if attr == "admin_initiate_auth":
                if self.passwords.get(uid) != kw["AuthParameters"]["PASSWORD"]:
                    raise ClientError({"Error": {"Code": "NotAuthorizedException"}}, attr)
                if uid in self.mfa:
                    return {"ChallengeName": "SOFTWARE_TOKEN_MFA", "Session": "challenge-" + uid}
                return {"AuthenticationResult": {"AccessToken": "access-" + uid}}
            if attr == "admin_respond_to_auth_challenge":
                if kw["ChallengeResponses"]["SOFTWARE_TOKEN_MFA_CODE"] != "123456":
                    raise ClientError({"Error": {"Code": "CodeMismatchException"}}, attr)
                return {"AuthenticationResult": {"AccessToken": "access-" + kw["ChallengeResponses"]["USERNAME"]}}
            if attr in ("admin_delete_user", "admin_get_user"):
                if uid not in self.passwords:
                    raise ClientError({"Error": {"Code": "UserNotFoundException"}}, attr)
                if attr == "admin_delete_user":
                    del self.passwords[uid]
                    return {}
                return {
                    "Enabled": True,
                    "UserMFASettingList": ["SOFTWARE_TOKEN_MFA"] if uid in self.mfa else [],
                    "UserStatus": "CONFIRMED" if self.passwords[uid] else "FORCE_CHANGE_PASSWORD",
                }
            if attr == "admin_create_user":
                assert kw["MessageAction"] == "SUPPRESS"
                if uid in self.passwords:
                    raise ClientError({"Error": {"Code": "UsernameExistsException"}}, attr)
                self.passwords[uid] = None
                return {"User": {"Username": uid}}
            if attr == "admin_set_user_password":
                assert kw["Permanent"] and re.fullmatch(r"\S{1,256}", kw["Password"])
                self.passwords[uid] = kw["Password"]
                return {}
            if attr == "associate_software_token":
                return {"SecretCode": "BASE32SETUP"}
            if attr == "verify_software_token":
                if kw["UserCode"] != "888888":
                    raise ClientError({"Error": {"Code": "CodeMismatchException"}}, attr)
                return {"Status": "SUCCESS"}
            if attr == "admin_set_user_mfa_preference":
                if kw["SoftwareTokenMfaSettings"]["Enabled"]:
                    self.mfa.add(uid)
                else:
                    self.mfa.discard(uid)
                return {}
            raise AssertionError(attr)

        return call


@pytest.fixture
def pool(aws, monkeypatch):
    monkeypatch.setenv("USER_POOL", POOL)
    monkeypatch.setenv("CLIENT_ID", APP)
    fake = Pool()
    monkeypatch.setattr(accounts, "cognito", lambda: fake)
    for uid, email in [(OWNER, "owner@example.com"), (ALICE, "alice@example.com")]:
        account = accounts.new(uid, email, "Name", "en")
        account.update(ready=True, admin=uid == OWNER, mfa=uid == OWNER)
        accounts.create(account)
    return fake


@pytest.fixture
def media(aws, monkeypatch):
    s3 = boto3.client("s3")
    monkeypatch.setenv("AUDIO_BUCKET", "private-media")
    s3.create_bucket(Bucket="private-media", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    s3.put_bucket_versioning(Bucket="private-media", VersioningConfiguration={"Status": "Enabled"})
    return s3
