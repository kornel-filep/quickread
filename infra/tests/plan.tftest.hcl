# Offline plan with mocked providers: checks wiring and the safety settings, no AWS calls.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { id = "quickread-code-test", arn = "arn:aws:s3:::quickread-code-test" }
  }
  mock_resource "aws_bedrockagentcore_agent_runtime" {
    defaults = { agent_runtime_arn = "arn:aws:bedrock-agentcore:eu-central-1:123456789012:runtime/quickread_agents-abc" }
  }
  mock_resource "aws_sesv2_email_identity" {
    defaults = { arn = "arn:aws:ses:eu-central-1:123456789012:identity/owner@example.com" }
  }
  mock_data "aws_route53_zone" {
    defaults = { zone_id = "Z0TEST" }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:eu-central-1:123456789012:table/quickread" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:x" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/x" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:quickread/web-abc" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:eu-central-1:123456789012:function:x" }
  }
  mock_resource "aws_bedrock_guardrail" {
    defaults = { guardrail_id = "gr-test", guardrail_arn = "arn:aws:bedrock:eu-central-1:123456789012:guardrail/gr-test", version = "DRAFT" }
  }
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:eu-central-1:123456789012:quickread-alerts" }
  }
}
mock_provider "aws" {
  alias = "us_east_1"
  mock_resource "aws_acm_certificate" {
    defaults = {
      arn = "arn:aws:acm:us-east-1:123456789012:certificate/test"
      domain_validation_options = [{
        domain_name = "quickread.example.com", resource_record_name = "_x.quickread.example.com.", resource_record_type = "CNAME", resource_record_value = "_y.acm-validations.aws."
      }]
    }
  }
}
mock_provider "random" {}

# Easy DKIM tokens exist only after apply; the DKIM records index them.
override_resource {
  target = aws_sesv2_email_identity.domain
  values = { arn = "arn:aws:ses:eu-central-1:123456789012:identity/example.com", dkim_signing_attributes = { tokens = ["t1", "t2", "t3"] } }
}
mock_provider "awscc" {}

variables {
  email      = "owner@example.com"
  feeds      = ["https://example.com/feed.xml"]
  code_zip   = "tests/fake-code.bin"
  agent_zip  = "tests/fake-code.bin"
  canary_zip = "tests/fake-code.bin"
  domain     = "example.com"
}

