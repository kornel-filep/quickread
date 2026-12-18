"""Telemetry (specs/006-observability-evals/contracts/telemetry.md): agent and tool spans."""

import pytest
from botocore.exceptions import ClientError
from conftest import FakeLLM, text, tool
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from quickread import agents

CANDS = [{"url": "https://a.example/1", "title": "Rust 2.0", "source": "f", "published": None, "excerpt": "Rust news"}]
TOPICS = [{"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 2}]
GOOD = {"intro": "Today", "items": [{"id": 0, "summary": "Shipped.", "reason": "Rust.", "topic": "Rust"}]}

_exporter = InMemorySpanExporter()
_provider = TracerProvider()
_provider.add_span_processor(SimpleSpanProcessor(_exporter))
trace.set_tracer_provider(_provider)  # once per process; ADOT does this in the deployed runtime


@pytest.fixture
def spans():
    _exporter.clear()
    yield lambda: {s.name: s for s in _exporter.get_finished_spans()}


class MeteredLLM(FakeLLM):
    """FakeLLM that also reports token usage, as Bedrock Converse does."""

    def converse(self, **kw):
        return {**super().converse(**kw), "usage": {"inputTokens": 100, "outputTokens": 20}}


def test_agent_and_tool_spans_follow_genai_conventions(spans):
    llm = MeteredLLM([[tool("read_article", id=777)], [tool("submit_digest", _id="t2", **GOOD)], [text("ok")]])

    assert agents.run_digest_agent(CANDS, TOPICS, llm, session_id="daily-2026-11-26-x")["digest"]

    got = spans()
    agent, failed, ok = got["invoke_agent digest"], got["execute_tool read_article"], got["execute_tool submit_digest"]
    assert agent.attributes["gen_ai.operation.name"] == "invoke_agent"
    assert agent.attributes["gen_ai.agent.name"] == "digest"
    assert agent.attributes["gen_ai.provider.name"] == "aws.bedrock"
    assert agent.attributes["gen_ai.request.model"] == agents.MODEL
    assert "session.id" not in agent.attributes
    assert (agent.attributes["gen_ai.usage.input_tokens"], agent.attributes["gen_ai.usage.output_tokens"]) == (300, 60)
    assert agent.attributes["quickread.agent.turns"] == 3
    assert agent.status.status_code != StatusCode.ERROR
    for s in (failed, ok):
        assert s.parent.span_id == agent.context.span_id and s.context.trace_id == agent.context.trace_id
        assert s.attributes["gen_ai.operation.name"] == "execute_tool"
        assert s.attributes["gen_ai.tool.type"] == "function"
    assert all("gen_ai.tool.call.id" not in s.attributes for s in (failed, ok))
    assert failed.status.status_code == StatusCode.ERROR and failed.status.description == "ToolFail"
    assert failed.attributes["error.type"] == "ToolFail"
    assert ok.status.status_code != StatusCode.ERROR


def test_failed_run_marks_the_agent_span(spans):
    with pytest.raises(agents.AgentError):
        agents.run(MeteredLLM([[text("partial")]], stop="max_tokens"), "s", [], {}, agent="topics")

    agent = spans()["invoke_agent topics"]
    assert agent.status.status_code == StatusCode.ERROR
    assert agent.attributes["gen_ai.usage.output_tokens"] == 20 and "session.id" not in agent.attributes


def test_claude_agent_span_names_the_anthropic_provider(spans, monkeypatch):
    class Claude:  # stands in for the Anthropic SDK client (specs/013-claude-provider)
        beta = messages = None

        def create(self, **kw):
            class Raw:
                def to_dict(self):
                    return {
                        "content": [{"type": "text", "text": "hi"}],
                        "stop_reason": "end_turn",
                        "usage": {"input_tokens": 7, "output_tokens": 3},
                    }

            return Raw()

    fake = Claude()
    fake.beta = fake.messages = fake
    monkeypatch.setattr(agents.claude, "_client", fake)
    monkeypatch.setattr(agents, "MODEL", "claude-haiku-5-5")

    assert agents.run(MeteredLLM([]), "s", [{"role": "user", "content": [text("q")]}], {}, agent="topics") == "hi"

    agent = spans()["invoke_agent topics"]
    assert (
        agent.attributes["gen_ai.provider.name"] == "anthropic" and agent.attributes["gen_ai.request.model"] == "claude-haiku-5-5"
    )
    assert (agent.attributes["gen_ai.usage.input_tokens"], agent.attributes["gen_ai.usage.output_tokens"]) == (7, 3)


def test_agent_span_counts_cached_tokens_and_refused_marks(spans, monkeypatch):  # specs/022-prompt-caching
    class Cached(FakeLLM):
        refuse = True

        def converse(self, **kw):
            if self.refuse and "cachePoint" in str(kw):  # the first marked call is refused, then the run goes unmarked
                self.refuse = False
                raise ClientError({"Error": {"Code": "ValidationException", "Message": "no"}}, "Converse")
            usage = {"inputTokens": 100, "outputTokens": 20, "cacheReadInputTokens": 900, "cacheWriteInputTokens": 50}
            return {**super().converse(**kw), "usage": usage}

    monkeypatch.setattr(agents, "CACHE", True)
    agents.run(Cached([[tool("t")], [text("ok")]]), "s", [{"role": "user", "content": [text("q")]}],
               {"t": ("", {}, lambda: "x")}, agent="topics")  # fmt: skip

    agent = spans()["invoke_agent topics"]
    assert agent.attributes["gen_ai.usage.input_tokens"] == 2 * (100 + 900 + 50)  # all input, cached included
    assert agent.attributes["gen_ai.usage.cache_read.input_tokens"] == 1800
    assert agent.attributes["gen_ai.usage.cache_creation.input_tokens"] == 100
    refused = [e for e in agent.events if e.name == "prompt_cache_refused"]
    assert len(refused) == 1 and refused[0].attributes["error.type"] == "ClientError"


def test_luna_spans_exclude_messages_and_provider_errors(spans, monkeypatch):
    from quickread import openai

    def fail(**kw):
        raise ValueError("private response")

    monkeypatch.setattr(openai, "request", fail)
    with pytest.raises(RuntimeError, match="OpenAI request failed"):
        agents.run(None, "private prompt", [], {}, model="gpt-6-luna")
    got = spans()
    for name in ("invoke_agent agent", "chat gpt-6-luna"):
        assert got[name].attributes["gen_ai.provider.name"] == "openai"
        assert "private" not in got[name].to_json()


def test_tool_errors_cannot_copy_private_values_into_spans_or_logs(spans, caplog):
    llm = MeteredLLM([[tool("unknown-private-marker", _id="private-marker")], [text("done")]])
    agents.run(llm, "s", [], {"safe": ("safe", {"type": "object"}, lambda: None)})
    assert "private-marker" not in caplog.text + "".join(s.to_json() for s in spans().values())


@pytest.fixture
def sdk_spans(spans):
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor

    instrumentor = BotocoreInstrumentor()
    instrumentor.instrument(tracer_provider=_provider)
    try:
        yield spans
    finally:
        instrumentor.uninstrument()


@pytest.mark.parametrize("service", ["ses", "sesv2", "cognito-idp"])
def test_account_error_traces_keep_the_operation_and_code_without_identity(aws, sdk_spans, monkeypatch, service):
    import boto3
    from botocore.stub import Stubber

    from quickread import accounts, digest, mail

    marker = "private-reader@example.com"
    client = boto3.client(service)
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: client)
    operation, call = {
        "ses": ("send_email", lambda: digest.send(marker, "issue", "body", "body")),
        "sesv2": ("get_email_identity", lambda: mail.identity(mail.directory(), marker)),
        "cognito-idp": (
            "admin_get_user",
            lambda: accounts.cognito().admin_get_user(UserPoolId="eu-central-1_example", Username=marker),
        ),
    }[service]
    with Stubber(client) as stub:
        stub.add_client_error(operation, "AccessDenied", "Denied on identity/" + marker, http_status_code=403)
        with pytest.raises(ClientError, match="AccessDenied"):
            call()
    [span] = sdk_spans().values()
    assert span.attributes["rpc.method"] == client.meta.method_to_api_mapping[operation]
    assert "AccessDenied" in span.to_json()
    assert marker not in span.to_json()


def test_ses_transport_trace_omits_recipient_in_request_url(aws, sdk_spans, monkeypatch):
    from botocore.exceptions import EndpointConnectionError

    from quickread import mail

    client = mail.directory()

    def fail(model, request):
        raise EndpointConnectionError(endpoint_url=request["url"])

    monkeypatch.setattr(client._endpoint, "make_request", fail)
    with pytest.raises(RuntimeError, match="EndpointConnectionError"):
        mail.identity(client, "private-reader@example.com")
    [span] = sdk_spans().values()
    assert "private-reader" not in span.to_json()
    assert "EndpointConnectionError" in span.to_json()
