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
    assert m.tokens == {"eu.amazon.nova-2-lite-v1:0": [2_000_000, 1_000_000], "eu.amazon.nova-pro-v1:0": [2_000_000, 1_000_000]}
    assert m.units == {"contentPolicyUnits": 2000, "contextualGroundingPolicyUnits": 0}
    assert round(m.cost(), 4) == round((0.66 + 2.75) + (1.60 + 3.20) + 0.30, 4)


def test_adds_usage_reported_by_a_deployed_agent():
    m = metering.Metered(Client())
    m.add_usage({"tokens": {"nova-2-lite": {"in": 10, "out": 5}}, "guardrail_units": {"contentPolicyUnits": 3}})
    m.add_usage({"tokens": {"nova-2-lite": {"in": 1, "out": 1}}, "guardrail_units": {}})
    m.add_usage(None)
    assert m.usage()["tokens"] == {"nova-2-lite": {"in": 11, "out": 6}} and m.usage()["guardrail_units"] == {
        "contentPolicyUnits": 3
    }


def test_prices_claude_models_on_the_anthropic_api():  # specs/019-prompt-experiments
    tokens = {"claude-sonnet-5-5": [1_000_000, 100_000], "claude-haiku-5-5": [1_000_000, 0], "eu.amazon.nova-micro-v1:0": [9, 9]}
    assert round(metering.cost(tokens, {}), 4) == round(2.00 + 1.00 + 0.10, 4)  # unknown models stay at zero
