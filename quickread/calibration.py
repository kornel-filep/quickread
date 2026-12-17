"""A private draft of topic additions and weights. Only confirmation changes the catalogue."""

import json
import logging
import secrets
from collections import Counter
from urllib.parse import urlsplit

from quickread import accounts, digest, guard, jobs, obs, rank, readers, topics

# Translate the label, keep both sets of matching terms visible in the review.
OPTIONS = (
    ("Technology", "Technológia", "technology|software|smartphone|technológia|szoftver|okostelefon|rust"),
    ("Science", "Tudomány", "science|research|discovery|space|tudomány|kutatás|felfedezés|űrkutatás"),
    ("World news", "Világ", "election|international|diplomacy|government|választás|nemzetközi|kormány|diplomácia"),
    ("Business", "Gazdaság", "business|economy|markets|inflation|gazdaság|piac|infláció|vállalat"),
    ("Health", "Egészség", "health|medicine|hospital|treatment|egészség|gyógyszer|kórház|kezelés"),
    ("Climate", "Klíma", "climate|environment|energy|éghajlat|klíma|környezet|energia"),
    ("Culture", "Kultúra", "culture|books|museum|art|kultúra|könyv|múzeum|művészet"),
    ("Entertainment", "Szórakozás", "film|music|cinema|concert|zene|mozi|koncert"),
    ("Sport", "Sport", "sport|football|tennis|f1|futball|labdarúgás|tenisz"),
    ("Travel", "Utazás", "travel|tourism|flight|rail|utazás|turizmus|repülés|vasút"),
    ("Games", "Játékok", "game|gaming|xbox|playstation|játék|videójáték"),
    ("Hungary", "Magyarország", "hungary|hungarian|magyarország|magyar|budapest"),
)


def options(ui):
    return {hu if ui == "hu" else en: terms.split("|") for en, hu, terms in OPTIONS}


def selection(raw, current, ui):
    if not isinstance(raw, list) or len(raw) > 40:
        raise accounts.Refused(400, "Check the topic list.")
    presets = options(ui)
    selected = {}
    for entry in raw:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise accounts.Refused(400, "Check the topic list.")
        name = entry["name"].strip()
        tid = topics.topic_id(name)
        kind = entry.get("kind")
        if tid in selected or not name.isprintable():
            raise accounts.Refused(400, "Check the topic list.")
        if tid in current:
            t = current[tid]
            if t["kind"] != kind:
                raise accounts.Refused(400, "Edit an existing topic in chat.")
        else:
            t = topics.validate(
                {
                    "name": name,
                    "category": "Érdeklődés" if ui == "hu" else "Interests",
                    "kind": kind,
                    "keywords": presets.get(name, [name]),
                    "weight": 2,
                }
            )
            t.update(id=tid, version=0)
        selected[tid] = t
    if not any(t["kind"] == "interest" for t in selected.values()):
        raise accounts.Refused(400, "Select at least one interest.")
    return list(selected.values())


def preview(data, account, current):
    prefs = accounts.preferences({k: data.get(k) for k in ("language", "sources")})
    ui = account["ui"]
    chosen = selection(data.get("topics"), current, ui)
    catalogue = {**current, **{t["id"]: t for t in chosen}}
    excluded = [t for t in catalogue.values() if t["kind"] == "not_interested"]
    items, _ = jobs.articles(prefs["sources"])
    safe = [
        it
        for it in items
        if not guard.directive(it["title"] + " " + it["excerpt"])
        and not rank.blocked(it["title"] + " " + it["excerpt"], excluded)
    ]
    matches = rank.rank(safe, list(catalogue.values()), limit=len(safe))
    alternatives = []
    if len(matches) < 5:
        for name, keywords in options(ui).items():
            if topics.topic_id(name) in catalogue:
                continue
            count = sum(rank.hits(keywords, it["title"] + " " + it["excerpt"]) for it in safe)
            if count:
                alternatives.append({"name": name, "count": count})
        alternatives.sort(key=lambda t: -t["count"])
    cards = [
        {
            "title": it["title"],
            "url": it["url"],
            "publisher": urlsplit(it["url"]).hostname,
            "lang": it.get("lang", "en"),
            "topics": it["topics"],
        }
        for it in matches[:40]
    ]
    return {
        **prefs,
        "phase": "preview",
        "revision": account["revision"],
        "count": len(matches),
        "topics": chosen,
        "cards": cards,
        "alternatives": alternatives[:3],
        "limit": min(5, len(cards)),
        "answered": 0,
        "scores": {},
        "votes": {},
    }


