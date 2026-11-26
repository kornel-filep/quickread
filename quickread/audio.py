"""The digest read aloud: Amazon Polly writes an MP3 into the audio bucket (specs/007-polly-audio-digest)."""

import os
import time
from datetime import date
from urllib.parse import urlparse

import boto3
from botocore.config import Config

VOICE, ENGINE = "Ruth", "generative"  # US English; generative voices are available in eu-central-1
WAIT_SECONDS, POLL_SECONDS = 240, 5
URL_SECONDS = 3600


def script(digest, day):
    """Plain text for Polly: intro with the date, each pick, sign-off. Read as text, never as SSML."""
    items = digest["items"]
    d = date.fromisoformat(day)
    parts = [f"This is QuickRead for {d:%A, %B} {d.day}. {digest['intro']}"]
    for i, it in enumerate(items, 1):
        source = f", from {it['source']}" if it.get("source") else ""
        parts.append(f"Story {i} of {len(items)}: {it['title']}{source}. {it['summary']}")
    parts.append("That's all for today.")
    return "\n\n".join(parts)


def synthesize(digest, day, polly=None):
    """Start a Polly task that writes the MP3 to the audio bucket, wait for it, return the object key.

    Raises when the task fails or does not finish within WAIT_SECONDS.
    """
    polly = polly or boto3.client("polly")
    task = polly.start_speech_synthesis_task(
        Text=script(digest, day),
        TextType="text",
        OutputFormat="mp3",
        VoiceId=VOICE,
        Engine=ENGINE,
        LanguageCode="en-US",
        OutputS3BucketName=os.environ["AUDIO_BUCKET"],
        OutputS3KeyPrefix=f"audio/{day}/",
    )["SynthesisTask"]
    deadline = time.monotonic() + WAIT_SECONDS
    while task["TaskStatus"] not in ("completed", "failed"):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Polly task {task['TaskId']} still {task['TaskStatus']} after {WAIT_SECONDS}s")
        time.sleep(POLL_SECONDS)
        task = polly.get_speech_synthesis_task(TaskId=task["TaskId"])["SynthesisTask"]
    if task["TaskStatus"] == "failed":
        raise RuntimeError(f"Polly task failed: {task.get('TaskStatusReason', '')[:200]}")
    return urlparse(task["OutputUri"]).path.split("/", 2)[2]  # https://s3.<region>.amazonaws.com/<bucket>/<key>


def bucket_origin():
    """The host presigned URLs point at (regional, virtual-hosted), for the web page's CSP."""
    return f"https://{os.environ['AUDIO_BUCKET']}.s3.{os.environ['AWS_REGION']}.amazonaws.com"


def url(key):
    """A 1-hour GET URL for the MP3. Regional endpoint: the global one can redirect and break the signature."""
    s3 = boto3.client(
        "s3",
        endpoint_url=f"https://s3.{os.environ['AWS_REGION']}.amazonaws.com",
        config=Config(s3={"addressing_style": "virtual"}),
    )
    return s3.generate_presigned_url(
        "get_object", Params={"Bucket": os.environ["AUDIO_BUCKET"], "Key": key}, ExpiresIn=URL_SECONDS
    )


def web_url():
    """The web view's Function URL (ends with '/'). Read at run time: tofu cannot pass it to the daily Lambda."""
    return boto3.client("lambda").get_function_url_config(FunctionName="quickread-web")["FunctionUrl"]
