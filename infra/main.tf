locals {
  account = data.aws_caller_identity.me.account_id
  arn_pfx = "arn:aws:%s:${var.region}:${local.account}"
}

# ---------------------------------------------------------------- data and secrets

resource "aws_dynamodb_table" "main" {
  name                        = "quickread"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "pk"
  range_key                   = "sk"
  deletion_protection_enabled = true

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
  point_in_time_recovery {
    enabled = true
  }
}

resource "random_password" "web" {
  length  = 32
  special = false
}

resource "random_password" "cookie_key" {
  length  = 64
  special = false
}

resource "aws_secretsmanager_secret" "web" {
  name = "quickread/web"
}

# Anthropic API key for the optional Claude models (specs/013-claude-provider). No value here, so it never enters the
# state: Kornel puts the key in once (infra/README.md). Unused while every model id is a Bedrock one.
resource "aws_secretsmanager_secret" "anthropic" {
  name = "quickread/anthropic"
}

resource "aws_secretsmanager_secret_version" "web" {
  secret_id     = aws_secretsmanager_secret.web.id
  secret_string = jsonencode({ password = random_password.web.result, cookie_key = random_password.cookie_key.result })
}

# Semantic memory of sent stories (specs/007-semantic-memory): Titan V2 embeddings, queried by the daily run (dedup)
# and the topics agent (search_news). Encrypted at rest with S3-managed keys by default.
resource "aws_s3vectors_vector_bucket" "memory" {
  vector_bucket_name = "quickread-memory"
}

resource "aws_s3vectors_index" "stories" {
  vector_bucket_name = aws_s3vectors_vector_bucket.memory.vector_bucket_name
  index_name         = "stories"
  data_type          = "float32"
  dimension          = 1024 # quickread/memory.py DIMENSION
  distance_metric    = "cosine"
  metadata_configuration {
    non_filterable_metadata_keys = ["url", "title", "source", "summary"] # sent_at and day stay filterable
  }
}

locals {
  embed_model = "arn:aws:bedrock:${var.bedrock_region}::foundation-model/amazon.titan-embed-text-v2:0"
}

resource "aws_sesv2_email_identity" "owner" {
  email_identity = var.email
}

# ---------------------------------------------------------------- code packages (Lambdas, runtime)

resource "aws_s3_bucket" "code" {
  bucket_prefix = "quickread-code-"
  force_destroy = true
}

