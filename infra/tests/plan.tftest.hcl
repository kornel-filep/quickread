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
}
mock_provider "random" {}

variables {
  email    = "owner@example.com"
  feeds    = ["https://example.com/feed.xml"]
  code_zip = "tests/fake-code.bin"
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
    condition     = aws_lambda_function.fn["daily"].environment[0].variables.FEEDS == jsonencode(["https://example.com/feed.xml"])
    error_message = "feeds must reach the daily Lambda"
  }
  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_artifact[0].code_configuration[0].entry_point == tolist(["main.py"])
    error_message = "runtime must start main.py"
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
