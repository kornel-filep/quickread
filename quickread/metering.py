"""Token and guardrail-unit metering of a bedrock-runtime client, with a USD estimate (specs/014-eval-gate-redteam).

The live evals wrap their client in it, and the runtime (main.py) wraps each request's client so its answer can say what
it used: a pull-request eval run against a deployed agent adds those up (specs/017-pr-agent-stacks).
"""

import threading

# Estimate only: on-demand list prices, USD per million tokens (input, output), matched by substring of the model id;
# guardrail USD per 1,000 text units. Bedrock checked 2026-11-27 (aws.amazon.com/bedrock/pricing); Claude on the
# Anthropic API checked 2026-11-30 (output includes thinking tokens; specs/019-prompt-experiments). Embeddings are not
# metered.
PRICES = {
    "nova-2-lite": (0.33, 2.75),
    "nova-pro": (0.80, 3.20),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
GUARDRAIL_PRICES = {"contentPolicyUnits": 0.15, "contextualGroundingPolicyUnits": 0.10}


def cost(tokens, units):
    """tokens {model: [in, out]}, units {kind: n} -> estimated USD."""
    price = lambda model: next((p for k, p in PRICES.items() if k in model), (0.0, 0.0))  # noqa: E731
    return (sum(i * price(m)[0] + o * price(m)[1] for m, (i, o) in tokens.items()) / 1e6
            + sum(n * GUARDRAIL_PRICES.get(k, 0) for k, n in units.items()) / 1000)  # fmt: skip


class Metered:
    """The bedrock-runtime client, counting Converse tokens per model and guardrail text units (thread-safe)."""

    def __init__(self, client):
        self._client, self._lock, self.tokens, self.units = client, threading.Lock(), {}, {}

    def __getattr__(self, name):
        return getattr(self._client, name)

    def converse(self, **kw):
        resp = self._client.converse(**kw)
        u = resp.get("usage") or {}
        self.add({kw["modelId"]: [u.get("inputTokens", 0), u.get("outputTokens", 0)]})
        return resp

    def apply_guardrail(self, **kw):
        resp = self._client.apply_guardrail(**kw)
        self.add(units={k: (resp.get("usage") or {}).get(k) or 0 for k in GUARDRAIL_PRICES})
        return resp

    def add(self, tokens=None, units=None):
        """Count usage measured elsewhere too: tokens {model: [in, out]}, units {kind: n}."""
        with self._lock:
            for m, (i, o) in (tokens or {}).items():
                t = self.tokens.setdefault(m, [0, 0])
                t[0], t[1] = t[0] + i, t[1] + o
            for k, n in (units or {}).items():
                self.units[k] = self.units.get(k, 0) + n

    def add_usage(self, usage):
        """Count a usage() dict, e.g. from a deployed agent's answer."""
        if usage:
            self.add({m: [t.get("in", 0), t.get("out", 0)] for m, t in (usage.get("tokens") or {}).items()},
                     usage.get("guardrail_units"))  # fmt: skip

    def cost(self):
        return cost(self.tokens, self.units)

    def usage(self):
        return {"tokens": {m: {"in": i, "out": o} for m, (i, o) in self.tokens.items()}, "guardrail_units": dict(self.units),
                "cost_usd": round(self.cost(), 4)}  # fmt: skip
