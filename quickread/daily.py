"""Daily run (Lambda): collect -> rank -> drop repeat stories -> digest agent -> validate -> store -> email -> remember."""

import logging
import os
import time
import uuid

from quickread import (
    accounts,
    agents,
    audio,
    collect,
    digest as dg,
    feedback,
    guard,
    images,
    jobs,
    ledger,
    mail,
    memory,
    obs,
    podcast,
    rank,
    readers,
    stories,
    topics as store,
)
from quickread.digest import today
from quickread.obs import agent_usage

log = logging.getLogger()
log.setLevel(logging.INFO)


def rating_links(day, key):
    """link(item, rating) -> signed rating URL, or None when it cannot be built: the email goes out anyway (FR-010)."""
    try:
        base = feedback.web_url()
    except Exception as e:  # noqa: BLE001 - never lose the digest email over its rating links
        log.warning("no rating links today: %s", type(e).__name__)
        return None
    return lambda item, rating: f"{base.rstrip('/')}/rate/{day}/{item}/{rating}/{feedback.sig(key, day, item, rating)}"


PODCAST_START_SECONDS, PODCAST_TIMEOUT = 240, 240  # with Polly's 360 s wait, the run stays under the 900 s timeout


def episode(day, digest, topics, run_started):
    """-> (text for Polly, titles it covers, fell back, the podcast agent's answer or {} when it was not called). The
    podcast agent's deep dive (specs/008-podcast-deep-dive), or the digest read aloud when the digest is a fallback, the
    run is already slow, or the podcast fails."""
    if digest["fallback"] or time.monotonic() - run_started > PODCAST_START_SECONDS:
        return audio.script(digest, day), [], True, {}
    answer = {}
    try:
        answer = agents.invoke_runtime(
            {
                "agent": "podcast",
                "items": [{**it, "written": digest.get("language", "en")} for it in digest["items"]],
                "topics": topics,
            },
            f"podcast-{day}-{uuid.uuid4()}",
            PODCAST_TIMEOUT,
        )
        # The runtime checked the numbers against the articles; the Lambda re-checks everything else.
        script, problems = podcast.validate(answer.get("podcast"), digest["items"], topics)
        if script is None:
            raise ValueError("; ".join(problems if answer.get("podcast") else [answer.get("error") or "no podcast"]))
        changes = {it["url"]: it["change"] for it in digest["items"] if it.get("change") and collect.english_audio(it["change"])}
        for segment in script["segments"]:
            if segment["url"] in changes:
                segment["script"] = changes[segment["url"]] + " " + segment["script"]
        if changes:
            script, problems = podcast.validate(script, digest["items"], topics)
            if script is None:
                raise ValueError("; ".join(problems))
    except Exception as e:  # noqa: BLE001 - the digest read aloud is still worth sending
        log.warning("podcast failed; reading the digest instead")
        answer = answer or {"error": type(e).__name__}  # the runtime call itself failed
        return audio.script(digest, day), [], True, answer
    finally:
        tags = {"model_id": agents.MODEL, "prompt_hash": ledger.prompt_hash(agents.PODCAST_SYSTEM)}
        ledger.write("podcast_check", day, ledger.attempts("podcast", answer, **tags))
    return podcast.text(script, day), [s["title"] for s in script["segments"]], False, answer


def handler(event, context=None):
    day = today()
    if event.get("day", day) != day:
        return {"status": "expired"}
    with readers.scope(event.get("reader")):
        return run(day)


def run(day):
    uid = readers.current()
    account = accounts.get("ACCOUNT", uid)
    if not jobs.eligible(account) or not accounts.online():
        return {"status": "inactive", "day": day}
    if dg.get(day):
        return {"status": "already sent", "day": day}
    db = store.table()
    key = {"pk": readers.partition("RUN"), "sk": day}
    try:
        db.put_item(
            Item={**key, "ttl": accounts.now() + 901},
            ConditionExpression="attribute_not_exists(pk) OR #ttl < :now",
            ExpressionAttributeNames={"#ttl": "ttl"},
            ExpressionAttributeValues={":now": accounts.now()},
        )
    except db.meta.client.exceptions.ConditionalCheckFailedException:
        return {"status": "running", "day": day}
    try:
        return publish(day, account)
    except Exception as exc:
        log.error("Daily run failed (%s)", type(exc).__name__)
        ledger.write("run", day, [{"subject": "daily", "passed": False, "codes": ["error"]}])
        accounts.usage(day, failed=1)
        obs.emf({"DeliveryFailed": 1})
        raise RuntimeError("Daily run failed") from None
    finally:
        db.delete_item(Key=key)


