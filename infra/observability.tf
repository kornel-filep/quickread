# Observability (specs/006-observability-evals): Transaction Search, alarms to email,
# one dashboard. Lambda and runtime tracing are configured on those resources in main.tf.

# ---------------------------------------------------------------- CloudWatch Transaction Search (account + region)

# X-Ray writes every span to the aws/spans log group, where Transaction Search, Application Signals and AgentCore
# Observability read them. Same two calls as the console's "Enable Transaction Search".
resource "aws_cloudwatch_log_resource_policy" "xray_spans" {
  policy_name = "quickread-xray-transaction-search"
  policy_document = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "TransactionSearchXRayAccess"
      Effect    = "Allow"
      Principal = { Service = "xray.amazonaws.com" }
      Action    = "logs:PutLogEvents"
      Resource = [
        "${format(local.arn_pfx, "logs")}:log-group:aws/spans:*",
        "${format(local.arn_pfx, "logs")}:log-group:/aws/application-signals/data:*",
      ]
      Condition = {
        ArnLike      = { "aws:SourceArn" = "${format(local.arn_pfx, "xray")}:*" }
        StringEquals = { "aws:SourceAccount" = local.account }
      }
    }]
  })
}

# shortcut: aws/spans and /aws/application-signals/data are created by X-Ray, not here, so their retention is set once
# by hand (infra/README.md, Observability); import them if that step is ever forgotten twice.
resource "aws_xray_trace_segment_destination" "logs" {
  destination = "CloudWatchLogs"
  depends_on  = [aws_cloudwatch_log_resource_policy.xray_spans]
}

# ---------------------------------------------------------------- Bedrock model invocation logging (account + region)

# Retain the former group until its last entries expire. Do not configure regional model content logging.
resource "aws_cloudwatch_log_group" "model_invocations" {
  name              = "/aws/bedrock/quickread/model-invocations"
  retention_in_days = 30
}

# ---------------------------------------------------------------- alarms -> email

resource "aws_sns_topic" "alerts" {
  name = "quickread-alerts"
}

# The owner confirms the subscription once from the email AWS sends.
resource "aws_sns_topic_subscription" "owner" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.email
}

