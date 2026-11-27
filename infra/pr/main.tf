# The agentic part of QuickRead for one pull request (specs/017-pr-agent-stacks): the production agents module, the
# stores it reads, and an article server for the golden texts. Lives for one CI run; scripts/pr_stack.sh destroys it.

locals {
  name    = "quickread-pr-${var.pr}"
  account = data.aws_caller_identity.me.account_id
  # infra/ci: the ceiling for every role this stack creates; the PR identity cannot create a role without it
  boundary = "arn:aws:iam::${local.account}:policy/github-pr-boundary-quickread"
}

# Same keys and TTL as production's table (infra/main.tf); throwaway, so no deletion protection.
resource "aws_dynamodb_table" "main" {
  name         = local.name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }
  attribute {
    name = "sk"
    type = "S"
  }
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
}

# Same index settings as production's story memory (infra/main.tf, quickread/memory.py DIMENSION).
resource "aws_s3vectors_vector_bucket" "memory" {
  vector_bucket_name = "${local.name}-memory"
  force_destroy      = true
}

resource "aws_s3vectors_index" "stories" {
  vector_bucket_name = aws_s3vectors_vector_bucket.memory.vector_bucket_name
  index_name         = "stories"
  data_type          = "float32"
  dimension          = 1024
  distance_metric    = "cosine"
  metadata_configuration {
    non_filterable_metadata_keys = ["url", "title", "source", "summary"]
  }
}

resource "aws_s3_bucket" "code" {
  bucket_prefix = "${local.name}-code-"
  force_destroy = true
}

resource "aws_s3_bucket_versioning" "code" {
  bucket = aws_s3_bucket.code.id
  versioning_configuration {
    status = "Enabled" # the runtime pins an object version, as in production
  }
}

resource "aws_s3_bucket_public_access_block" "code" {
  bucket                  = aws_s3_bucket.code.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "agent_code" {
  bucket      = aws_s3_bucket.code.id
  key         = "agent.zip"
  source      = var.agent_zip
  source_hash = filemd5(var.agent_zip)
  depends_on  = [aws_s3_bucket_versioning.code]
}

module "agents" {
  source               = "../modules/agents"
  runtime_name         = "quickread_pr_${var.pr}_agents"
  role_name            = "${local.name}-agent"
  guardrail_name       = local.name
  permissions_boundary = local.boundary
  model_id             = var.model_id
  bedrock_region       = var.bedrock_region
  table                = { name = aws_dynamodb_table.main.name, arn = aws_dynamodb_table.main.arn }
  memory               = { bucket = aws_s3vectors_vector_bucket.memory.vector_bucket_name, index_arn = aws_s3vectors_index.stories.index_arn }
  code                 = { bucket = aws_s3_bucket.code.id, bucket_arn = aws_s3_bucket.code.arn, key = aws_s3_object.agent_code.key, version_id = aws_s3_object.agent_code.version_id }
}

# ---------------------------------------------------------------- article server (research.md R3)

# Serves the golden articles over HTTPS so the deployed agent fetches them like real ones. Public on purpose: the agent's
# fetch is anonymous, as for any news site, and it serves only synthetic golden text for the length of one run.
resource "aws_iam_role" "articles" {
  name                 = "${local.name}-articles"
  permissions_boundary = local.boundary
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "articles" {
  role = aws_iam_role.articles.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.articles.arn}:*" }]
  })
}

resource "aws_cloudwatch_log_group" "articles" {
  name              = "/aws/lambda/${local.name}-articles"
  retention_in_days = 1
}

resource "aws_lambda_function" "articles" {
  function_name    = "${local.name}-articles"
  role             = aws_iam_role.articles.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "articles.handler"
  filename         = var.articles_zip
  source_code_hash = filebase64sha256(var.articles_zip)
  timeout          = 10
  memory_size      = 128

  tracing_config {
    mode = "PassThrough"
  }

  logging_config {
    log_format = "JSON"
    log_group  = aws_cloudwatch_log_group.articles.name
  }

  depends_on = [aws_iam_role_policy.articles]
}

# Lambda adds the lambda:InvokeFunctionUrl statement itself, as for the production web view.
resource "aws_lambda_function_url" "articles" {
  function_name      = aws_lambda_function.articles.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "articles" {
  statement_id             = "FunctionURLAllowInvokeAction"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.articles.function_name
  principal                = "*"
  invoked_via_function_url = true
}
