"""The digest read aloud: Amazon Polly writes an MP3 into the audio bucket (specs/007-polly-audio-digest)."""

import functools
import os
import re
import time
from datetime import date
from urllib.parse import urlparse

import boto3
from botocore.config import Config

from quickread import collect, readers

VOICE, ENGINE = "Ruth", "generative"  # US English; generative voices are available in eu-central-1
WAIT_SECONDS, POLL_SECONDS = 360, 5  # ~9,000 characters of podcast (specs/008); 3,000 took 46 s live
URL_SECONDS = 900


def script(digest, day):
    """The digest read aloud (the fallback when there is no podcast): intro with the date, each pick, sign-off.

    Polly gets every script as plain text, never as SSML.
    """
    items = digest["items"]
    if digest.get("language") == "hu" or any(it.get("lang") == "hu" for it in items):
        raise ValueError("Narration requires verified English copy")
    d = date.fromisoformat(day)
    if not collect.english_audio(digest["intro"]):
        raise ValueError("Unverified English introduction")
    parts = [f"This is QuickRead for {d:%A, %B} {d.day}. {digest['intro']}"]
    for i, it in enumerate(items, 1):
        if not all(collect.english_audio(it.get(k, "")) for k in ("title", "summary", "change")):
            raise ValueError("Unverified English narration")
        source = f", from {it['source']}" if it.get("source") and collect.english_audio(it["source"]) else ""
        parts.append(f"Story {i} of {len(items)}: {it['title']}{source}. {it['summary']}")
        if it.get("change"):
            parts.append(it["change"])
    parts.append("That's all for today.")
    return "\n\n".join(parts)


def synthesize(text, day, polly=None):
    """Start a Polly task that reads `text` into an MP3 in the audio bucket, wait for it, return the object key.

    Raises when the task fails or does not finish within WAIT_SECONDS.
    """
    polly = polly or boto3.client("polly")
    task = polly.start_speech_synthesis_task(
        Text=text,
        TextType="text",
        OutputFormat="mp3",
        VoiceId=VOICE,
        Engine=ENGINE,
        LanguageCode="en-US",
        OutputS3BucketName=os.environ["AUDIO_BUCKET"],
        OutputS3KeyPrefix=f"audio/{readers.current()}/{day}/",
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


@functools.cache
def _signer(region):
    """One S3 client per region: a digest page signs up to 16 URLs (audio + pictures)."""
    return boto3.client(
        "s3", endpoint_url=f"https://s3.{region}.amazonaws.com", config=Config(s3={"addressing_style": "virtual"})
    )


def url(key):
    """A short-lived GET URL for an object in the audio bucket (the MP3 or a picture). Regional endpoint: the global
    one can redirect and break the signature."""
    if not re.fullmatch(rf"(audio|images)/{readers.current()}/\d{{4}}-\d\d-\d\d/[A-Za-z0-9._-]+\.(mp3|jpg|gif|webp|png)", key):
        raise PermissionError("Invalid media key")
    return _signer(os.environ["AWS_REGION"]).generate_presigned_url(
        "get_object", Params={"Bucket": os.environ["AUDIO_BUCKET"], "Key": key}, ExpiresIn=URL_SECONDS
    )
