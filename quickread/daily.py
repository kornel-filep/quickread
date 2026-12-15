"""Daily run (Lambda): collect -> rank -> drop repeat stories -> digest agent -> validate -> store -> email -> remember."""

import json
import logging
import os
import time
import uuid

from quickread import (
    agents,
    audio,
    collect,
    digest as dg,
    feedback,
    images,
    ledger,
    memory,
    obs,
    podcast,
    rank,
    stories,
    topics as store,
    web,
)
from quickread.digest import today

log = logging.getLogger()
log.setLevel(logging.INFO)


def rating_links(day):
    """link(item, rating) -> signed rating URL, or None when it cannot be built: the email goes out anyway (FR-010)."""
    try:
        base, key = feedback.web_url(), web.secret()["cookie_key"]
    except Exception as e:  # noqa: BLE001 - never lose the digest email over its rating links
        log.warning("no rating links today: %s", type(e).__name__)
        return None
    return lambda item, rating: f"{base.rstrip('/')}/rate/{day}/{item}/{rating}/{feedback.sig(key, day, item, rating)}"


PODCAST_START_SECONDS, PODCAST_TIMEOUT = 240, 240  # with Polly's 360 s wait, the run stays under the 900 s timeout


USAGE = {"InputTokens": ("in", "cache_read", "cache_write"), "CacheReadTokens": ("cache_read",),
         "CacheWriteTokens": ("cache_write",), "OutputTokens": ("out",)}  # fmt: skip


def agent_usage(agent, answer):
    """`{agent}InputTokens` ... `{agent}CostUsd` from a runtime answer's `usage` (specs/022-prompt-caching data-model.md):
    zeros when the agent was not called, the call failed or the usage block is odd. Never raises."""
    try:
        u = answer.get("usage") or {}
        models = list((u.get("tokens") or {}).values())
        counts = {agent + k: sum(int(m.get(b) or 0) for m in models for b in bs) for k, bs in USAGE.items()}
        return {**counts, agent + "CostUsd": round(float(u.get("cost_usd") or 0), 4)}
    except Exception:  # noqa: BLE001 - telemetry never fails a run
        return {agent + k: 0 for k in [*USAGE, "CostUsd"]}


def episode(day, digest, topics, run_started):
    """-> (text for Polly, titles it covers, fell back, the podcast agent's answer or {} when it was not called). The
    podcast agent's deep dive (specs/008-podcast-deep-dive), or the digest read aloud when the digest is a fallback, the
    run is already slow, or the podcast fails."""
    if digest["fallback"] or time.monotonic() - run_started > PODCAST_START_SECONDS:
        return audio.script(digest, day), [], True, {}
    answer = {}
    try:
        answer = agents.invoke_runtime(
            {"agent": "podcast", "items": digest["items"], "topics": topics}, f"podcast-{day}-{uuid.uuid4()}", PODCAST_TIMEOUT
        )
        # The runtime checked the numbers against the articles; the Lambda re-checks everything else.
        script, problems = podcast.validate(answer.get("podcast"), digest["items"], topics)
        if script is None:
            raise ValueError("; ".join(problems if answer.get("podcast") else [answer.get("error") or "no podcast"]))
        changes = {it["url"]: it["change"] for it in digest["items"] if it.get("change")}
        for segment in script["segments"]:
            if segment["url"] in changes:
                segment["script"] = changes[segment["url"]] + " " + segment["script"]
        if changes:
            script, problems = podcast.validate(script, digest["items"], topics)
            if script is None:
                raise ValueError("; ".join(problems))
    except Exception as e:  # noqa: BLE001 - the digest read aloud is still worth sending
        log.exception("podcast failed; reading the digest instead")
        answer = answer or {"error": f"{type(e).__name__}: {e}"}  # the runtime call itself failed
        return audio.script(digest, day), [], True, answer
    finally:
        tags = {"model_id": agents.MODEL, "prompt_hash": ledger.prompt_hash(agents.PODCAST_SYSTEM)}
        ledger.write("podcast_check", day, ledger.attempts("podcast", answer, **tags))
    return podcast.text(script, day), [s["title"] for s in script["segments"]], False, answer


def handler(event=None, context=None):
    day = today()
    try:
        return run(day)
    except Exception as e:
        log.exception("daily run failed")
        ledger.write(
            "run", day, [{"subject": "daily", "passed": False, "codes": ["error"], "detail": f"{type(e).__name__}: {e}"}]
        )
        dg.send(*dg.notice(f"QuickRead {day}: digest failed", f"Today's QuickRead run failed: {type(e).__name__}: {e}"))
        raise


