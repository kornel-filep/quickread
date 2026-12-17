# Offline plan of a pull-request stack (specs/017-pr-agent-stacks): prefixed names, tags, boundary, own stores.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
  mock_data "aws_region" {
    defaults = { region = "eu-central-1" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/x" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { id = "quickread-pr-42-code-x", arn = "arn:aws:s3:::quickread-pr-42-code-x" }
  }
  mock_resource "aws_s3_object" {
    defaults = { version_id = "v123" }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:eu-central-1:123456789012:table/quickread-pr-42" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-central-1:123456789012:log-group:x" }
  }
  mock_resource "aws_bedrock_guardrail" {
    defaults = { guardrail_id = "gr-pr", guardrail_arn = "arn:aws:bedrock:eu-central-1:123456789012:guardrail/gr-pr", version = "DRAFT" }
  }
  mock_resource "aws_lambda_function_url" {
    defaults = { function_url = "https://abc.lambda-url.eu-central-1.on.aws/" }
  }
}

variables {
  pr           = 42
  agent_zip    = "../tests/fake-code.bin"
  articles_zip = "../tests/fake-code.bin"
}

run "stack" {
  command = plan

  assert {
    condition = (aws_dynamodb_table.main.name == "quickread-pr-42" && aws_s3vectors_vector_bucket.memory.vector_bucket_name == "quickread-pr-42-memory"
      && startswith(aws_s3_bucket.code.bucket_prefix, "quickread-pr-42-") && aws_lambda_function.articles.function_name == "quickread-pr-42-articles"
    && aws_iam_role.articles.name == "quickread-pr-42-articles" && aws_cloudwatch_log_group.articles.name == "/aws/lambda/quickread-pr-42-articles")
    error_message = "every name carries the pull-request prefix, so the PR identity can manage it and nothing of production"
  }
  assert {
    condition     = aws_iam_role.articles.permissions_boundary == "arn:aws:iam::123456789012:policy/github-pr-boundary-quickread"
    error_message = "every role in a PR stack carries the boundary"
  }
  assert {
    condition     = (aws_dynamodb_table.main.ttl[0].enabled && aws_dynamodb_table.main.ttl[0].attribute_name == "ttl") && aws_s3vectors_index.stories.dimension == 1024 && aws_s3vectors_index.stories.distance_metric == "cosine"
    error_message = "Temporary grants expire and story memory matches production."
  }
  assert {
    condition     = !coalesce(aws_dynamodb_table.main.deletion_protection_enabled, false) && aws_s3_bucket.code.force_destroy && aws_s3vectors_vector_bucket.memory.force_destroy
    error_message = "a PR stack must always be destroyable"
  }
  assert {
    condition     = output.articles_url == "https://abc.lambda-url.eu-central-1.on.aws" && output.table_name == "quickread-pr-42"
    error_message = "the eval runner gets the stack's stores and article server"
  }
  assert {
    condition     = aws_cloudwatch_log_group.articles.retention_in_days == 1
    error_message = "new log groups have a retention"
  }
}

run "rejects_bad_numbers" {
  command = plan
  variables {
    pr = -1
  }
  expect_failures = [var.pr]
}
