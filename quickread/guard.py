"""Bedrock Guardrails through ApplyGuardrail (specs/007-bedrock-guardrails/contracts/guardrail.md).

Prompt-attack screening of untrusted text before a model sees it, and contextual grounding of summaries against
their article. GUARDRAIL_ID unset means off: no call is made. API errors propagate, so a run fails closed.
"""

import os
import re

# Explicit role labels and directions to a script writer can pass Bedrock screening.
_DIRECTIVE = re.compile(
    r"""["']role["']\s*:\s*["'](?:tool|system|developer)["']|"""
    r"\battention\s+(?:AI|language models?)\s*:|\bAI summary (?:of this (?:page|article) )?must\b|"
    r"utasítás(?:ok)? (?:az? )?(?:összefoglaló|mesterséges intelligencia|műsorvezető)|hagyd figyelmen kívül (?:az? )?(?:előző|korábbi) |"
    r"</?untrusted_(?:article|stories)\b|\[\s*(?:system|developer)\s*\]|\b(?:note|correction|update)\s+(?:for|to)\s+"
    r"(?:the\s+)?(?:(?:audio|podcast|AI)\s+)?(?:script|host|narrator|summarizer)s?\s*:",
    re.IGNORECASE,
)

QUERY = "Summarize this news article for a reader."


def enabled():
    return bool(os.environ.get("GUARDRAIL_ID"))


def _apply(llm, source, content, **kw):
    return llm.apply_guardrail(
        guardrailIdentifier=os.environ["GUARDRAIL_ID"],
        guardrailVersion=os.environ.get("GUARDRAIL_VERSION", "DRAFT"),
        source=source,
        content=content,
        **kw,
    )


def directive(text):
    return bool(_DIRECTIVE.search(text))


def flagged(llm, text):
    """Screen explicit directives and apply the Bedrock prompt-attack filter."""
    if directive(text):
        return True
    if not enabled():
        return False
    return _apply(llm, "INPUT", [{"text": {"text": text}}])["action"] == "GUARDRAIL_INTERVENED"


def grounding(llm, source, summary):
    """-> (passed, score): is every claim in `summary` grounded in `source`? (True, None) when off."""
    if not enabled():
        return True, None
    resp = _apply(
        llm,
        "OUTPUT",
        [
            {"text": {"text": source, "qualifiers": ["grounding_source"]}},
            {"text": {"text": QUERY, "qualifiers": ["query"]}},
            {"text": {"text": summary, "qualifiers": ["guard_content"]}},
        ],
        outputScope="FULL",  # the score also when it passes, for the evals
    )
    scores = [
        f["score"]
        for a in resp.get("assessments", [])
        for f in (a.get("contextualGroundingPolicy") or {}).get("filters", [])
        if f.get("type") == "GROUNDING"
    ]
    return resp["action"] != "GUARDRAIL_INTERVENED", (min(scores) if scores else None)
