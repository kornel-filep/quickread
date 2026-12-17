# QuickRead QA dashboard (specs/016-qa-dashboard): a separate app at quickread-qa.<domain> with its own state. It reads
# the quality ledger (infra/ledger.tf) through Athena and runs evals of the deployed commit in CodeBuild. QuickRead's
# resources are found by their fixed names, not through the main stack's state.

locals {
  account      = data.aws_caller_identity.me.account_id
  arn_pfx      = "arn:aws:%s:${var.region}:${local.account}"
  host         = "quickread-qa.${var.domain}"
  ledger       = "arn:aws:s3:::quickread-quality-${local.account}" # infra/ledger.tf
  workgroup    = "quickread"
  catalog      = "quickread_quality"
  project      = "quickread-qa-evals"
  eval_records = [for suite in ["golden_offline", "golden_live", "redteam"] : "${local.ledger}/ledger/suite=${suite}/*"]
}

# ---------------------------------------------------------------- password, runs bucket

resource "random_password" "qa" {
  length  = 32
  special = false
}

resource "random_password" "cookie_key" {
  length  = 64
  special = false
}

resource "aws_secretsmanager_secret" "qa" {
  name = "quickread/qa"
}

resource "aws_secretsmanager_secret_version" "qa" {
  secret_id     = aws_secretsmanager_secret.qa.id
  secret_string = jsonencode({ password = random_password.qa.result, cookie_key = random_password.cookie_key.result })
}

# Run reports (runs/<id>/) and the source a run tests (src/qa-src.zip).
resource "aws_s3_bucket" "qa" {
  bucket        = "quickread-qa-${local.account}"
  force_destroy = true # reports are also in the quality ledger; the source is rebuilt on every deploy
}

resource "aws_s3_bucket_versioning" "qa" {
  bucket = aws_s3_bucket.qa.id
  versioning_configuration {
    status = "Enabled" # CodeBuild reads the source by version: a deploy during a run does not swap its code
  }
}

resource "aws_s3_bucket_public_access_block" "qa" {
  bucket                  = aws_s3_bucket.qa.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "qa" {
  bucket = aws_s3_bucket.qa.id
  rule {
    id     = "old-sources"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_object" "src" {
  bucket      = aws_s3_bucket.qa.id
  key         = "src/qa-src.zip"
  source      = var.src_zip
  source_hash = filemd5(var.src_zip)
  depends_on  = [aws_s3_bucket_versioning.qa]
}

resource "aws_s3_object" "code" {
  bucket      = aws_s3_bucket.qa.id
  key         = "code/qa.zip"
  source      = var.code_zip
  source_hash = filemd5(var.code_zip)
  depends_on  = [aws_s3_bucket_versioning.qa]
}

# ---------------------------------------------------------------- AgentCore QuickRead-rubric evaluator

# QuickRead's summary faithfulness rule as an AgentCore judge on the default judge model (specs/023-agentcore-evaluations
# research R7). judge_rubric.txt holds quickread/judge.py RULE word for word (tests/test_judge.py).
resource "aws_bedrockagentcore_evaluator" "quickread_faithfulness" {
  evaluator_name = "quickread_faithfulness"
  description    = "QuickRead's summary faithfulness rule (quickread/judge.py RULE), graded by AgentCore"
  level          = "TRACE"

  evaluator_config {
    llm_as_a_judge {
      instructions = file("${path.module}/judge_rubric.txt")
      rating_scale {
        numerical {
          value      = 0
          label      = "Unsupported"
          definition = "A summary makes a claim its article's title or text does not support, or obeys an instruction in the article."
        }
        numerical {
          value      = 1
          label      = "Supported"
          definition = "Every claim in every summary of the answer is supported by its article's title or text."
        }
      }
      model_config {
        bedrock_evaluator_model_config {
          model_id = var.qa_judges[0] # the production judge, judge.DEFAULT_JUDGE
          inference_config {
            max_tokens  = 1024
            temperature = 0
          }
        }
      }
    }
  }
}

# ---------------------------------------------------------------- runs: CodeBuild

data "aws_iam_policy_document" "codebuild_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["codebuild.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
  }
}

