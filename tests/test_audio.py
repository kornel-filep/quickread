import pytest

from quickread import audio

DIGEST = {
    "intro": "Two things today.",
    "items": [
        {"title": "Rust 2.0", "source": "Rust Blog", "summary": "It ships.", "url": "https://a.example/1"},
        {"title": "<speak>Hi</speak>", "source": "", "summary": "Plain text.", "url": "https://a.example/2"},
    ],
}


def test_script_reads_intro_each_pick_in_order_and_sign_off():
    text = audio.script(DIGEST, "2026-11-26")
    assert text.startswith("This is QuickRead for Thursday, November 26. Two things today.")
    assert text.index("Story 1 of 2: Rust 2.0, from Rust Blog. It ships.") < text.index("Story 2 of 2: <speak>Hi</speak>. Plain")
    assert text.endswith("That's all for today.")


class FakePolly:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.started = None

    def _task(self):
        return {"SynthesisTask": {"TaskId": "t1", "TaskStatus": self.statuses.pop(0), "TaskStatusReason": "voice busy",
                                  "OutputUri": "https://s3.eu-central-1.amazonaws.com/qr-audio/audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3"}}  # fmt: skip

    def start_speech_synthesis_task(self, **kw):
        self.started = kw
        return self._task()

    def get_speech_synthesis_task(self, TaskId):
        return self._task()


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setattr(audio, "POLL_SECONDS", 0)


def test_synthesize_waits_for_completion_and_returns_key(env):
    polly = FakePolly(["scheduled", "inProgress", "completed"])
    assert audio.synthesize("The episode.", "2026-11-26", polly) == "audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3"
    kw = polly.started
    assert (
        kw["TextType"] == "text"
        and kw["OutputS3BucketName"] == "qr-audio"
        and kw["OutputS3KeyPrefix"] == "audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/"
    )
    assert kw["Text"] == "The episode." and not polly.statuses


def test_synthesize_raises_on_failed_task(env):
    with pytest.raises(RuntimeError, match="voice busy"):
        audio.synthesize("x", "2026-11-26", FakePolly(["scheduled", "failed"]))


def test_synthesize_gives_up_after_the_deadline(env, monkeypatch):
    monkeypatch.setattr(audio, "WAIT_SECONDS", -1)
    with pytest.raises(TimeoutError):
        audio.synthesize("x", "2026-11-26", FakePolly(["inProgress"] * 3))


def test_url_is_regional_and_short_lived(aws, monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "qr-audio")
    u = audio.url("audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3")
    assert (
        u.startswith(audio.bucket_origin() + "/audio/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/2026-11-26/t1.mp3?")
        and "X-Amz-Expires=900" in u
    )


@pytest.mark.parametrize("verdict", ["NO", "YES and no", None, "YES"])
def test_verify_whole_script_before_polly(env, monkeypatch, verdict):
    from types import SimpleNamespace

    speech = "Story one. Update · News: Sok szeretettel koszontunk."

    def converse(**request):
        assert request["inferenceConfig"]["maxTokens"] == 1
        assert request["modelId"] == "eu.amazon.nova-pro-v1:0"
        assert speech in request["messages"][0]["content"][0]["text"]
        content = [{"text": verdict}] if verdict else []
        return {"output": {"message": {"content": content}}, "usage": {"inputTokens": 1000, "outputTokens": 1}}

    def client(service, **opts):
        assert service == "bedrock-runtime" and opts["config"].retries["total_max_attempts"] == 1
        return SimpleNamespace(converse=converse)

    monkeypatch.setattr(audio.boto3, "client", client)
    if verdict == "YES":
        assert audio.verify_speech(speech) > 0
    else:
        with pytest.raises(ValueError):
            audio.verify_speech(speech)
