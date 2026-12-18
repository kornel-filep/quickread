"""CloudWatch metrics as Embedded Metric Format lines (specs/006-observability-evals/contracts/telemetry.md).

Printed, not logged: Lambda keeps print() output as-is even with JSON logs, and CloudWatch turns each line into
metrics. No client library, no API call, nothing that can fail a run.
"""

import json
import time

import boto3

NAMESPACE = "QuickRead"


def private_client(service, **options):
    """Remove identity data before botocore turns an AWS response into an exception recorded by ADOT."""
    client = boto3.client(service, **options)

    def redact(parsed, **kwargs):
        if isinstance(parsed, dict) and isinstance(parsed.get("Error"), dict):
            parsed["Error"]["Message"] = "Request failed"

    def transport_error(exception, **kwargs):
        # The SES identity URL contains the email address, even on a connection failure.
        raise RuntimeError(type(exception).__name__) from None

    client.meta.events.register("after-call.*.*", redact)
    client.meta.events.register("after-call-error.*.*", transport_error)
    return client


def emf(metrics, units=None, **properties):
    """Print one EMF line: `metrics` maps name -> number (unit Count unless `units` says otherwise)."""
    units = units or {}
    print(
        json.dumps(
            {
                "_aws": {
                    "Timestamp": int(time.time() * 1000),
                    "CloudWatchMetrics": [
                        {
                            "Namespace": NAMESPACE,
                            "Dimensions": [[]],
                            "Metrics": [{"Name": k, "Unit": units.get(k, "Count")} for k in metrics],
                        }
                    ],
                },
                **properties,
                **metrics,
            }
        ),
        flush=True,
    )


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