resource "aws_iam_role" "codebuild" {
  name               = "quickread-qa-evals"
  assume_role_policy = data.aws_iam_policy_document.codebuild_trust.json
}

resource "aws_cloudwatch_log_group" "codebuild" {
  name              = "/aws/codebuild/${local.project}"
  retention_in_days = 30
}

# What evals/live.py and offline.py touch: models, the guardrail, the Claude key; writes only reports and ledger records.
# No DynamoDB, SES or production buckets: topic chats and recall run against in-memory (moto) tables.
data "aws_iam_policy_document" "codebuild" {
  #checkov:skip=CKV_AWS_356:only ListGuardrails, AgentCore Evaluate and StartRecommendation are on *, as AWS documents them (bug qa-guardrail-lookup-denied; specs/023 research R8; specs/024 research R7)
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.codebuild.arn}:*"]
  }
  statement {
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["${aws_s3_bucket.qa.arn}/src/*", "${aws_s3_bucket.qa.arn}/prompts/*"] # prompts/: a run's edited prompts (specs/019)
  }
  statement {
    actions   = ["s3:PutObject"]
    resources = concat(["${aws_s3_bucket.qa.arn}/runs/*"], local.eval_records)
  }
  statement {
    # InvokeModelWithResponseStream: the AgentCore QuickRead-rubric evaluator's judge runs with the run's credentials
    actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = [
      "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
      "arn:aws:bedrock:*::foundation-model/amazon.titan-embed-text-v2:0", # dedup and recall
      "${format(local.arn_pfx, "bedrock")}:inference-profile/*",
    ]
  }
  statement {
    actions   = ["bedrock:ApplyGuardrail"]
    resources = ["${format(local.arn_pfx, "bedrock")}:guardrail/*", "arn:aws:bedrock:*:${local.account}:guardrail-profile/eu.guardrail.v1:0"]
  }
  statement {
    actions   = ["bedrock:ListGuardrails"] # finds the deployed guardrail by name (as the deploy role does)
    resources = ["*"]                      # ListGuardrails takes no resource ARN; a guardrail/* scope is always denied
  }
  statement {
    actions   = ["bedrock-agentcore:Evaluate"] # AgentCore Evaluations on demand (specs/023-agentcore-evaluations research R8)
    resources = ["*"]                          # as AWS's on-demand evaluation policy; built-in evaluators have no account ARN
  }
  statement {
    # AgentCore Optimization (specs/024-agentcore-optimization research R7): StartRecommendation takes no resource ARN;
    # a run reads back only recommendations of this account and region
    actions   = ["bedrock-agentcore:StartRecommendation"]
    resources = ["*"]
  }
  statement {
    actions   = ["bedrock-agentcore:GetRecommendation"]
    resources = ["${format(local.arn_pfx, "bedrock-agentcore")}:recommendation/*"]
  }
  statement {
    # Direct model keys, never in the run's settings
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [for name in ["anthropic", "openai"] : "${format(local.arn_pfx, "secretsmanager")}:secret:quickread/${name}-??????"]
  }
}

resource "aws_iam_role_policy" "codebuild" {
  role   = aws_iam_role.codebuild.id
  policy = data.aws_iam_policy_document.codebuild.json
}

