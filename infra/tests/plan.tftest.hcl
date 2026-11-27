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
  values = { dkim_signing_attributes = { tokens = ["t1", "t2", "t3"] } }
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
    condition     = alltrue([for f in aws_lambda_function.fn : f.environment[0].variables.LEDGER_BUCKET == aws_s3_bucket.ledger.id && f.environment[0].variables.GIT_SHA == var.git_sha])
    error_message = "every Lambda must know the ledger bucket and the deployed commit"
  }
  assert {
    condition     = aws_lambda_function.fn["daily"].environment[0].variables.FEEDS == jsonencode(["https://example.com/feed.xml"])
    error_message = "feeds must reach the daily Lambda"
  }
  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_artifact[0].code_configuration[0].entry_point == tolist(["opentelemetry-instrument", "main.py"])
    error_message = "runtime must start main.py under ADOT (specs/006-observability-evals)"
  }
  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_artifact[0].code_configuration[0].code[0].s3[0].prefix == "agent.zip"
    error_message = "runtime must run the zip that contains ADOT"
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
    condition = (aws_bedrock_model_invocation_logging_configuration.main.logging_config[0].text_data_delivery_enabled
      && !aws_bedrock_model_invocation_logging_configuration.main.logging_config[0].image_data_delivery_enabled
    && aws_cloudwatch_log_group.model_invocations.retention_in_days == 30)
    error_message = "model invocation logging: text only, 30 days"
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.main) == 9 && alltrue([for a in aws_cloudwatch_metric_alarm.main : a.alarm_actions == toset([aws_sns_topic.alerts.arn])])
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
      && aws_synthetics_canary.web.run_config[0].environment_variables.WEB_SECRET_ID == aws_secretsmanager_secret.web.id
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
      && aws_lambda_function.fn["daily"].environment[0].variables.MEMORY_BUCKET == "quickread-memory"
    && aws_bedrockagentcore_agent_runtime.agents.environment_variables.MEMORY_BUCKET == "quickread-memory")
    error_message = "story memory: 1024-d cosine index (memory.DIMENSION), reachable from the daily run and the agents"
  }
  assert {
    condition     = strcontains(aws_cloudwatch_dashboard.main.dashboard_body, "GuardrailBlocked") && strcontains(aws_cloudwatch_dashboard.main.dashboard_body, "GuardrailUngrounded")
    error_message = "the dashboard must chart the guardrail metrics"
  }
  assert {
    condition = (one([for f in aws_bedrock_guardrail.agents.content_policy_config[0].filters_config : f if f.type == "PROMPT_ATTACK"]).input_strength == "HIGH"
      && aws_bedrock_guardrail.agents.content_policy_config[0].tier_config[0].tier_name == "STANDARD"
    && one(aws_bedrock_guardrail.agents.contextual_grounding_policy_config[0].filters_config).type == "GROUNDING")
    error_message = "guardrail: prompt attacks (STANDARD tier) and grounding (specs/007-bedrock-guardrails)"
  }
  assert {
    condition     = contains(keys(aws_bedrockagentcore_agent_runtime.agents.environment_variables), "GUARDRAIL_ID")
    error_message = "the agents must get the guardrail id"
  }
  assert {
    condition = alltrue([for st in data.aws_iam_policy_document.fn["web"].statement : !contains(st.actions, "dynamodb:PutItem") || (
      length(st.actions) == 1 && one(st.condition).variable == "dynamodb:LeadingKeys" && length(one(st.condition).values) == 1 && contains(one(st.condition).values, "FEEDBACK")
    )]) && anytrue([for st in data.aws_iam_policy_document.fn["web"].statement : contains(st.actions, "dynamodb:PutItem")])
    error_message = "the web Lambda may write owner ratings only, never topics or digests (specs/007-digest-feedback)"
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
      && length(aws_route53_record.dkim) == 3
    && anytrue([for st in data.aws_iam_policy_document.fn["daily"].statement : contains(st.actions, "ses:SendEmail") && length(st.resources) == 2]))
    error_message = "the digest must be sent from the domain with DKIM, an aligned MAIL FROM and DMARC (specs/009-custom-domain)"
  }
  assert {
    condition = (aws_s3_bucket_public_access_block.audio.block_public_acls && aws_s3_bucket_public_access_block.audio.block_public_policy
      && aws_s3_bucket_public_access_block.audio.ignore_public_acls && aws_s3_bucket_public_access_block.audio.restrict_public_buckets
    && aws_lambda_function.fn["daily"].environment[0].variables.AUDIO_BUCKET == aws_s3_bucket.audio.id && aws_lambda_function.fn["web"].environment[0].variables.AUDIO_BUCKET == aws_s3_bucket.audio.id)
    error_message = "the audio bucket must be private and reach both Lambdas (specs/007-polly-audio-digest)"
  }
  assert {
    condition = (anytrue([for st in data.aws_iam_policy_document.fn["daily"].statement : contains(st.actions, "s3:PutObject") && contains(st.resources, "${aws_s3_bucket.audio.arn}/images/*")])
    && anytrue([for st in data.aws_iam_policy_document.fn["web"].statement : contains(st.actions, "s3:GetObject") && contains(st.resources, "${aws_s3_bucket.audio.arn}/images/*")]))
    error_message = "the daily run must store article pictures and the web view sign them, under images/ only (specs/012-article-pictures)"
  }
  assert {
    condition = (aws_secretsmanager_secret.anthropic.name == "quickread/anthropic"
      && aws_bedrockagentcore_agent_runtime.agents.environment_variables.MODEL_ID == "eu.amazon.nova-2-lite-v1:0"
    && anytrue([for st in data.aws_iam_policy_document.agent.statement : contains(st.actions, "secretsmanager:GetSecretValue") && st.resources == toset([aws_secretsmanager_secret.anthropic.arn])]))
    error_message = "the runtime can read the Anthropic key secret (specs/013-claude-provider), and the agents stay on Nova by default"
  }
  assert {
    condition     = random_password.web.length >= 32
    error_message = "web password must be long"
  }
}

run "rejects_bad_feeds" {
  command = plan
  variables {
    feeds = ["file:///etc/passwd"]
  }
  expect_failures = [var.feeds]
}