locals {
  alarms = {
    account-errors = {
      description = "Account storage, verification email or Cognito failed."
      namespace   = "QuickRead", metric = "AccountError", stat = "Sum", period = 3600, periods = 1
      dimensions  = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    queue-failed = {
      description = "A digest job could not start."
      namespace   = "QuickRead", metric = "QueueFailures", stat = "Sum", period = 3600, periods = 1
      dimensions  = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    delivery-failed = {
      description = "A digest job failed. Check publication and email counts."
      namespace   = "QuickRead", metric = "DeliveryFailed", stat = "Sum", period = 3600, periods = 1
      dimensions  = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    cleanup-failed = {
      description = "Erasure or abandoned account cleanup needs a retry. Check before 24 hours."
      namespace   = "QuickRead", metric = "CleanupFailed", stat = "Sum", period = 3600, periods = 1
      dimensions  = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    dispatch-failed = {
      description = "Shared collection or job submission failed."
      namespace   = "AWS/Lambda", metric = "Errors", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["dispatch"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    cleanup-job = {
      description = "The hourly cleanup job failed."
      namespace   = "AWS/Lambda", metric = "Errors", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["cleanup"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    cleanup-missing = {
      description = "Cleanup has not run for three hours."
      namespace   = "AWS/Lambda", metric = "Invocations", stat = "Sum", period = 3600, periods = 3
      dimensions  = { FunctionName = aws_lambda_function.fn["cleanup"].function_name }
      comparison  = "LessThanThreshold", threshold = 1, missing = "breaching"
    }
    worker-dropped = {
      description = "A queued digest expired or exhausted retries."
      namespace   = "AWS/Lambda", metric = "AsyncEventsDropped", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["daily"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    learning-cost = {
      description = "Estimated learning model cost reached USD 100 this month. Learning stays on."
      namespace   = "QuickRead", metric = "LearningMonthUsd", stat = "Maximum", period = 86400, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 100, missing = "notBreaching"
    }
    learning-errors = {
      description = "Daily learning or the comparison report was incomplete. Check the provider and daily logs."
      namespace   = "QuickRead", metric = "LearningErrors", stat = "Sum", period = 3600, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    daily-failed = {
      description = "A digest worker raised an error."
      namespace   = "AWS/Lambda", metric = "Errors", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["daily"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    daily-missing = {
      # 26 one-hour periods, all empty: a rolling window longer than a day, so a run a few minutes late or a slow
      # metric never alarms (one 24 h bucket would be empty every day until the run lands). CloudWatch evaluates
      # windows over a day hourly ("multi-day alarm").
      description = "Shared collection did not run in the last 26 hours."
      namespace   = "AWS/Lambda", metric = "Invocations", stat = "Sum", period = 3600, periods = 26
      dimensions  = { FunctionName = aws_lambda_function.fn["dispatch"].function_name }
      comparison  = "LessThanThreshold", threshold = 1, missing = "breaching"
    }
    digest-fallback = {
      description = "The digest agent failed and the email fell back to the keyword list."
      namespace   = "QuickRead", metric = "DigestFallback", stat = "Maximum", period = 3600, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    web-errors = {
      description = "The web Lambda raised an error."
      namespace   = "AWS/Lambda", metric = "Errors", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["web"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    story-errors = {
      description = "QuickRead could not load story history or compare all related articles."
      namespace   = "QuickRead", metric = "StoryErrors", stat = "Sum", period = 3600, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    memory-errors = {
      description = "The story memory (embeddings or S3 Vectors) failed during the daily run, so repeat-story dedup was weakened."
      namespace   = "QuickRead", metric = "MemoryErrors", stat = "Sum", period = 3600, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    chat-failed = {
      description = "A topics chat from the web view failed."
      namespace   = "QuickRead", metric = "ChatFailed", stat = "Sum", period = 3600, periods = 1, dimensions = {}
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    # Live quality (specs/007-live-quality-evals). The judge publishes once a day; no data (skipped day) never alarms.
    live-quality = {
      description = "Live digest quality dropped: under 80% of today's sampled summaries are supported by their articles."
      namespace   = "QuickRead", metric = "LiveFaithfulness", stat = "Minimum", period = 3600, periods = 1, dimensions = {}
      comparison  = "LessThanThreshold", threshold = 0.8, missing = "notBreaching"
    }
    judge-failed = {
      description = "The live quality judge raised an error, so today's digest has no quality score."
      namespace   = "AWS/Lambda", metric = "Errors", stat = "Sum", period = 3600, periods = 1
      dimensions  = { FunctionName = aws_lambda_function.fn["judge"].function_name }
      comparison  = "GreaterThanOrEqualToThreshold", threshold = 1, missing = "notBreaching"
    }
    canary-failed = {
      description = "The web view sign-in canary failed two hours in a row (CloudWatch Synthetics quickread-web shows the step)."
      namespace   = "CloudWatchSynthetics", metric = "SuccessPercent", stat = "Average", period = 3600, periods = 2
      dimensions  = { CanaryName = aws_synthetics_canary.web.name }
      comparison  = "LessThanThreshold", threshold = 100, missing = "notBreaching"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "main" {
  for_each            = local.alarms
  alarm_name          = "quickread-${each.key}"
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = each.value.dimensions
  statistic           = each.value.stat
  period              = each.value.period
  evaluation_periods  = each.value.periods
  datapoints_to_alarm = each.value.periods
  comparison_operator = each.value.comparison
  threshold           = each.value.threshold
  treat_missing_data  = each.value.missing
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

# ---------------------------------------------------------------- dashboard

locals {
  search = "SEARCH('%s', '%s', %d)"
  dashboard_metric = {
    run = {
      title   = "Daily run", stat = "Sum", period = 86400
      metrics = [for m in ["Collected", "AlreadySent", "Repeats", "Candidates", "DigestItems", "FeedErrors", "DigestFallback", "MemoryErrors", "StoryErrors", "StoryTokens", "StoryCostUsd", "StorySeconds", "Update", "Correction", "Conflicting reports", "AudioFailed", "PodcastFallback", "ImagesStored"] : ["QuickRead", m]]
    }
    evals = {
      title   = "Golden set scores (make eval-live --publish)", stat = "Average", period = 86400
      metrics = [[{ id = "e", expression = format(local.search, "{QuickRead/Evals,Suite} Suite=\"golden\"", "Average", 86400) }]]
    }
    tokens = {
      title   = "Bedrock tokens", stat = "Sum", period = 3600
      metrics = [for i, m in ["InputTokenCount", "OutputTokenCount"] : [{ id = "t${i}", expression = format(local.search, "{AWS/Bedrock,ModelId} MetricName=\"${m}\"", "Sum", 3600) }]]
    }
    model = {
      title   = "Bedrock calls, throttles, latency (ms)", stat = "Sum", period = 3600
      metrics = [for i, m in [["Invocations", "Sum"], ["InvocationThrottles", "Sum"], ["InvocationLatency", "Average"]] : [{ id = "m${i}", expression = format(local.search, "{AWS/Bedrock,ModelId} MetricName=\"${m[0]}\"", m[1], 3600) }]]
    }
    runtime = {
      title   = "AgentCore runtime", stat = "Sum", period = 3600
      metrics = [for i, m in ["Invocations", "Latency", "SystemErrors", "UserErrors"] : [{ id = "r${i}", expression = format(local.search, "Namespace=\"bedrock-agentcore\" MetricName=\"${m}\"", m == "Latency" ? "Average" : "Sum", 3600) }]]
    }
    lambda = {
      title   = "Lambdas", stat = "Sum", period = 3600
      metrics = [for p in setproduct(keys(local.functions), ["Invocations", "Errors"]) : ["AWS/Lambda", p[1], "FunctionName", "quickread-${p[0]}"]]
    }
    agent = {
      title   = "Agent call (s) and chat failures", stat = "Maximum", period = 3600
      metrics = [["QuickRead", "AgentSeconds"], ["QuickRead", "ChatFailed", { stat = "Sum" }]]
    }
    quality = {
      title   = "Live vs golden faithfulness (judge, 0-1)", stat = "Average", period = 86400
      metrics = [["QuickRead", "LiveFaithfulness"], ["QuickRead", "LiveNumbersInSource"], ["QuickRead/Evals", "summary faithfulness (judge)", "Suite", "golden"]]
    }
    canary = {
      title   = "Sign-in canary: success % and duration (ms)", stat = "Average", period = 3600
      metrics = [["CloudWatchSynthetics", "SuccessPercent", "CanaryName", "quickread-web"], ["CloudWatchSynthetics", "Duration", "CanaryName", "quickread-web", { yAxis = "right" }]]
    }
    feedback = {
      # specs/007-digest-feedback: the metrics are ±1 deltas, so their sums equal the stored ratings
      title = "Owner feedback per week (count, approval %)", stat = "Sum", period = 604800
      metrics = [
        ["QuickRead", "FeedbackUseful", { id = "u", label = "Useful" }],
        ["QuickRead", "FeedbackNotUseful", { id = "d", label = "Not for me" }],
        [{ id = "a", expression = "IF(u + d > 0, 100 * u / (u + d))", label = "Approval %", yAxis = "right" }],
      ]
    }
    guardrail = {
      title   = "Guardrail: articles held back, summaries sent back", stat = "Sum", period = 86400
      metrics = [["QuickRead", "GuardrailBlocked"], ["QuickRead", "GuardrailUngrounded"]]
    }
  }
  dashboard_order = ["quality", "canary", "run", "evals", "tokens", "model", "runtime", "lambda", "agent", "feedback", "guardrail"]
}

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "quickread"
  dashboard_body = jsonencode({
    widgets = concat(
      [{
        type = "text", x = 0, y = 0, width = 24, height = 2
        properties = {
          markdown = "## QuickRead\nTraces: **Application Signals → Transaction Search** (try span name `invoke_agent digest`) · Agents: **GenAI Observability → Bedrock AgentCore** · SLOs: **Application Signals → Service level objectives** · Canary: **Synthetics → quickread-web** · Alarms email the owner."
        }
      }],
      [for i, k in local.dashboard_order : {
        type       = "metric", x = (i % 2) * 12, y = 2 + floor(i / 2) * 6, width = 12, height = 6
        properties = merge(local.dashboard_metric[k], { region = var.region, view = "timeSeries" })
      }],
      [{
        type = "log", x = (length(local.dashboard_order) % 2) * 12, y = 2 + floor(length(local.dashboard_order) / 2) * 6, width = 12, height = 6
        properties = {
          title  = "Recent errors"
          region = var.region
          view   = "table"
          query  = "SOURCE '${aws_cloudwatch_log_group.fn["daily"].name}' | SOURCE '${aws_cloudwatch_log_group.fn["web"].name}' | SOURCE '${aws_cloudwatch_log_group.fn["judge"].name}' | SOURCE '${aws_cloudwatch_log_group.fn["dispatch"].name}' | SOURCE '${aws_cloudwatch_log_group.fn["cleanup"].name}' | fields @timestamp, @log, level | filter level = 'ERROR' or @message like /Traceback/ | sort @timestamp desc | limit 20"
        }
      }],
    )
  })
}