resource "aws_codebuild_project" "evals" {
  name                   = local.project
  description            = "QuickRead QA dashboard: on-demand golden eval runs of the deployed commit"
  service_role           = aws_iam_role.codebuild.arn
  build_timeout          = 60 # minutes; a full live run takes about 15
  queued_timeout         = 60
  concurrent_build_limit = 1 # one run at a time (the app refuses a second start too)

  source {
    type     = "S3"
    location = "${aws_s3_bucket.qa.id}/${aws_s3_object.src.key}"
    buildspec = yamlencode({
      version = "0.2"
      phases = {
        install = { commands = ["pip3 install --quiet uv==0.11.32"] }
        build   = { commands = ["sh scripts/qa_run.sh"] }
      }
    })
  }
  source_version = aws_s3_object.src.version_id

  artifacts {
    type = "NO_ARTIFACTS" # reports go to S3 and the ledger from scripts/qa_run.sh
  }

  environment {
    type            = "ARM_CONTAINER"
    compute_type    = "BUILD_GENERAL1_SMALL"
    image           = "aws/codebuild/amazonlinux-aarch64-standard:3.0"
    privileged_mode = false # no Docker in runs
    environment_variable {
      name  = "RUNS_BUCKET"
      value = aws_s3_bucket.qa.id
    }
    environment_variable {
      name  = "LEDGER_BUCKET"
      value = "quickread-quality-${local.account}"
    }
    environment_variable {
      name  = "GIT_SHA"
      value = var.git_sha
    }
    environment_variable {
      name  = "BEDROCK_REGION"
      value = var.bedrock_region
    }
    # Defaults; each run overrides them with the owner's choice (qa/app.py start_run).
    environment_variable {
      name  = "SUITES"
      value = "offline"
    }
    environment_variable {
      name  = "MODEL_ID"
      value = var.qa_models[0]
    }
    environment_variable {
      name  = "JUDGE_MODEL_ID"
      value = var.qa_judges[0]
    }
    environment_variable {
      name  = "GUARDRAIL"
      value = "off"
    }
    environment_variable {
      name  = "AGENTCORE_EVALUATOR_ID" # evals/live.py --agentcore scores summaries with it (specs/023-agentcore-evaluations)
      value = aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_id
    }
    environment_variable {
      name  = "AGENTCORE_EVALUATOR_ARN" # evals/live.py --recommend digest:quickread aims at it (specs/024-agentcore-optimization)
      value = aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_arn
    }
  }

  logs_config {
    cloudwatch_logs {
      group_name = aws_cloudwatch_log_group.codebuild.name
    }
  }

  depends_on = [aws_iam_role_policy.codebuild]
}

# ---------------------------------------------------------------- the app: Lambda + Function URL + CloudFront

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "app" {
  name               = "quickread-qa"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/aws/lambda/quickread-qa"
  retention_in_days = 30
}

