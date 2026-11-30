from quickread import metering


class Client:
    def converse(self, **kw):
        return {"usage": {"inputTokens": 2_000_000, "outputTokens": 1_000_000}}

    def apply_guardrail(self, **kw):
        return {"usage": {"contentPolicyUnits": 2000, "contextualGroundingPolicyUnits": None}}

    def other(self):
        return "passed through"


def test_counts_tokens_and_guardrail_units_and_prices_them():
    m = metering.Metered(Client())
    m.converse(modelId="eu.amazon.nova-2-lite-v1:0")
    m.converse(modelId="eu.amazon.nova-pro-v1:0")
    m.apply_guardrail()
    assert m.other() == "passed through"
    assert m.tokens == {
        "eu.amazon.nova-2-lite-v1:0": [2_000_000, 1_000_000, 0, 0],
        "eu.amazon.nova-pro-v1:0": [2_000_000, 1_000_000, 0, 0],
    }
    assert m.units == {"contentPolicyUnits": 2000, "contextualGroundingPolicyUnits": 0}
    assert round(m.cost(), 4) == round((0.858 + 3.597) + (2.10 + 4.20) + 0.30, 4)  # Frankfurt prices (specs/022 R5)


class Cached:
    def converse(self, **kw):
        return {"usage": {"inputTokens": 1_000_000, "outputTokens": 0, "cacheReadInputTokens": 4_000_000,
                          "cacheWriteInputTokens": 2_000_000}}  # fmt: skip


def test_counts_cached_tokens_apart_and_prices_them_at_cache_prices():  # specs/022-prompt-caching
    m = metering.Metered(Cached())
    m.converse(modelId="eu.amazon.nova-2-lite-v1:0")
    assert m.tokens == {"eu.amazon.nova-2-lite-v1:0": [1_000_000, 0, 4_000_000, 2_000_000]}
    assert round(m.cost(), 4) == round(0.429 + 4 * 0.10725 + 0, 4)  # Nova cache writes are free
    assert m.usage()["tokens"] == {"eu.amazon.nova-2-lite-v1:0": {"in": 1_000_000, "out": 0, "cache_read": 4_000_000,
                                                                  "cache_write": 2_000_000}}  # fmt: skip


def test_a_cache_price_not_on_record_is_the_input_price():
    tokens = {"eu.amazon.nova-pro-v1:0": [0, 0, 1_000_000, 1_000_000], "claude-opus-5-5": [0, 0, 1_000_000, 1_000_000]}
    assert round(metering.cost(tokens, {}), 4) == round((0.2625 + 1.05) + (0.20 + 5.00), 4)


def test_adds_usage_reported_by_a_deployed_agent():
    m = metering.Metered(Client())
    m.add_usage({"tokens": {"nova-2-lite": {"in": 10, "out": 5}}, "guardrail_units": {"contentPolicyUnits": 3}})
    m.add_usage({"tokens": {"nova-2-lite": {"in": 1, "out": 1}}, "guardrail_units": {}})
    m.add_usage(None)
    m.add_usage({"tokens": {"nova-2-lite": {"in": 1, "out": 0, "cache_read": 7, "cache_write": 2}}})
    m.add({"nova-2-lite": [1, 1]})  # two counts: no cache use
    assert m.usage()["tokens"] == {"nova-2-lite": {"in": 13, "out": 7, "cache_read": 7, "cache_write": 2}}
    assert m.usage()["guardrail_units"] == {"contentPolicyUnits": 3}


def test_prices_claude_models_on_the_anthropic_api():  # specs/019-prompt-experiments
    tokens = {"claude-sonnet-5-5": [1_000_000, 100_000], "claude-haiku-5-5": [1_000_000, 0], "mistral.large": [9, 9]}
    assert round(metering.cost(tokens, {}), 4) == round(2.00 + 1.00 + 0.10, 4)  # unknown models stay at zero