resource "aws_s3_bucket_versioning" "code" {
  bucket = aws_s3_bucket.code.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "code" {
  bucket                  = aws_s3_bucket.code.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "code" {
  bucket      = aws_s3_bucket.code.id
  key         = "quickread.zip"
  source      = var.code_zip
  source_hash = filemd5(var.code_zip)
  depends_on  = [aws_s3_bucket_versioning.code]
}

# The runtime's zip: the same code plus ADOT (scripts/build.sh, specs/006-observability-evals).
resource "aws_s3_object" "agent_code" {
  bucket      = aws_s3_bucket.code.id
  key         = "agent.zip"
  source      = var.agent_zip
  source_hash = filemd5(var.agent_zip)
  depends_on  = [aws_s3_bucket_versioning.code]
}

# ---------------------------------------------------------------- Bedrock guardrail (specs/007-bedrock-guardrails)

# The agents call it through ApplyGuardrail: prompt-attack screening of feed text, read articles and chat messages
# before the model sees them, and contextual grounding of each summary against its article. No PII, topic, word or
# harmful-content filters (owner's choice).
resource "aws_bedrock_guardrail" "agents" {
  region                    = var.bedrock_region # ApplyGuardrail goes to the endpoint the agents already call
  name                      = "quickread"
  description               = "QuickRead agents: prompt attacks in untrusted text, grounding of summaries"
  blocked_input_messaging   = "Held back: this text contains instructions aimed at AI."
  blocked_outputs_messaging = "Held back: this summary is not supported by its article."

  content_policy_config {
    filters_config {
      type            = "PROMPT_ATTACK"
      input_strength  = "HIGH"
      output_strength = "NONE" # input-only filter
    }
    tier_config {
      tier_name = "STANDARD" # more robust prompt-attack detection than CLASSIC; needs the cross-region profile
    }
  }

  contextual_grounding_policy_config {
    filters_config {
      type      = "GROUNDING"
      threshold = 0.7 # AWS's suggested start; tune with make eval-live (grounding rows)
    }
  }

  cross_region_config {
    # EU geography: eu-central-1 routes to eu-central-1, eu-west-1, eu-west-3, eu-north-1; no extra cost
    guardrail_profile_identifier = "arn:aws:bedrock:${var.bedrock_region}:${local.account}:guardrail-profile/eu.guardrail.v1:0"
  }
}

# ---------------------------------------------------------------- audio digest (specs/007-polly-audio-digest)

# Polly writes one MP3 per digest here, and the daily run its article pictures (images/, specs/012-article-pictures);
# the web view hands out 1-hour presigned GET URLs. Kept as long as digests.
resource "aws_s3_bucket" "audio" {
  bucket_prefix = "quickread-audio-"
}

resource "aws_s3_bucket_public_access_block" "audio" {
  bucket                  = aws_s3_bucket.audio.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ---------------------------------------------------------------- AgentCore Runtime (digest + topics agents)

data "aws_iam_policy_document" "agent_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock-agentcore.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["${format(local.arn_pfx, "bedrock-agentcore")}:*"]
    }
  }
}