def run(day):
    run_started = time.monotonic()
    if dg.get(day):
        return {"status": "already sent", "day": day}
    topics = store.list_topics()
    if not any(t["kind"] == "interest" for t in topics):
        dg.send(
            *dg.notice(
                f"QuickRead {day}: no topics yet",
                "You have no interest topics yet. Open the QuickRead web page and tell the assistant what you want to read about.",
            )
        )
        return {"status": "no topics", "day": day}

    items, errors = collect.collect(json.loads(os.environ["FEEDS"]))
    sent = dg.already_sent([i["url"] for i in items])
    limit = int(os.environ.get("MAX_CANDIDATES", "40"))
    stats = dict.fromkeys(
        ["Repeats", "MemoryErrors", "StoryErrors", "StoryCostUsd", "StoryTokens", "Update", "Correction", "Conflicting reports"],
        0,
    )
    started = time.monotonic()
    try:
        candidates, vectors = stories.prepare(items, sent, day, topics, limit, stats)
    except Exception:  # noqa: BLE001 - retain ordinary digest eligibility if history fails
        log.exception("Story history unavailable")
        stats["StoryErrors"] += 1
        candidates = rank.rank([i for i in items if i["url"] not in sent], topics, limit=limit)
        vectors = {}
    stats["StorySeconds"] = round(time.monotonic() - started, 3)
    memory_errors = stats.pop("MemoryErrors") + stats["StoryErrors"]
    log.info(
        "collected=%d already_sent=%d repeats=%d candidates=%d feed_errors=%s memory_errors=%d",
        len(items), len(sent), stats["Repeats"], len(candidates), errors, memory_errors,
    )  # fmt: skip

    agent_seconds, answer, blocked = 0.0, {}, []
    if not candidates:
        digest = {"intro": "Nothing new matched your topics today.", "items": [], "fallback": False}
    else:
        started = time.monotonic()
        try:
            # runtimeSessionId must be at least 33 characters
            answer = agents.invoke_runtime(
                {"agent": "digest", "candidates": candidates, "topics": topics}, f"daily-{day}-{uuid.uuid4()}"
            )
        except Exception as e:  # noqa: BLE001 - the owner still gets the fallback email (FR-008)
            log.exception("digest agent call failed")
            answer = {"digest": None, "error": f"{type(e).__name__}: {e}"}
        agent_seconds = time.monotonic() - started
        tags = {"model_id": agents.MODEL, "prompt_hash": ledger.prompt_hash(agents.DIGEST_SYSTEM)}
        ledger.write("digest_check", day, ledger.attempts("digest", answer, **tags))
        blocked = answer.get("blocked") or []  # specs/007-bedrock-guardrails: never resurface these in the fallback
        digest, problems = (
            dg.validate(answer.get("digest"), candidates, topics)
            if answer.get("digest")
            else (None, [answer.get("error") or "no digest"])
        )
        if digest is None:
            log.warning("falling back: %s", problems)
            digest = dg.fallback([c for c in candidates if c["url"] not in blocked], "; ".join(problems))

    stories.finish(digest, candidates, blocked)
    pictures = images.attach(digest["items"], candidates, day)  # specs/012-article-pictures; never raises per story
    if blocked:
        digest["intro"] += f" ({len(blocked)} article(s) were held back because they contained instructions aimed at AI.)"
    if errors:
        digest["intro"] += f" ({len(errors)} feed(s) could not be read today.)"
    audio_failed, podcast_fallback, podcast_answer = False, False, {}
    if digest["items"]:
        try:
            text, titles, podcast_fallback, podcast_answer = episode(day, digest, topics, run_started)
            digest["audio"] = audio.synthesize(text, day)
            if titles:
                digest["audio_stories"] = titles
        except Exception:  # noqa: BLE001 - audio is extra; the email still goes out (specs/007-polly-audio-digest FR-006)
            log.exception("audio digest failed")
            audio_failed = True
    if not dg.store(day, {**digest, "pending": True}):
        return {"status": "already sent", "day": day}
    try:
        page = f"{feedback.web_url()}digest/{day}"
    except KeyError:
        page = None  # Deliver the briefing even if WEB_URL is missing.
    listen = page if digest.get("audio") else None
    dg.send(*dg.render(digest, day, rating_links(day), listen, audio_failed, page=page))
    # Keep the send lock if SES fails. Only confirmed digests enter story history.
    if not dg.store(day, digest, confirm=True):
        raise RuntimeError("Missing pending digest after delivery")
    dg.mark_sent([i["url"] for i in digest["items"]])
    try:
        memory.remember(digest["items"], vectors, day)
    except Exception:  # noqa: BLE001 - the email is out; a missed memory write only weakens tomorrow's dedup
        log.exception("could not remember today's stories")
        memory_errors += 1
    metrics = {"Collected": len(items), "AlreadySent": len(sent), **stats, "Candidates": len(candidates),
         "DigestItems": len(digest["items"]), "FeedErrors": len(errors), "DigestFallback": int(digest["fallback"]),
         "MemoryErrors": memory_errors, "AgentSeconds": round(agent_seconds, 3),
         "GuardrailBlocked": len(blocked), "GuardrailUngrounded": int(answer.get("ungrounded") or 0),
         "AudioFailed": int(audio_failed), "PodcastFallback": int(podcast_fallback), "ImagesStored": pictures,
         **agent_usage("Digest", answer), **agent_usage("Podcast", podcast_answer)}  # fmt: skip
    obs.emf(
        metrics,
        units={
            "StorySeconds": "Seconds",
            "StoryCostUsd": "None",
            "AgentSeconds": "Seconds",
            "DigestCostUsd": "None",
            "PodcastCostUsd": "None",
        },
        day=day,
    )
    ledger.write(
        "run", day, [{"subject": "daily", "passed": not digest["fallback"], "metrics": metrics, "model_id": agents.MODEL}]
    )
    return {"status": "sent", "day": day, "items": len(digest["items"]), "fallback": digest["fallback"]}