def publish(day, account):
    run_started = time.monotonic()
    if dg.get(day):
        return {"status": "already sent", "day": day}
    topics = store.list_topics()
    history_errors = 0
    try:
        lines = stories.history(day, topics)
    except Exception:  # noqa: BLE001 - a history outage must not prevent ordinary selection
        log.warning("Story history unavailable")
        history_errors = 1
        lines = {}
    active = [e for line in lines.values() for e in line if e["until"] > day and not e["paused"]]
    if not any(t["kind"] == "interest" for t in topics) and not any(e["following"] for e in active):
        return {"status": "no topics", "day": day}

    language = account["language"]
    hu = language == "hu"
    items, errors = jobs.articles(account["sources"], covered={e["url"] for e in active})
    sent = dg.already_sent([i["url"] for i in items])
    limit = int(os.environ.get("MAX_CANDIDATES", "40"))
    stats = dict.fromkeys(
        ["Repeats", "MemoryErrors", "StoryErrors", "StoryCostUsd", "StoryTokens", "Update", "Correction", "Conflicting reports"],
        0,
    )
    started = time.monotonic()
    try:
        candidates, vectors = stories.prepare(items, sent, day, topics, limit, stats, lines)
    except Exception:  # noqa: BLE001 - retain ordinary digest eligibility if history fails
        log.warning("Story history unavailable")
        stats["StoryErrors"] += 1
        candidates = rank.rank([i for i in items if i["url"] not in sent], topics, limit=limit)
        vectors = {}
    stats["StorySeconds"] = round(time.monotonic() - started, 3)
    stats["StoryErrors"] += history_errors
    memory_errors = stats.pop("MemoryErrors")
    log.info(
        "collected=%d already_sent=%d repeats=%d candidates=%d feed_errors=%s memory_errors=%d",
        len(items), len(sent), stats["Repeats"], len(candidates), errors, memory_errors,
    )  # fmt: skip

    agent_seconds, answer, blocked = 0.0, {}, []
    if not candidates:
        digest = {
            "intro": "Ma nincs új hír a témáidban." if hu else "Nothing new matched your topics today.",
            "items": [],
            "fallback": False,
        }
    else:
        started = time.monotonic()
        try:
            # runtimeSessionId must be at least 33 characters
            answer = agents.invoke_runtime(
                {"agent": "digest", "candidates": candidates, "topics": topics, "language": language},
                f"daily-{day}-{uuid.uuid4()}",
            )
        except Exception as e:  # noqa: BLE001 - the owner still gets the fallback email (FR-008)
            log.warning("digest agent call failed")
            answer = {"digest": None, "error": type(e).__name__}
        agent_seconds = time.monotonic() - started
        tags = {"model_id": agents.MODEL, "prompt_hash": ledger.prompt_hash(agents.DIGEST_SYSTEM)}
        ledger.write("digest_check", day, ledger.attempts("digest", answer, **tags))
        blocked = answer.get("blocked") or []  # specs/007-bedrock-guardrails: never resurface these in the fallback
        digest, problems = (
            dg.validate(answer.get("digest"), candidates, topics, language)
            if answer.get("digest")
            else (None, [answer.get("error") or "no digest"])
        )
        if digest is None:
            log.warning("falling back to keyword matches")
            blocked.extend(c["url"] for c in candidates if guard.directive(c["title"] + " " + c["excerpt"]))
            digest = dg.fallback([c for c in candidates if c["url"] not in blocked], "; ".join(problems), language)

    digest["language"] = language
    stories.finish(digest, candidates, blocked)
    pictures = images.attach(digest["items"], candidates, day)  # specs/012-article-pictures; never raises per story
    if blocked:
        digest["intro"] += (
            f" ({len(blocked)} gyanús cikket kihagytunk.)"
            if hu
            else f" ({len(blocked)} article(s) were held back because they contained instructions aimed at AI.)"
        )
    if errors:
        digest["intro"] += f" ({errors} forrást ma nem értünk el.)" if hu else f" ({errors} feed(s) could not be read today.)"
    audio_failed, podcast_fallback, podcast_answer = False, False, {}
    current = accounts.get("ACCOUNT", readers.current())
    if not jobs.eligible(current):
        return {"status": "inactive", "day": day}
    if digest["items"] and current["podcast"]:
        try:
            text, titles, podcast_fallback, podcast_answer = episode(day, digest, topics, run_started)
            if not jobs.eligible(latest := accounts.get("ACCOUNT", readers.current())) or not latest["podcast"]:
                text = ""
            if text and time.monotonic() - run_started + audio.WAIT_SECONDS > 840:
                raise TimeoutError("Reserve the last minute for publication")
            if text:
                stats["SpeechCheckCostUsd"] = audio.verify_speech(text)
                digest["audio"] = audio.synthesize(text, day)
            if titles and text:
                digest["audio_stories"] = titles
        except Exception:  # noqa: BLE001 - audio is extra; the email still goes out (specs/007-polly-audio-digest FR-006)
            log.warning("audio digest failed")
            audio_failed = True
    active = {
        "Key": {"pk": "ACCOUNT", "sk": readers.current()},
        "ConditionExpression": "#s = :active AND ready = :yes",
        "ExpressionAttributeNames": {"#s": "status"},
        "ExpressionAttributeValues": {":active": "active", ":yes": True},
    }
    online = {
        "Key": {"pk": "CONTROL", "sk": "migration"},
        "ConditionExpression": "verified = :yes AND table_id = :id AND (attribute_not_exists(paused) OR paused <> :yes)",
        "ExpressionAttributeValues": {":yes": True, ":id": accounts.table_id()},
    }
    try:
        if not dg.store(day, digest, ("ConditionCheck", active), ("ConditionCheck", online)):
            return {"status": "already sent", "day": day}
    except accounts.Refused:
        if not jobs.eligible(accounts.get("ACCOUNT", readers.current())) or not accounts.online():
            return {"status": "inactive", "day": day}
        raise
    try:
        memory.remember(digest["items"], vectors, day)
    except Exception:  # noqa: BLE001 - the email is out; a missed memory write only weakens tomorrow's dedup
        log.warning("could not remember today's stories")
        memory_errors += 1
    metrics = {"Collected": len(items), "AlreadySent": len(sent), **stats, "Candidates": len(candidates),
         "DigestItems": len(digest["items"]), "FeedErrors": errors, "DigestFallback": int(digest["fallback"]),
         "MemoryErrors": memory_errors, "AgentSeconds": round(agent_seconds, 3),
         "GuardrailBlocked": len(blocked), "GuardrailUngrounded": int(answer.get("ungrounded") or 0),
         "AudioFailed": int(audio_failed), "PodcastFallback": int(podcast_fallback), "ImagesStored": pictures,
         **agent_usage("Digest", answer), **agent_usage("Podcast", podcast_answer)}  # fmt: skip
    metrics["LearningMonthUsd"] = accounts.usage(
        day,
        published=1,
        learning=metrics.get("LearningCostUsd", 0),
        cost=round(sum(v for k, v in metrics.items() if k.endswith("CostUsd")), 6),
    )
    obs.emf(
        metrics,
        units={
            "LearningSeconds": "Seconds",
            "LearningMonthUsd": "None",
            "LearningCostUsd": "None",
            "StorySeconds": "Seconds",
            "StoryCostUsd": "None",
            "AgentSeconds": "Seconds",
            "DigestCostUsd": "None",
            "PodcastCostUsd": "None",
            "SpeechCheckCostUsd": "None",
        },
        day=day,
    )
    ledger.write(
        "run", day, [{"subject": "daily", "passed": not digest["fallback"], "metrics": metrics, "model_id": agents.MODEL}]
    )
    current = accounts.get("ACCOUNT", readers.current())
    send = jobs.eligible(current) and current["mail"] and accounts.online()
    if send:
        mail.reserve()
        current = accounts.get("ACCOUNT", readers.current())
        send = jobs.eligible(current) and current["mail"] and accounts.online()
    if send:
        try:
            base = feedback.web_url()
        except KeyError:
            base = None
        page = f"{base}digest/{day}" if base else None
        unsubscribe = f"{base}unsubscribe/{feedback.sig(current['links'], '-', 0, 'unsubscribe')}" if base else None
        listen = page if digest.get("audio") else None
        dg.send(
            current["email"],
            *dg.render(
                digest, day, rating_links(day, current["links"]), listen, audio_failed, page=page, unsubscribe=unsubscribe
            ),
        )
        accounts.usage(day, sent=1)
    return {"status": "sent" if send else "published", "day": day, "items": len(digest["items"]), "fallback": digest["fallback"]}
