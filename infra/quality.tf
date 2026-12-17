# Production quality (specs/007-live-quality-evals): the hourly sign-in canary and three service level objectives.
# The live judge Lambda is in main.tf (local.functions); its alarms and the dashboard charts are in observability.tf.

# ---------------------------------------------------------------- Synthetics canary: sign in to the web view hourly

resource "aws_s3_object" "canary_code" {
  bucket      = aws_s3_bucket.code.id
  key         = "canary.zip"
  source      = var.canary_zip
  source_hash = filemd5(var.canary_zip)
  depends_on  = [aws_s3_bucket_versioning.code]
}

# Run results (logs, reports): kept 30 days, like the logs.
resource "aws_s3_bucket" "canary" {
  bucket_prefix = "quickread-canary-"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "canary" {
  bucket                  = aws_s3_bucket.canary.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "canary" {
  bucket = aws_s3_bucket.canary.id
  rule {
    id     = "expire"
    status = "Enabled"
    filter {}
    expiration {
      days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "canary" {
  statement {
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${aws_s3_bucket.canary.arn}/*"]
  }
  statement {
    actions   = ["s3:GetBucketLocation"]
    resources = [aws_s3_bucket.canary.arn]
  }
  statement {
    actions   = ["s3:ListAllMyBuckets"] # Synthetics checks the artifact bucket this way
    resources = ["*"]
  }
  statement {
    # shortcut: Synthetics names the log group /aws/lambda/cwsyn-quickread-web-<id> itself, so its retention is set by
    # the one-time loop in infra/README.md; import it if the canary is ever recreated.
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${format(local.arn_pfx, "logs")}:log-group:/aws/lambda/cwsyn-quickread-web-*"]
  }
  statement {
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["CloudWatchSynthetics"]
    }
  }
  statement {
    actions   = ["secretsmanager:GetSecretValue"] # the password is read at run time, never put in the canary's config
    resources = [aws_secretsmanager_secret.canary.arn]
  }
}

resource "aws_iam_role" "canary" {
  name               = "quickread-canary"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "canary" {
  role   = aws_iam_role.canary.id
  policy = data.aws_iam_policy_document.canary.json
}

# Always a supported runtime: AWS deprecates old ones and then refuses to create canaries on them (research R3).
data "aws_synthetics_runtime_version" "python" {
  prefix = "syn-python-selenium"
  latest = true
}

resource "aws_synthetics_canary" "web" {
  name                     = "quickread-web"
  artifact_s3_location     = "s3://${aws_s3_bucket.canary.id}/"
  execution_role_arn       = aws_iam_role.canary.arn
  handler                  = "canary.handler" # python/canary.py in canary.zip (scripts/build.sh)
  runtime_version          = data.aws_synthetics_runtime_version.python.version_name
  s3_bucket                = aws_s3_bucket.code.id
  s3_key                   = aws_s3_object.canary_code.key
  s3_version               = aws_s3_object.canary_code.version_id
  start_canary             = true
  delete_lambda            = true
  success_retention_period = 30
  failure_retention_period = 30

  schedule {
    expression = "rate(1 hour)"
  }

  run_config {
    timeout_in_seconds = 60
    environment_variables = {
      WEB_URL          = local.web_url # through the domain, so DNS, certificate and CloudFront are checked too
      CANARY_SECRET_ID = aws_secretsmanager_secret.canary.id
    }
  }

  depends_on = [aws_iam_role_policy.canary, aws_s3_bucket_lifecycle_configuration.canary]
}

# ---------------------------------------------------------------- service level objectives (Application Signals)

# Request-based on plain CloudWatch metrics: counts events, so a daily judge and an hourly canary work as well as the
# per-request web Lambda (research R2). awscc, because hashicorp/aws has no SLO resource (research R1).
locals {
  canary_dims = [{ name = "CanaryName", value = aws_synthetics_canary.web.name }]
  web_dims    = [{ name = "FunctionName", value = aws_lambda_function.fn["web"].function_name }]
  slos = {
    web-availability = {
      description = "Web view requests that end without an error."
      goal        = 99
      total       = [{ id = "total", return_data = true, metric_stat = { metric = { namespace = "AWS/Lambda", metric_name = "Invocations", dimensions = local.web_dims }, period = 60, stat = "Sum" } }]
      bad         = [{ id = "bad", return_data = true, metric_stat = { metric = { namespace = "AWS/Lambda", metric_name = "Errors", dimensions = local.web_dims }, period = 60, stat = "Sum" } }]
    }
    sign-in = {
      description = "Hourly canary runs that sign in and list digests within 10 seconds."
      goal        = 95
      total       = [{ id = "total", return_data = true, metric_stat = { metric = { namespace = "CloudWatchSynthetics", metric_name = "SuccessPercent", dimensions = local.canary_dims }, period = 60, stat = "SampleCount" } }]
      bad = [ # each run reports SuccessPercent 0 or 100, so failed runs = runs - sum/100
        { id = "runs", return_data = false, metric_stat = { metric = { namespace = "CloudWatchSynthetics", metric_name = "SuccessPercent", dimensions = local.canary_dims }, period = 60, stat = "SampleCount" } },
        { id = "ok", return_data = false, metric_stat = { metric = { namespace = "CloudWatchSynthetics", metric_name = "SuccessPercent", dimensions = local.canary_dims }, period = 60, stat = "Sum" } },
        { id = "bad", return_data = true, expression = "runs - ok / 100" },
      ]
    }
    digest-faithful = {
      description = "Sampled live digest summaries the judge finds fully supported by their articles."
      goal        = 90
      total       = [{ id = "total", return_data = true, metric_stat = { metric = { namespace = "QuickRead", metric_name = "LiveJudged" }, period = 60, stat = "Sum" } }]
      bad         = [{ id = "bad", return_data = true, metric_stat = { metric = { namespace = "QuickRead", metric_name = "LiveUnsupported" }, period = 60, stat = "Sum" } }]
    }
  }
}

resource "awscc_applicationsignals_service_level_objective" "main" {
  for_each    = local.slos
  name        = "quickread-${each.key}"
  description = each.value.description
  request_based_sli = {
    request_based_sli_metric = {
      total_request_count_metric     = each.value.total
      monitored_request_count_metric = { bad_count_metric = each.value.bad }
    }
  }
  goal = {
    attainment_goal = each.value.goal
    interval        = { rolling_interval = { duration = 30, duration_unit = "DAY" } }
  }
  tags = [{ key = "Project", value = "quickread" }] # awscc has no default_tags; the resource group finds it by this
}
