"""CloudWatch metrics as Embedded Metric Format lines (specs/006-observability-evals/contracts/telemetry.md).

Printed, not logged: Lambda keeps print() output as-is even with JSON logs, and CloudWatch turns each line into
metrics. No client library, no API call, nothing that can fail a run.
"""

import json
import time

NAMESPACE = "QuickRead"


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
