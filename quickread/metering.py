"""Token and guardrail-unit metering of a bedrock-runtime client, with a USD estimate (specs/014-eval-gate-redteam).

The live evals wrap their client in it, and the runtime (main.py) wraps each request's client so its answer can say what
it used: a pull-request eval run against a deployed agent adds those up (specs/017-pr-agent-stacks). Input tokens come in
three buckets since specs/022-prompt-caching: billed at the full rate (Bedrock's `inputTokens` and Anthropic's
`input_tokens` leave cached tokens out), read from the prompt cache, and written to it.
"""

import threading

# Estimate only: on-demand list prices, USD per million tokens (input, output, cache read, cache write), matched by
# substring of the model id; None: no cache price on record, so the input price (the estimate never understates).
# Guardrail USD per 1,000 text units. Nova: AWS Price List API, eu-central-1, published 2026-11-29 (the eu. profiles bill
# at the source Region's price; specs/022 research R5). Claude on the Anthropic API checked 2026-11-30 (output includes
# thinking tokens; 5-minute cache writes; specs/019-prompt-experiments). Embeddings are not metered.
PRICES = {
    "gpt-6-luna": (0.10, 0.50, 0.01, 0.125),
    "nova-2-lite": (0.429, 3.597, 0.10725, 0.0),
    "nova-pro": (1.05, 4.20, 0.2625, None),
    "nova-micro": (0.046, 0.184, 0.0115, None),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
}
GUARDRAIL_PRICES = {"contentPolicyUnits": 0.15, "contextualGroundingPolicyUnits": 0.10}
BUCKETS = ("in", "out", "cache_read", "cache_write")  # the order of a model's counts in Metered.tokens
CONVERSE_USAGE = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheWriteInputTokens")  # the same, in Converse


def counts(resp):
    """A Converse response's usage as a model's counts (BUCKETS order); missing counts are 0."""
    u = resp.get("usage") or {}
    return [u.get(k) or 0 for k in CONVERSE_USAGE]


def price(model):
    """(input, output, cache read, cache write) USD per million tokens; 0 for a model not on record."""
    i, o, r, w = next((p for k, p in PRICES.items() if k in model), (0.0, 0.0, None, None))
    return i, o, i if r is None else r, i if w is None else w


def cost(tokens, units):
    """tokens {model: [in, out, cache read, cache write]} (the cache counts may be left out), units {kind: n} -> USD."""
    return (sum(n * p for m, counts in tokens.items() for n, p in zip(counts, price(m), strict=False)) / 1e6
            + sum(n * GUARDRAIL_PRICES.get(k, 0) for k, n in units.items()) / 1000)  # fmt: skip


class Metered:
    """The bedrock-runtime client, counting Converse tokens per model and guardrail text units (thread-safe)."""

    def __init__(self, client):
        self._client, self._lock, self.tokens, self.units = client, threading.Lock(), {}, {}

    def __getattr__(self, name):
        return getattr(self._client, name)

    def converse(self, **kw):
        resp = self._client.converse(**kw)
        self.add({kw["modelId"]: counts(resp)})
        return resp

    def apply_guardrail(self, **kw):
        resp = self._client.apply_guardrail(**kw)
        self.add(units={k: (resp.get("usage") or {}).get(k) or 0 for k in GUARDRAIL_PRICES})
        return resp

    def add(self, tokens=None, units=None):
        """Count usage measured elsewhere too: tokens {model: [in, out] or [in, out, cache read, cache write]},
        units {kind: n}."""
        with self._lock:
            for m, counts in (tokens or {}).items():
                t = self.tokens.setdefault(m, [0] * len(BUCKETS))
                for k, n in enumerate(counts):
                    t[k] += n
            for k, n in (units or {}).items():
                self.units[k] = self.units.get(k, 0) + n

    def add_usage(self, usage):
        """Count a usage() dict, e.g. from a deployed agent's answer (an older one has no cache counts)."""
        if usage:
            self.add({m: [t.get(b, 0) for b in BUCKETS] for m, t in (usage.get("tokens") or {}).items()},
                     usage.get("guardrail_units"))  # fmt: skip

    def cost(self):
        return cost(self.tokens, self.units)

    def usage(self):
        return {"tokens": {m: dict(zip(BUCKETS, t, strict=True)) for m, t in self.tokens.items()},
                "guardrail_units": dict(self.units), "cost_usd": round(self.cost(), 4)}  # fmt: skip