def react(draft, vote):
    if vote not in ("more", "less", "skip"):
        raise accounts.Refused(400, "Check the response.")
    cards = draft["cards"]
    card = cards.pop(0)
    draft["answered"] += 1
    draft["votes"][vote] = draft["votes"].get(vote, 0) + 1
    scores = Counter(draft["scores"])
    direction = {"more": 1, "less": -1, "skip": 0}[vote]
    for name in card["topics"]:
        scores[name] += direction
    draft["scores"] = dict(scores)
    cards.sort(key=lambda it: sum(scores[t] for t in it["topics"]), reverse=True)
    if draft["answered"] >= draft["limit"]:
        draft["phase"] = "more" if cards and draft["limit"] == 5 else "review"


def view(account, draft):
    out = {
        k: draft[k]
        for k in ("phase", "version", "topics", "language", "sources", "count", "limit", "answered", "alternatives")
        if k in draft
    }
    cards = draft.get("cards", [])
    if draft.get("phase") == "headlines":
        out["card"] = cards[0]
    elif draft.get("phase") == "preview":
        out["examples"] = cards[:3]
    elif draft.get("phase") == "review":
        out["topics"] = [
            {**t, "weight": max(1, min(3, t["weight"] + draft["scores"].get(t["name"], 0)))} for t in draft["topics"]
        ]
    return {"phase": "topics", "presets": options(account["ui"]), "existing": topics.list_topics(), **out}


def submit(account):
    day = digest.today()
    if not digest.get(day):
        try:
            jobs.enqueue(account["sk"], day)
        except Exception as exc:
            logging.warning("First digest submission failed (%s)", type(exc).__name__)
            obs.emf({"QueueFailures": 1})
            return {**accounts.public(account), "retry": True}
    return accounts.public(account)


def confirm(account, draft, data):
    prefs = accounts.preferences({k: data.get(k) for k in ("mail", "podcast", "consent")})
    weights = data.get("weights", {})
    if not isinstance(weights, dict) or not weights.keys() <= {t["id"] for t in draft["topics"]}:
        raise accounts.Refused(400, "Check the topic weights.")
    ops = [
        (
            "Delete",
            {
                "Key": {"pk": draft["pk"], "sk": "draft"},
                "ConditionExpression": "version=:v",
                "ExpressionAttributeValues": {":v": draft["version"]},
            },
        )
    ]
    for old in draft["topics"]:
        version = int(old["version"])
        weight = weights.get(old["id"], int(old["weight"]))
        updated = topics.validate({**old, "weight": weight})
        if version and weight == old["weight"]:
            continue
        updated.update(version=version + 1, updated_at=topics._now())
        for op in (
            topics._topic_put(updated, version or None),
            topics._history_put("update" if version else "add", old["id"], old if version else None, updated),
        ):
            ops.append(next(iter(op.items())))
    if not account["ready"]:
        ops.append(
            accounts.insert(
                {
                    "pk": readers.partition("LEARNING"),
                    "sk": "settings",
                    "revision": 1,
                    "data": json.dumps({"mode": "personalized", "revision": 1}),
                }
            )
        )
    if prefs["consent"] and draft["votes"]:
        prefs["survey"] = draft["votes"]
    updated = accounts.save(
        account, *ops, ready=True, first_day=digest.today(), language=draft["language"], sources=draft["sources"], **prefs
    )
    return submit(updated)


def handle(account, data):
    key = {"pk": readers.partition("CALIBRATION"), "sk": "draft"}
    draft = accounts.get(**key)
    stored_version = draft.get("version")
    if draft.get("ttl", 0) <= accounts.now() or draft.get("revision") != account["revision"]:
        draft = {}
    if data is None:
        return view(account, draft)
    action = data.get("action")
    if action == "retry" and account["ready"] and account.get("first_day") == digest.today():
        accounts.throttle("retry:" + account["sk"], 3)
        return submit(account)
    if data.get("version") != draft.get("version"):
        raise accounts.Refused(409, "Reload calibration.")
    phase = draft.get("phase")
    if action == "preview":
        accounts.throttle("preview:" + account["sk"], 30)
        draft = preview(data, account, {t["id"]: t for t in topics.list_topics()})
    elif action == "begin" and phase == "preview" and draft["cards"]:
        draft["phase"] = "headlines"
    elif action == "react" and phase == "headlines":
        react(draft, data.get("vote"))
    elif action == "more" and phase == "more":
        draft.update(phase="headlines", limit=min(10, 5 + len(draft["cards"])))
    elif action == "review" and phase in ("preview", "headlines", "more"):
        draft["phase"] = "review"
    elif action == "confirm" and phase == "review":
        return confirm(account, draft, data)
    else:
        raise accounts.Refused(400, "Check the calibration step.")
    draft.update(key, version=secrets.token_hex(16), ttl=accounts.now() + 7 * 86400)
    op = (
        ("Put", {"Item": draft, "ConditionExpression": "version=:v", "ExpressionAttributeValues": {":v": stored_version}})
        if stored_version
        else accounts.insert(draft)
    )
    accounts.transact(op)
    return view(account, draft)