run "plan" {
  command = plan

  assert {
    condition     = aws_dynamodb_table.main.deletion_protection_enabled && aws_dynamodb_table.main.point_in_time_recovery[0].enabled
    error_message = "topic data must be protected from deletion"
  }
  assert {
    condition     = aws_scheduler_schedule.daily.target[0].retry_policy[0].maximum_retry_attempts == 0
    error_message = "retries could send the digest twice"
  }
  assert {
    condition = (aws_s3_bucket_public_access_block.ledger.restrict_public_buckets && aws_s3_bucket_versioning.ledger.versioning_configuration[0].status == "Enabled"
    && aws_athena_workgroup.ledger.configuration[0].enforce_workgroup_configuration)
    error_message = "the quality ledger must be private and versioned, and its workgroup settings enforced (specs/010-quality-ledger)"
  }
  assert {
    condition = alltrue([for name, f in aws_lambda_function.fn :
      try(f.environment[0].variables.LEDGER_BUCKET == aws_s3_bucket.ledger.id, false) == contains(["daily", "judge"], name)
      && f.environment[0].variables.GIT_SHA == var.git_sha
      && f.environment[0].variables.OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT == "false"
      && !contains(keys(f.environment[0].variables), "WEB_SECRET_ID")
      && !anytrue([for st in data.aws_iam_policy_document.fn[name].statement : contains(st.actions, "secretsmanager:GetSecretValue")])
    ])
    error_message = "No reader job can get the legacy secret or log GenAI content. Only ledger writers get its bucket."
  }
  assert {
    condition = (aws_lambda_function.fn["dispatch"].environment[0].variables.FEEDS == jsonencode(local.feeds)
      && alltrue([for url in ["https://example.com/feed.xml", "https://telex.hu/rss", "https://hvg.hu/rss", "https://24.hu/feed/"] : contains(local.feeds, url)])
      && length(local.feeds) == 12 && !contains(keys(aws_lambda_function.fn["daily"].environment[0].variables), "FEEDS")
      && aws_scheduler_schedule.daily.target[0].arn == aws_lambda_function.fn["dispatch"].arn
      && aws_scheduler_schedule.daily.schedule_expression == "cron(0 7 * * ? *)"
      && aws_scheduler_schedule.daily.schedule_expression_timezone == "Europe/Budapest"
      && aws_lambda_function.fn["daily"].reserved_concurrent_executions == 5
      && anytrue([for st in data.aws_iam_policy_document.fn["daily"].statement : contains(st.actions, "bedrock:InvokeModel") && anytrue([for r in st.resources : strcontains(r, "nova-pro")])])
      && aws_lambda_function.fn["web"].environment[0].variables.DAILY_FUNCTION == aws_lambda_function.fn["daily"].function_name
    && aws_lambda_function.fn["dispatch"].environment[0].variables.DAILY_FUNCTION == aws_lambda_function.fn["daily"].function_name)
    error_message = "Run one shared collection of existing and new feeds, with a bounded worker for scheduled and immediate digests."
  }
  assert {
    condition = (aws_scheduler_schedule.cleanup.schedule_expression == "rate(1 hour)" &&
      aws_lambda_function.fn["cleanup"].handler == "quickread.lifecycle.handler" &&
      aws_s3_bucket_versioning.audio.versioning_configuration[0].status == "Enabled" &&
      contains(keys(aws_cloudwatch_metric_alarm.main), "cleanup-failed")
    )
    error_message = "Retry erasure every hour. Keep media versions recoverable and covered by the eraser."
  }
  assert {
    condition = alltrue([for f in aws_lambda_function.fn : f.tracing_config[0].mode == "Active" && contains(f.layers, var.adot_layer_arn)
    && f.environment[0].variables.AWS_LAMBDA_EXEC_WRAPPER == "/opt/otel-instrument" && f.logging_config[0].log_format == "JSON"])
    error_message = "every Lambda must be traced with ADOT and log JSON"
  }
  assert {
    condition     = aws_xray_trace_segment_destination.logs.destination == "CloudWatchLogs"
    error_message = "Transaction Search must be on"
  }
  assert {
    condition = (aws_cloudwatch_log_group.model_invocations.retention_in_days == 30 &&
    !strcontains(aws_cloudwatch_dashboard.main.dashboard_body, "model-invocations"))
    error_message = "Expire legacy prompt logs and remove content links from the dashboard."
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.main["learning-cost"].threshold == 100 && aws_lambda_function.fn["daily"].environment[0].variables.LEARNING_MODEL_ID == "gpt-6-luna"
    error_message = "Use the learning provider independently and alert at USD 100."
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.main) == 20 && aws_cloudwatch_metric_alarm.main["story-errors"].metric_name == "StoryErrors" && alltrue([for a in aws_cloudwatch_metric_alarm.main : a.alarm_actions == toset([aws_sns_topic.alerts.arn])])
    error_message = "every alarm must email the owner"
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.main["daily-missing"].treat_missing_data == "breaching" && aws_cloudwatch_metric_alarm.main["daily-missing"].period * aws_cloudwatch_metric_alarm.main["daily-missing"].evaluation_periods > 86400 && aws_sns_topic_subscription.owner.endpoint == "owner@example.com"
    error_message = "a missing daily run must alarm, to the owner"
  }
  assert {
    condition     = length(jsondecode(aws_cloudwatch_dashboard.main.dashboard_body).widgets) == 13
    error_message = "dashboard must render all widgets"
  }
  # Live quality (specs/007-live-quality-evals)
  assert {
    condition = (aws_lambda_function.fn["judge"].handler == "quickread.judge.handler"
      && aws_scheduler_schedule.judge.schedule_expression == "cron(0 9 * * ? *)" && aws_scheduler_schedule.judge.target[0].retry_policy[0].maximum_retry_attempts == 0
    && alltrue([for st in data.aws_iam_policy_document.fn["judge"].statement : !contains(st.actions, "bedrock:InvokeModel") || alltrue([for r in st.resources : strcontains(r, "nova-pro")])]))
    error_message = "the judge runs daily after the digest, never retries, and may call only the Nova Pro judge"
  }
  assert {
    condition     = aws_cloudwatch_metric_alarm.main["live-quality"].threshold == 0.8 && aws_cloudwatch_metric_alarm.main["live-quality"].treat_missing_data == "notBreaching" && aws_cloudwatch_metric_alarm.main["canary-failed"].evaluation_periods == 2
    error_message = "live quality alarms under 0.8 but not on skipped days; the canary alarms after two failed hours"
  }
  assert {
    condition = (aws_synthetics_canary.web.schedule[0].expression == "rate(1 hour)" && aws_synthetics_canary.web.success_retention_period == 30
      && aws_synthetics_canary.web.run_config[0].environment_variables.CANARY_SECRET_ID == aws_secretsmanager_secret.canary.id && aws_secretsmanager_secret.canary.name == "quickread/canary"
      && !contains(keys(aws_synthetics_canary.web.run_config[0].environment_variables), "PASSWORD")
    && aws_s3_bucket_lifecycle_configuration.canary.rule[0].expiration[0].days == 30)
    error_message = "the canary runs hourly, reads the password from the secret at run time, and keeps artifacts 30 days"
  }
  assert {
    condition     = { for k, o in awscc_applicationsignals_service_level_objective.main : k => [o.goal.attainment_goal, o.goal.interval.rolling_interval.duration, o.goal.interval.rolling_interval.duration_unit] } == { web-availability = [99, 30, "DAY"], sign-in = [95, 30, "DAY"], digest-faithful = [90, 30, "DAY"] }
    error_message = "three SLOs: web 99%, sign-in 95%, digest faithfulness 90%, rolling 30 days"
  }
  assert {
    condition = (aws_s3vectors_index.stories.dimension == 1024 && aws_s3vectors_index.stories.distance_metric == "cosine"
    && aws_lambda_function.fn["daily"].environment[0].variables.MEMORY_BUCKET == "quickread-memory")
    error_message = "story memory: 1024-d cosine index (memory.DIMENSION), reachable from the daily run (the agents: modules/agents tests)"
  }
  assert {
    condition     = strcontains(aws_cloudwatch_dashboard.main.dashboard_body, "GuardrailBlocked") && strcontains(aws_cloudwatch_dashboard.main.dashboard_body, "GuardrailUngrounded")
    error_message = "the dashboard must chart the guardrail metrics"
  }
  assert {
    condition = alltrue([for f in data.aws_iam_policy_document.fn : alltrue([for st in f.statement :
      alltrue([for c in st.condition : c.variable == "dynamodb:LeadingKeys"])
      && one([for c in st.condition : c.values if c.test == "Null"]) == tolist(["false"])
      && length(setintersection(toset(one([for c in st.condition : c.values if c.test == "ForAllValues:StringLike"])), toset(["*", "DIGEST", "TOPIC", "HISTORY", "FEEDBACK", "SEEN"]))) == 0
      if anytrue([for action in st.actions : startswith(action, "dynamodb:") && action != "dynamodb:DescribeTable"])
    ])])
    error_message = "Limit each function to specific partition keys. Keep the legacy catalogue inaccessible."
  }
  assert {
    condition = alltrue([for st in data.aws_iam_policy_document.fn["web"].statement :
      alltrue([for c in st.condition : !contains(c.values, "DIGEST#*") && !contains(c.values, "CONTROL")])
      if length(setintersection(toset(st.actions), toset(["dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem"]))) > 0
      ]) && alltrue([for st in data.aws_iam_policy_document.fn["judge"].statement :
      !anytrue([for a in st.actions : contains(["dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:UpdateItem", "dynamodb:Scan"], a)])
    ])
    error_message = "The web service cannot write digests or open registration. The judge cannot change reader data."
  }
  assert {
    condition = (contains(local.db_grants.daily.PutItem, "SEEN#*")
      && contains(local.db_grants.daily.ConditionCheckItem, "ACCOUNT")
    && contains(local.db_grants.daily.ConditionCheckItem, "CONTROL"))
    error_message = "The daily worker must check account and migration state in the transaction with the digest and repeat markers."
  }
  assert {
    condition = (contains(local.db_grants.web.UpdateItem, "SESSION")
      && contains(local.db_grants.web.GetItem, "MFA")
    && contains(local.db_grants.web.DeleteItem, "MFA"))
    error_message = "The reader checks MFA enrollment, consumes it once and enforces session inactivity limits."
  }
  assert {
    condition = (aws_lambda_function.fn["daily"].environment[0].variables.WEB_URL == "https://quickread.example.com/"
    && aws_synthetics_canary.web.run_config[0].environment_variables.WEB_URL == "https://quickread.example.com/")
    error_message = "email links and the canary must use the web view's domain (specs/009-custom-domain)"
  }
  assert {
    condition = (aws_cloudfront_distribution.web.aliases == toset(["quickread.example.com"])
      && one(aws_cloudfront_distribution.web.default_cache_behavior).viewer_protocol_policy == "redirect-to-https"
      && one(aws_cloudfront_distribution.web.default_cache_behavior).cache_policy_id == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
      && one(aws_cloudfront_distribution.web.default_cache_behavior).origin_request_policy_id == "b689b0a8-53d0-40ab-baf2-68738e2966ac"
      && one(aws_cloudfront_distribution.web.viewer_certificate).minimum_protocol_version == "TLSv1.2_2021"
    && one(aws_cloudfront_distribution.web.viewer_certificate).acm_certificate_arn == aws_acm_certificate_validation.web.certificate_arn)
    error_message = "the web view's front door must be HTTPS-only with a validated certificate and never cache (signed-in pages)"
  }
  assert {
    condition = (aws_lambda_function.fn["daily"].environment[0].variables.SENDER == "quickread@example.com"
      && aws_route53_record.dmarc.records == toset(["v=DMARC1; p=quarantine"])
      && aws_sesv2_email_identity_mail_from_attributes.domain.mail_from_domain == "mail.example.com"
    && length(aws_route53_record.dkim) == 3)
    error_message = "the digest must be sent from the domain with DKIM, an aligned MAIL FROM and DMARC (specs/009-custom-domain)"
  }
  assert {
    condition = (
      alltrue([for k in ["web", "daily"] :
        contains(local.db_grants[k].PutItem, "LIMIT") &&
        anytrue([for st in data.aws_iam_policy_document.fn[k].statement : contains(st.actions, "ses:GetAccount")]) &&
        anytrue([for st in data.aws_iam_policy_document.fn[k].statement :
          contains(st.actions, "ses:SendEmail") && st.resources == toset([
            "arn:aws:ses:eu-central-1:123456789012:identity/example.com",
            "arn:aws:ses:eu-central-1:123456789012:identity/*@*"
          ]) && one(st.condition).test == "StringEquals" && one(st.condition).variable == "ses:FromAddress" && one(one(st.condition).values) == local.sender
        ])
      ])
      && anytrue([for st in data.aws_iam_policy_document.fn["web"].statement :
        contains(st.actions, "ses:CreateEmailIdentity") && endswith(one(st.resources), ":identity/*@*") && anytrue([for c in st.condition : c.variable == "aws:RequestTag/Project" && one(c.values) == "quickread-reader"])
      ])
      && anytrue([for st in data.aws_iam_policy_document.fn["cleanup"].statement :
        contains(st.actions, "ses:DeleteEmailIdentity") && endswith(one(st.resources), ":identity/*@*") && one(st.condition).variable == "aws:ResourceTag/Project" && one(one(st.condition).values) == "quickread-reader"
      ])
      && alltrue([for k, f in data.aws_iam_policy_document.fn : alltrue([for st in f.statement : k == "cleanup" || !contains(st.actions, "ses:DeleteEmailIdentity")])])
    )
    error_message = "Authorize the SES sandbox recipient and sender, enforce the QuickRead From address and manage only tagged identities."
  }
  assert {
    condition = (aws_s3_bucket_public_access_block.audio.block_public_acls && aws_s3_bucket_public_access_block.audio.block_public_policy
      && aws_s3_bucket_public_access_block.audio.ignore_public_acls && aws_s3_bucket_public_access_block.audio.restrict_public_buckets
    && aws_lambda_function.fn["daily"].environment[0].variables.AUDIO_BUCKET == aws_s3_bucket.audio.id && aws_lambda_function.fn["web"].environment[0].variables.AUDIO_BUCKET == aws_s3_bucket.audio.id)
    error_message = "the audio bucket must be private and reach both Lambdas (specs/007-polly-audio-digest)"
  }
  assert {
    condition = (anytrue([for st in data.aws_iam_policy_document.fn["daily"].statement : contains(st.actions, "s3:PutObject") && contains(st.resources, "${aws_s3_bucket.audio.arn}/images/????????????????????????????????/*")])
    && anytrue([for st in data.aws_iam_policy_document.fn["web"].statement : contains(st.actions, "s3:GetObject") && contains(st.resources, "${aws_s3_bucket.audio.arn}/images/????????????????????????????????/*")]))
    error_message = "the daily run must store article pictures and the web view sign them, under images/ only (specs/012-article-pictures)"
  }
  assert {
    condition     = aws_secretsmanager_secret.openai.name == "quickread/openai" && aws_secretsmanager_secret.anthropic.name == "quickread/anthropic" && var.model_id == "eu.amazon.nova-2-lite-v1:0"
    error_message = "the Anthropic key secret exists (specs/013-claude-provider; the runtime's grant: modules/agents tests), and the agents stay on Nova by default"
  }
  assert {
    condition = (aws_cognito_user_pool.readers.admin_create_user_config[0].allow_admin_create_user_only
      && aws_cognito_user_pool.readers.mfa_configuration == "OPTIONAL"
      && aws_cognito_user_pool.readers.software_token_mfa_configuration[0].enabled
      && aws_cognito_user_pool.readers.deletion_protection == "ACTIVE"
      && aws_cognito_user_pool.readers.password_policy[0].minimum_length >= 15
      && one(aws_cognito_user_pool.readers.account_recovery_setting[0].recovery_mechanism).name == "admin_only"
      && aws_cognito_user_pool_client.web.generate_secret
      && aws_cognito_user_pool_client.web.explicit_auth_flows == toset(["ALLOW_ADMIN_USER_PASSWORD_AUTH"])
      && aws_cognito_user_pool_client.web.prevent_user_existence_errors == "ENABLED"
      && aws_lambda_function.fn["web"].environment[0].variables.USER_POOL == aws_cognito_user_pool.readers.id
    && aws_lambda_function.fn["web"].environment[0].variables.CLIENT_ID == aws_cognito_user_pool_client.web.id)
    error_message = "Only the server can create accounts, sign in readers, manage recovery and enforce the owner's authenticator."
  }
  assert {
    condition = (aws_s3_bucket_public_access_block.demo.block_public_policy && aws_s3_bucket_public_access_block.demo.restrict_public_buckets
      && aws_cloudfront_distribution.demo.default_cache_behavior[0].viewer_protocol_policy == "redirect-to-https"
    && aws_cloudfront_distribution.demo.aliases == toset(["demo.example.com"]))
    error_message = "the talk deck (specs/025-demo-site) is served only through CloudFront over HTTPS at demo.<domain>"
  }
}

run "rejects_bad_feeds" {
  command = plan
  variables {
    feeds = ["file:///etc/passwd"]
  }
  expect_failures = [var.feeds]
}