data "aws_iam_policy_document" "agent" {
  statement {
    actions   = ["logs:CreateLogGroup", "logs:DescribeLogStreams", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${format(local.arn_pfx, "logs")}:log-group:/aws/bedrock-agentcore/runtimes/*"]
  }
  statement {
    actions   = ["logs:DescribeLogGroups"]
    resources = ["${format(local.arn_pfx, "logs")}:log-group:*"]
  }
  statement {
    actions   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords", "xray:GetSamplingRules", "xray:GetSamplingTargets"]
    resources = ["*"]
  }
  statement {
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["bedrock-agentcore"]
    }
  }
  statement {
    actions = ["bedrock-agentcore:GetWorkloadAccessToken", "bedrock-agentcore:GetWorkloadAccessTokenForJWT", "bedrock-agentcore:GetWorkloadAccessTokenForUserId"]
    resources = [
      "${format(local.arn_pfx, "bedrock-agentcore")}:workload-identity-directory/default",
      "${format(local.arn_pfx, "bedrock-agentcore")}:workload-identity-directory/default/workload-identity/quickread_agents-*",
    ]
  }
  statement {
    actions = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = [
      "arn:aws:bedrock:*::foundation-model/anthropic.*",
      "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
      "${format(local.arn_pfx, "bedrock")}:inference-profile/*",
      local.embed_model,
    ]
  }
  statement {
    # the Anthropic API key, read only when MODEL_ID is a claude- id (specs/013-claude-provider)
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.anthropic.arn]
  }
  statement {
    # topics agent: search_news reads the story memory (GetVectors is needed for metadata and filters)
    actions   = ["s3vectors:QueryVectors", "s3vectors:GetVectors"]
    resources = [aws_s3vectors_index.stories.index_arn]
  }
  statement {
    # the guardrail, and its EU profile in each region it routes to
    actions   = ["bedrock:ApplyGuardrail"]
    resources = [aws_bedrock_guardrail.agents.guardrail_arn, "arn:aws:bedrock:*:${local.account}:guardrail-profile/eu.guardrail.v1:0"]
  }
  statement {
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["${aws_s3_bucket.code.arn}/*"]
  }
  statement {
    # topics agent: read and change the catalogue (topics + history)
    actions   = ["dynamodb:Query", "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem"]
    resources = [aws_dynamodb_table.main.arn]
  }
}

resource "aws_iam_role" "agent" {
  name               = "quickread-agent"
  assume_role_policy = data.aws_iam_policy_document.agent_trust.json
}

resource "aws_iam_role_policy" "agent" {
  role   = aws_iam_role.agent.id
  policy = data.aws_iam_policy_document.agent.json
}

resource "aws_bedrockagentcore_agent_runtime" "agents" {
  agent_runtime_name = "quickread_agents"
  role_arn           = aws_iam_role.agent.arn

  agent_runtime_artifact {
    code_configuration {
      entry_point = ["opentelemetry-instrument", "main.py"] # ADOT: spans, logs and Bedrock GenAI spans to AgentCore Observability
      runtime     = "PYTHON_3_13"
      code {
        s3 {
          bucket     = aws_s3_bucket.code.id
          prefix     = aws_s3_object.agent_code.key
          version_id = aws_s3_object.agent_code.version_id
        }
      }
    }
  }

  network_configuration {
    network_mode = "PUBLIC"
  }

  environment_variables = {
    TABLE_NAME     = aws_dynamodb_table.main.name
    MODEL_ID       = var.model_id
    BEDROCK_REGION = var.bedrock_region
    MEMORY_BUCKET  = aws_s3vectors_vector_bucket.memory.vector_bucket_name
    GUARDRAIL_ID   = aws_bedrock_guardrail.agents.guardrail_id
    # shortcut: the working draft, i.e. what tofu last applied; publish numbered versions if rollbacks are ever needed
    GUARDRAIL_VERSION = aws_bedrock_guardrail.agents.version
  }

  depends_on = [aws_iam_role_policy.agent]
}

# ---------------------------------------------------------------- Lambdas

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

locals {
  invoke_runtime = {
    actions   = ["bedrock-agentcore:InvokeAgentRuntime"]
    resources = [aws_bedrockagentcore_agent_runtime.agents.agent_runtime_arn, "${aws_bedrockagentcore_agent_runtime.agents.agent_runtime_arn}/*"]
  }
  functions = {
    daily = {
      handler = "quickread.daily.handler"
      timeout = 900
      memory  = 512
      env = {
        FEEDS          = jsonencode(var.feeds)
        EMAIL          = var.email
        TIMEZONE       = var.timezone
        MEMORY_BUCKET  = aws_s3vectors_vector_bucket.memory.vector_bucket_name
        BEDROCK_REGION = var.bedrock_region
        SENDER         = local.sender
        WEB_URL        = local.web_url # rating and listen links in the email (specs/009-custom-domain)
        WEB_SECRET_ID  = aws_secretsmanager_secret.web.id
        AUDIO_BUCKET   = aws_s3_bucket.audio.id
      }
      statements = [
        { actions = ["dynamodb:Query", "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:BatchGetItem", "dynamodb:BatchWriteItem"], resources = [aws_dynamodb_table.main.arn] },
        { actions = ["ses:SendEmail"], resources = [aws_sesv2_email_identity.owner.arn, aws_sesv2_email_identity.domain.arn] },
        { actions = ["s3vectors:QueryVectors", "s3vectors:GetVectors", "s3vectors:PutVectors"], resources = [aws_s3vectors_index.stories.index_arn] },
        { actions = ["bedrock:InvokeModel"], resources = [local.embed_model] },
        { actions = ["secretsmanager:GetSecretValue"], resources = [aws_secretsmanager_secret.web.arn] },
        local.invoke_runtime,
        # audio digest: Polly synthesis tasks have no resource ARN; Polly writes the MP3 with this role's s3:PutObject
        { actions = ["polly:StartSpeechSynthesisTask", "polly:GetSpeechSynthesisTask"], resources = ["*"] },
        { actions = ["s3:PutObject"], resources = ["${aws_s3_bucket.audio.arn}/audio/*", "${aws_s3_bucket.audio.arn}/images/*"] }, # + article pictures (specs/012)
      ]
    }
    web = {
      handler = "quickread.web.handler"
      timeout = 300
      memory  = 256
      env     = { WEB_SECRET_ID = aws_secretsmanager_secret.web.id, AUDIO_BUCKET = aws_s3_bucket.audio.id }
      statements = [
        { actions = ["dynamodb:Query", "dynamodb:GetItem"], resources = [aws_dynamodb_table.main.arn] },
        # owner ratings only: the web view must not be able to overwrite topics or digests
        {
          actions    = ["dynamodb:PutItem"], resources = [aws_dynamodb_table.main.arn]
          conditions = [{ test = "ForAllValues:StringEquals", variable = "dynamodb:LeadingKeys", values = ["FEEDBACK"] }]
        },
        { actions = ["secretsmanager:GetSecretValue"], resources = [aws_secretsmanager_secret.web.arn] },
        { actions = ["s3:GetObject"], resources = ["${aws_s3_bucket.audio.arn}/audio/*", "${aws_s3_bucket.audio.arn}/images/*"] }, # presigned audio and picture URLs
        local.invoke_runtime,
      ]
    }
    # Scores a sample of each day's digest with the golden judge (specs/007-live-quality-evals).
    judge = {
      handler = "quickread.judge.handler"
      timeout = 300
      memory  = 256
      env     = { TIMEZONE = var.timezone, JUDGE_MODEL_ID = local.judge_model, BEDROCK_REGION = var.bedrock_region }
      statements = [
        { actions = ["dynamodb:GetItem"], resources = [aws_dynamodb_table.main.arn] },
        { # judge agreement (specs/013) reads ratings and topics, nothing else
          actions    = ["dynamodb:Query"], resources = [aws_dynamodb_table.main.arn]
          conditions = [{ test = "ForAllValues:StringEquals", variable = "dynamodb:LeadingKeys", values = ["FEEDBACK", "TOPIC"] }]
        },
        { # the judge only: the eu. profile routes to Nova Pro in any EU region
          actions   = ["bedrock:InvokeModel"]
          resources = ["arn:aws:bedrock:*::foundation-model/${trimprefix(local.judge_model, "eu.")}", "${format(local.arn_pfx, "bedrock")}:inference-profile/${local.judge_model}"]
        },
      ]
    }
  }
  judge_model = "eu.amazon.nova-pro-v1:0"
}

resource "aws_iam_role" "fn" {
  for_each           = local.functions
  name               = "quickread-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "fn" {
  for_each = local.functions
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.fn[each.key].arn}:*"]
  }
  statement {
    # X-Ray active tracing; Application Signals' own permissions come from the managed policy below
    actions   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords"]
    resources = ["*"]
  }
  statement {
    # quality ledger (specs/010-quality-ledger): every Lambda adds records, none reads or deletes them
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.ledger.arn}/ledger/*"]
  }
  dynamic "statement" {
    for_each = each.value.statements
    content {
      actions   = statement.value.actions
      resources = statement.value.resources
      dynamic "condition" {
        for_each = try(statement.value.conditions, [])
        content {
          test     = condition.value.test
          variable = condition.value.variable
          values   = condition.value.values
        }
      }
    }
  }
}

resource "aws_iam_role_policy" "fn" {
  for_each = local.functions
  role     = aws_iam_role.fn[each.key].id
  policy   = data.aws_iam_policy_document.fn[each.key].json
}

resource "aws_iam_role_policy_attachment" "fn_app_signals" {
  for_each   = local.functions
  role       = aws_iam_role.fn[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchLambdaApplicationSignalsExecutionRolePolicy"
}

resource "aws_cloudwatch_log_group" "fn" {
  for_each          = local.functions
  name              = "/aws/lambda/quickread-${each.key}"
  retention_in_days = 30
}

resource "aws_lambda_function" "fn" {
  for_each          = local.functions
  function_name     = "quickread-${each.key}"
  role              = aws_iam_role.fn[each.key].arn
  runtime           = "python3.13"
  architectures     = ["arm64"]
  handler           = each.value.handler
  timeout           = each.value.timeout
  memory_size       = each.value.memory
  s3_bucket         = aws_s3_bucket.code.id
  s3_key            = aws_s3_object.code.key
  s3_object_version = aws_s3_object.code.version_id
  source_code_hash  = filebase64sha256(var.code_zip)
  # ADOT (specs/006-observability-evals): traces every AWS SDK call, injects the trace header into the AgentCore
  # call, and feeds CloudWatch Application Signals.
  layers = [var.adot_layer_arn]

  tracing_config {
    mode = "Active"
  }

  logging_config {
    log_format            = "JSON" # every logging line carries requestId; EMF lines are printed raw and stay metrics
    log_group             = aws_cloudwatch_log_group.fn[each.key].name
    application_log_level = "INFO"
    system_log_level      = "WARN"
  }

  environment {
    variables = merge(each.value.env, {
      TABLE_NAME              = aws_dynamodb_table.main.name
      AGENT_RUNTIME_ARN       = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_arn
      AWS_LAMBDA_EXEC_WRAPPER = "/opt/otel-instrument"
      # quality ledger: where records go and the version tags they carry (specs/010-quality-ledger)
      LEDGER_BUCKET = aws_s3_bucket.ledger.id
      GIT_SHA       = var.git_sha
      MODEL_ID      = var.model_id
    })
  }

  depends_on = [aws_iam_role_policy.fn, aws_iam_role_policy_attachment.fn_app_signals, aws_cloudwatch_log_group.fn]
}

# The web view authenticates in the app (password + signed cookie), so the URL itself is public.
# Lambda adds the lambda:InvokeFunctionUrl statement (FunctionURLAllowPublicAccess) itself; declaring it conflicts.
resource "aws_lambda_function_url" "web" {
  function_name      = aws_lambda_function.fn["web"].function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "web_invoke" {
  statement_id             = "FunctionURLAllowInvokeAction"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.fn["web"].function_name
  principal                = "*"
  invoked_via_function_url = true
}

# ---------------------------------------------------------------- schedule

data "aws_iam_policy_document" "scheduler_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "quickread-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_trust.json
}

resource "aws_iam_role_policy" "scheduler" {
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = [aws_lambda_function.fn["daily"].arn, aws_lambda_function.fn["judge"].arn] }]
  })
}

resource "aws_scheduler_schedule" "daily" {
  name                         = "quickread-daily"
  schedule_expression          = var.schedule
  schedule_expression_timezone = var.timezone

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.fn["daily"].arn
    role_arn = aws_iam_role.scheduler.arn
    retry_policy {
      maximum_retry_attempts = 0 # a failed run already emailed a notice; a retry could double-send
    }
  }
}

# Two hours after the digest by default; a failed run alarms (judge-failed) and can be rerun by hand with {"day": ...}.
resource "aws_scheduler_schedule" "judge" {
  name                         = "quickread-judge"
  schedule_expression          = var.judge_schedule
  schedule_expression_timezone = var.timezone

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.fn["judge"].arn
    role_arn = aws_iam_role.scheduler.arn
    input    = "{}"
    retry_policy {
      maximum_retry_attempts = 0 # a retry after a late failure could publish the day's scores twice
    }
  }
}

# ---------------------------------------------------------------- cost guard

resource "aws_budgets_budget" "monthly" {
  name         = "quickread-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 60
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.email]
  }
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.email]
  }
}

# ---------------------------------------------------------------- resource group

# Everything above carries Project = quickread through the provider's default_tags.
resource "aws_resourcegroups_group" "quickread" {
  name        = "quickread"
  description = "Every QuickRead resource - tag Project quickread"
  resource_query {
    query = jsonencode({
      ResourceTypeFilters = ["AWS::AllSupported"]
      TagFilters          = [{ Key = "Project", Values = ["quickread"] }]
    })
  }
}
