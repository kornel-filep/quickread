# Implementation Plan: Audio digest read aloud by Amazon Polly

**Branch**: `claude/project-thread-yno8kj` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

New module `quickread/audio.py` (about 50 lines): `script()` turns a digest into plain text, `synthesize()`
starts a Polly asynchronous synthesis task that writes the MP3 straight into a new private S3 bucket and waits
(bounded) for it to complete, `url()` presigns a 1-hour GET. The daily run calls it between validation and
storing the digest, inside a try/except so audio can never stop the email. The email links to
`<web url>/digest/<day>`; the web API adds `audio_url` to a digest that has `audio`; the Digest page renders
`<audio controls>`.

## Technical Context

- **Polly**: `StartSpeechSynthesisTask` (async) because `SynthesizeSpeech` caps input at 3,000 billed
  characters and a digest can reach ~10,000. Async takes up to 100,000, writes to S3 itself (no bytes through
  Lambda), and returns the output URI at start. Engine `generative`, voice `Ruth`, `TextType=text`
  (untrusted article text is never parsed as SSML), `OutputFormat=mp3`.
- **Waiting**: poll `GetSpeechSynthesisTask` every 5 s for up to 4 minutes (daily Lambda timeout is 15
  minutes). Only `completed` sets `digest["audio"]`; `failed` or the deadline raises, and the run counts it.
- **Web URL in the email**: the daily Lambda cannot get the Function URL through its environment (the web
  Function URL depends on the `fn` resource that the daily function is part of, which would be a cycle), so it
  reads it once at run time with `lambda:GetFunctionUrlConfig` on `quickread-web` only.
- **Presigned URL host**: the S3 client uses the regional endpoint with virtual-host addressing, so the URL
  is `https://<bucket>.s3.eu-central-1.amazonaws.com/...` (the global endpoint can 307-redirect for new
  buckets, which breaks the signature). The web page's CSP gains `media-src` for exactly that host.
- **Presigning credentials**: the web Lambda role's session credentials; a URL stops working when they
  expire, which is at most the 1-hour expiry anyway once the page reloads.

## Constitution Check

- I Spec-driven: this spec, plan and tasks are in the PR.
- II Smallest change: one module, no new dependency (boto3 already has Polly), no config: voice, engine and
  wait are constants. One new bucket.
- III Serverless: Polly and S3, pay per use; idle cost is the stored MP3s only.
- IV OpenTofu: bucket, IAM and env in `infra/main.tf`; tofu test asserts the bucket is private.
- V Safety: plain-text synthesis of untrusted text; bucket private with public access blocked; IAM scoped to
  the bucket and the one function URL; the audio address only leaves the signed-in API; tests for the new
  branches.
- VI Observable: ADOT traces the Polly and S3 calls automatically (no manual span: no structure ADOT cannot
  see); new `AudioFailed` EMF metric on the run line and on the dashboard; no alarm (the email says so).
  No prompt, model or ranking change, so no golden-set change.

## Project Structure

`quickread/audio.py` (new), `quickread/daily.py`, `quickread/digest.py` (render link), `quickread/web.py`
(audio_url, CSP), `web/src/api.ts`, `web/src/pages/Digest.tsx`, `infra/main.tf`, `infra/observability.tf`
(dashboard), `infra/tests/plan.tftest.hcl`, `.checkov.yaml`, tests in `tests/test_audio.py`,
`tests/test_daily.py`, `tests/test_digest.py`, `tests/test_web.py`, `web/src/pages/Digest.test.tsx`,
`specs/006-observability-evals/contracts/telemetry.md`, README.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| S3 bucket `quickread-audio-*` | Polly async writes to S3; the code bucket is for build artifacts and is `force_destroy` | putting audio in the code bucket mixes data with artifacts CI recreates |
| `lambda:GetFunctionUrlConfig` call | the email needs the web URL and tofu cannot pass it without a cycle | splitting `fn` into two resources is a bigger infra change |