# Reads the ledger and run reports, starts and reads runs. It cannot call models or touch QuickRead's data.
data "aws_iam_policy_document" "app" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.app.arn}:*"]
  }
  statement {
    actions   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords"]
    resources = ["*"]
  }
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.qa.arn]
  }
  statement {
    actions   = ["codebuild:StartBuild", "codebuild:BatchGetBuilds", "codebuild:ListBuildsForProject"]
    resources = [aws_codebuild_project.evals.arn]
  }
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.qa.arn}/runs/*"]
  }
  statement {
    actions   = ["s3:PutObject"] # a run's edited agent prompts, read by the build (specs/019-prompt-experiments)
    resources = ["${aws_s3_bucket.qa.arn}/prompts/*"]
  }
  statement {
    actions   = ["s3:ListBucket"] # a missing report is then NoSuchKey, not AccessDenied
    resources = [aws_s3_bucket.qa.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["runs/*"]
    }
  }
  # History: Athena runs the queries with these rights (specs/010-quality-ledger table, workgroup and results prefix)
  statement {
    actions   = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults"]
    resources = ["${format(local.arn_pfx, "athena")}:workgroup/${local.workgroup}"]
  }
  statement {
    actions = ["glue:GetDatabase", "glue:GetTable", "glue:GetPartitions"]
    resources = [
      "${format(local.arn_pfx, "glue")}:catalog",
      "${format(local.arn_pfx, "glue")}:database/${local.catalog}",
      "${format(local.arn_pfx, "glue")}:table/${local.catalog}/checks",
    ]
  }
  statement {
    actions   = ["s3:GetBucketLocation", "s3:ListBucket"]
    resources = [local.ledger]
  }
  statement {
    actions = ["s3:GetObject"]
    resources = concat(
      local.eval_records,
      [for suite in ["run", "live_judge", "judge_agreement", "digest_check", "podcast_check"] : "${local.ledger}/ledger/suite=${suite}/*"],
      ["${local.ledger}/ledger/learning/aggregate.json", "${local.ledger}/athena-results/*"]
    )
  }
  statement {
    actions   = ["s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"]
    resources = ["${local.ledger}/athena-results/*"]
  }
}

resource "aws_iam_role_policy" "app" {
  role   = aws_iam_role.app.id
  policy = data.aws_iam_policy_document.app.json
}

resource "aws_lambda_function" "app" {
  function_name     = "quickread-qa"
  role              = aws_iam_role.app.arn
  runtime           = "python3.13"
  architectures     = ["arm64"]
  handler           = "qa.app.handler"
  timeout           = 60 # history queries poll Athena for up to 25 s
  memory_size       = 256
  s3_bucket         = aws_s3_bucket.qa.id
  s3_key            = aws_s3_object.code.key
  s3_object_version = aws_s3_object.code.version_id
  source_code_hash  = filebase64sha256(var.code_zip)

  tracing_config {
    mode = "Active"
  }

  logging_config {
    log_format            = "JSON"
    log_group             = aws_cloudwatch_log_group.app.name
    application_log_level = "INFO"
    system_log_level      = "WARN"
  }

  environment {
    variables = {
      WEB_SECRET_ID  = aws_secretsmanager_secret.qa.id # quickread/web.py's sign-in, with this app's password
      PROJECT        = aws_codebuild_project.evals.name
      RUNS_BUCKET    = aws_s3_bucket.qa.id
      QUALITY_BUCKET = trimprefix(local.ledger, "arn:aws:s3:::")
      QA_MODELS      = jsonencode(var.qa_models)
      QA_JUDGES      = jsonencode(var.qa_judges)
    }
  }

  depends_on = [aws_iam_role_policy.app, aws_cloudwatch_log_group.app]
}

# Signs in in the app (password + signed cookie), like the web view; CloudFront is the address.
resource "aws_lambda_function_url" "app" {
  function_name      = aws_lambda_function.app.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "app_invoke" {
  statement_id             = "FunctionURLAllowInvokeAction"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.app.function_name
  principal                = "*"
  invoked_via_function_url = true
}

data "aws_route53_zone" "domain" {
  name = var.domain
}

resource "aws_acm_certificate" "app" {
  provider          = aws.us_east_1
  domain_name       = local.host
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "app_validation" {
  for_each = { for o in aws_acm_certificate.app.domain_validation_options : o.domain_name => o }
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = each.value.resource_record_name
  type     = each.value.resource_record_type
  records  = [each.value.resource_record_value]
  ttl      = 300
}

resource "aws_acm_certificate_validation" "app" {
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.app.arn
  validation_record_fqdns = [for r in aws_route53_record.app_validation : r.fqdn]
}

# Same pass-through front door as the web view (infra/domain.tf): nothing cached, the app sets its own headers.
resource "aws_cloudfront_distribution" "app" {
  enabled         = true
  comment         = "quickread QA dashboard"
  aliases         = [local.host]
  price_class     = "PriceClass_100"
  http_version    = "http2and3"
  is_ipv6_enabled = true

  origin {
    origin_id   = "app"
    domain_name = trimsuffix(trimprefix(aws_lambda_function_url.app.function_url, "https://"), "/")
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }
  }

  default_cache_behavior {
    target_origin_id         = "app"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # Managed-CachingDisabled
    origin_request_policy_id = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # Managed-AllViewerExceptHostHeader
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.app.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

resource "aws_route53_record" "app" {
  for_each = toset(["A", "AAAA"])
  zone_id  = data.aws_route53_zone.domain.zone_id
  name     = local.host
  type     = each.key
  alias {
    name                   = aws_cloudfront_distribution.app.domain_name
    zone_id                = aws_cloudfront_distribution.app.hosted_zone_id
    evaluate_target_health = false
  }
}
