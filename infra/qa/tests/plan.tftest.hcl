# Offline plan with mocked providers (specs/016-qa-dashboard): address, one run at a time, least privilege.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_route53_zone" {
    defaults = { zone_id = "Z0TEST" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { id = "quickread-qa-123456789012", arn = "arn:aws:s3:::quickread-qa-123456789012" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:x" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/x" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:quickread/qa-abc" }
  }
  mock_resource "aws_codebuild_project" {
    defaults = { arn = "arn:aws:codebuild:eu-central-1:123456789012:project/quickread-qa-evals" }
  }
  mock_resource "aws_bedrockagentcore_evaluator" {
    defaults = { evaluator_id = "quickread_faithfulness-abc123", evaluator_arn = "arn:aws:bedrock-agentcore:eu-central-1:123456789012:evaluator/quickread_faithfulness-abc123" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://abc.lambda-url.eu-central-1.on.aws/" }
  }
}
mock_provider "aws" {
  alias = "us_east_1"
  mock_resource "aws_acm_certificate" {
    defaults = {
      arn = "arn:aws:acm:us-east-1:123456789012:certificate/test"
      domain_validation_options = [{
        domain_name = "quickread-qa.example.com", resource_record_name = "_x.quickread-qa.example.com.", resource_record_type = "CNAME", resource_record_value = "_y.acm-validations.aws."
      }]
    }
  }
}
mock_provider "random" {}

variables {
  domain   = "example.com"
  git_sha  = "abc1234"
  code_zip = "../tests/fake-code.bin"
  src_zip  = "../tests/fake-code.bin"
}

run "plan" {
  command = plan

  assert {
    condition     = aws_cloudfront_distribution.app.aliases == toset(["quickread-qa.example.com"]) && aws_acm_certificate.app.domain_name == "quickread-qa.example.com"
    error_message = "the dashboard lives at quickread-qa.<domain>"
  }
  assert {
    condition     = aws_codebuild_project.evals.concurrent_build_limit == 1 && aws_codebuild_project.evals.build_timeout == 60
    error_message = "one run at a time, and a stuck run stops after an hour"
  }
  assert {
    condition     = !aws_codebuild_project.evals.environment[0].privileged_mode && contains([for e in aws_codebuild_project.evals.environment[0].environment_variable : "${e.name}=${e.value}"], "GIT_SHA=abc1234")
    error_message = "runs are unprivileged and tagged with the deployed commit"
  }
  assert {
    condition     = jsondecode(aws_lambda_function.app.environment[0].variables.QA_MODELS)[0] == "eu.amazon.nova-2-lite-v1:0" && aws_lambda_function.app.environment[0].variables.WEB_SECRET_ID == aws_secretsmanager_secret.qa.id
    error_message = "the app gets the model allow-list and its own password, not the web view's"
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.qa.restrict_public_buckets && aws_cloudwatch_log_group.app.retention_in_days == 30 && aws_cloudwatch_log_group.codebuild.retention_in_days == 30
    error_message = "the runs bucket is private and every log group has a retention"
  }
  assert {
    condition = alltrue(flatten([for st in data.aws_iam_policy_document.app.statement : [
      for a in st.actions : !startswith(a, "bedrock:") && !startswith(a, "dynamodb:") && a != "s3:PutObject" || alltrue([for r in st.resources : endswith(r, "/athena-results/*") || r == "arn:aws:s3:::quickread-qa-123456789012/prompts/*"])
    ]]))
    error_message = "the app cannot call models or touch QuickRead's data; it writes only Athena results and runs' edited prompts"
  }
  assert {
    condition = alltrue(flatten([for st in concat(tolist(data.aws_iam_policy_document.app.statement), tolist(data.aws_iam_policy_document.codebuild.statement)) : [
      for r in st.resources : !endswith(r, "/ledger/*") && !strcontains(r, "/ledger/suite=feedback/") && !endswith(r, "/ledger/learning/*")
    ]]))
    error_message = "QA cannot use the legacy feedback or private learning reports."
  }
  assert {
    condition     = contains(var.qa_models, "gpt-6-luna") && contains(var.qa_judges, "gpt-6-luna") && var.qa_judges[0] == "eu.amazon.nova-pro-v1:0" && contains(one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "secretsmanager:GetSecretValue")]), "arn:aws:secretsmanager:eu-central-1:123456789012:secret:quickread/openai-??????")
    error_message = "QA can select Luna for either role and read its key."
  }
  assert {
    condition     = contains(one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "s3:GetObject")]), "arn:aws:s3:::quickread-qa-123456789012/prompts/*")
    error_message = "a run can read its edited prompts (specs/019-prompt-experiments)"
  }
  assert {
    condition = alltrue(flatten([for st in data.aws_iam_policy_document.codebuild.statement : [
      for a in st.actions : !startswith(a, "dynamodb:") && !startswith(a, "ses:") && !startswith(a, "lambda:")
    ]]))
    error_message = "a run cannot touch topics, digests or ratings, or send mail"
  }
  assert {
    condition     = one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "bedrock:ListGuardrails")]) == toset(["*"])
    error_message = "a run can look the guardrail up by name: ListGuardrails is only authorized on *"
  }
  assert {
    condition = (
      aws_bedrockagentcore_evaluator.quickread_faithfulness.level == "TRACE"
      && aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_config[0].llm_as_a_judge[0].model_config[0].bedrock_evaluator_model_config[0].model_id == "eu.amazon.nova-pro-v1:0"
      && strcontains(aws_bedrockagentcore_evaluator.quickread_faithfulness.evaluator_config[0].llm_as_a_judge[0].instructions, "{assistant_turn}")
    )
    error_message = "the QuickRead-rubric evaluator grades each trace on the production judge with the rubric file (specs/023)"
  }
  assert {
    condition = (
      contains([for e in aws_codebuild_project.evals.environment[0].environment_variable : "${e.name}=${e.value}"], "AGENTCORE_EVALUATOR_ID=quickread_faithfulness-abc123")
      && contains([for e in aws_codebuild_project.evals.environment[0].environment_variable : "${e.name}=${e.value}"], "AGENTCORE_EVALUATOR_ARN=arn:aws:bedrock-agentcore:eu-central-1:123456789012:evaluator/quickread_faithfulness-abc123")
    )
    error_message = "runs get the evaluator's id (Evaluate) and ARN (recommendations, specs/024)"
  }
  assert {
    condition = (
      one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "bedrock-agentcore:Evaluate")]) == toset(["*"])
      && one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "bedrock-agentcore:StartRecommendation")]) == toset(["*"])
      && one([for st in data.aws_iam_policy_document.codebuild.statement : st.resources if contains(st.actions, "bedrock-agentcore:GetRecommendation")]) == toset(["arn:aws:bedrock-agentcore:eu-central-1:123456789012:recommendation/*"])
      && length([for st in data.aws_iam_policy_document.codebuild.statement : st if anytrue([for a in st.actions : startswith(a, "bedrock-agentcore:") && !contains(["bedrock-agentcore:Evaluate", "bedrock-agentcore:StartRecommendation", "bedrock-agentcore:GetRecommendation"], a)])]) == 0
    )
    error_message = "a run may call AgentCore's Evaluate, start recommendations and read its own, and nothing else of AgentCore (specs/023, specs/024)"
  }
}
