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

# Keep the deployed password available to the migration operator. Never read or replace it here.
removed {
  from = random_password.web
  lifecycle { destroy = false }
}
removed {
  from = random_password.cookie_key
  lifecycle { destroy = false }
}
removed {
  from = aws_secretsmanager_secret_version.web
  lifecycle { destroy = false }
}

resource "aws_secretsmanager_secret" "canary" {
  name = "quickread/canary"
}

resource "aws_secretsmanager_secret" "web" {
  name = "quickread/web"
}

# Anthropic API key for the optional Claude models (specs/013-claude-provider). No value here, so it never enters the
# state: Kornel puts the key in once (infra/README.md). Unused while every model id is a Bedrock one.
resource "aws_secretsmanager_secret" "anthropic" {
  name = "quickread/anthropic"
}

resource "aws_secretsmanager_secret" "openai" {
  name = "quickread/openai"
}

# The verified address lives in QuickRead. Cognito uses the immutable account ID.
resource "aws_cognito_user_pool" "readers" {
  name                = "quickread-readers"
  deletion_protection = "ACTIVE"
  mfa_configuration   = "OPTIONAL"

  admin_create_user_config { allow_admin_create_user_only = true }
  software_token_mfa_configuration { enabled = true }
  account_recovery_setting {
    recovery_mechanism {
      name     = "admin_only"
      priority = 1
    }
  }
  password_policy {
    minimum_length                   = 15
    require_lowercase                = false
    require_uppercase                = false
    require_numbers                  = false
    require_symbols                  = false
    temporary_password_validity_days = 1
  }
}

resource "aws_cognito_user_pool_client" "web" {
  name                          = "quickread-web"
  user_pool_id                  = aws_cognito_user_pool.readers.id
  generate_secret               = true
  explicit_auth_flows           = ["ALLOW_ADMIN_USER_PASSWORD_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true
  access_token_validity         = 5
  id_token_validity             = 5
  refresh_token_validity        = 1
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "hours"
  }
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

# ---------------------------------------------------------------- audio digest (specs/007-polly-audio-digest)

# Polly writes one MP3 per digest here, and the daily run its article pictures (images/, specs/012-article-pictures);
# the web view hands out 15-minute presigned GET URLs. Kept as long as digests.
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

resource "aws_s3_bucket_versioning" "audio" {
  bucket = aws_s3_bucket.audio.id
  versioning_configuration { status = "Enabled" }
}

# Keep the last collection only. Never expire the erasure markers.
resource "aws_s3_bucket_lifecycle_configuration" "audio" {
  bucket     = aws_s3_bucket.audio.id
  depends_on = [aws_s3_bucket_versioning.audio]
  rule {
    id     = "old-collections"
    status = "Enabled"
    filter { prefix = "feeds/" }
    noncurrent_version_expiration { noncurrent_days = 1 }
  }
  rule {
    id     = "incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload { days_after_initiation = 1 }
  }
}

resource "aws_s3_bucket_policy" "tls" {
  for_each = { audio = aws_s3_bucket.audio.id, ledger = aws_s3_bucket.ledger.id }
  bucket   = each.value
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Deny", Principal = "*", Action = "s3:*"
      Resource  = ["arn:aws:s3:::${each.value}", "arn:aws:s3:::${each.value}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

# ---------------------------------------------------------------- agents: AgentCore Runtime + guardrail

# The digest, podcast and topics agents (main.py). Pull-request stacks deploy the same module (specs/017-pr-agent-stacks).
module "agents" {
  source            = "./modules/agents"
  runtime_name      = "quickread_agents"
  role_name         = "quickread-agent"
  guardrail_name    = "quickread"
  model_id          = var.model_id
  bedrock_region    = var.bedrock_region
  table             = { name = aws_dynamodb_table.main.name, arn = aws_dynamodb_table.main.arn }
  memory            = { bucket = aws_s3vectors_vector_bucket.memory.vector_bucket_name, index_arn = aws_s3vectors_index.stories.index_arn }
  code              = { bucket = aws_s3_bucket.code.id, bucket_arn = aws_s3_bucket.code.arn, key = aws_s3_object.agent_code.key, version_id = aws_s3_object.agent_code.version_id }
  model_secret_arns = [aws_secretsmanager_secret.anthropic.arn, aws_secretsmanager_secret.openai.arn]
}

moved {
  from = aws_bedrock_guardrail.agents
  to   = module.agents.aws_bedrock_guardrail.agents
}

moved {
  from = aws_iam_role.agent
  to   = module.agents.aws_iam_role.agent
}

moved {
  from = aws_iam_role_policy.agent
  to   = module.agents.aws_iam_role_policy.agent
}

moved {
  from = aws_bedrockagentcore_agent_runtime.agents
  to   = module.agents.aws_bedrockagentcore_agent_runtime.agents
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
    resources = [module.agents.runtime_arn, "${module.agents.runtime_arn}/*"]
  }
  feeds = distinct(concat(var.feeds, [
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.bbci.co.uk/news/business/rss.xml",
    "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
    "https://feeds.bbci.co.uk/news/health/rss.xml",
    "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
    "https://feeds.bbci.co.uk/sport/rss.xml",
    "https://www.theguardian.com/culture/rss",
    "https://www.theguardian.com/environment/rss",
    "https://telex.hu/rss",
    "https://hvg.hu/rss",
    "https://24.hu/feed/",
  ]))
  daily_name = "quickread-daily"
  worker = {
    actions   = ["lambda:InvokeFunction"]
    resources = ["${format(local.arn_pfx, "lambda")}:function:${local.daily_name}"]
  }
  # In the sandbox SES checks the verified recipient identity as well as the sending domain.
  mail = {
    actions    = ["ses:SendEmail"]
    resources  = concat([aws_sesv2_email_identity.domain.arn], local.recipients)
    conditions = [{ test = "StringEquals", variable = "ses:FromAddress", values = [local.sender] }]
  }
  mail_quota       = { actions = ["ses:GetAccount"], resources = ["*"] }
  recipients       = ["${format(local.arn_pfx, "ses")}:identity/*@*"]
  recipient_lookup = { actions = ["ses:GetEmailIdentity"], resources = local.recipients }
  snapshot         = "${aws_s3_bucket.audio.arn}/feeds/current.json.gz"
  media            = [for folder in ["audio", "images"] : "${aws_s3_bucket.audio.arn}/${folder}/????????????????????????????????/*"]
  ledger_writers   = ["daily", "judge"]
  # Only scoped keys are accessible. The legacy partitions stay offline for rollback.
  private_keys = ["TOPIC#*", "HISTORY#*", "DIGEST#*", "FEEDBACK#*", "FOLLOW#*", "LEARNING#*", "RANKING#*", "BLIND#*"]
  db_grants = {
    web = {
      GetItem            = concat(local.private_keys, ["CALIBRATION#*", "ACCOUNT", "SESSION", "EMAIL", "INVITE", "VERIFY", "USAGE", "CONTROL", "MFA"])
      Query              = concat(local.private_keys, ["ACCOUNT", "INVITE"])
      PutItem            = ["LIMIT", "RECIPIENT", "TOPIC#*", "HISTORY#*", "FEEDBACK#*", "FOLLOW#*", "LEARNING#*", "BLIND#*", "CALIBRATION#*", "ACCOUNT", "EMAIL", "MFA", "SESSION", "CHAT", "VERIFY", "INVITE", "PROVISION"]
      UpdateItem         = ["INVITE", "LIMIT", "USAGE", "ACCOUNT", "SESSION"]
      DeleteItem         = ["CALIBRATION#*", "FEEDBACK#*", "EMAIL", "SESSION", "MFA", "PROVISION", "VERIFY"]
      ConditionCheckItem = ["CONTROL"]
    }
    dispatch = { GetItem = ["CONTROL"], Query = ["ACCOUNT"] }
    daily = {
      GetItem            = ["ACCOUNT", "CONTROL", "DIGEST#*", "LEARNING#*"]
      Query              = ["TOPIC#*", "FEEDBACK#*", "DIGEST#*", "FOLLOW#*"]
      PutItem            = ["LIMIT", "DIGEST#*", "RANKING#*", "LEARNING#*", "RUN#*", "SEEN#*"]
      UpdateItem         = ["USAGE"]
      DeleteItem         = ["RUN#*"]
      BatchGetItem       = ["SEEN#*", "LABEL#*"]
      BatchWriteItem     = ["LABEL#*"]
      ConditionCheckItem = ["ACCOUNT", "CONTROL"]
    }
    cleanup = {
      GetItem        = ["ACCOUNT", "CONTROL", "EMAIL"]
      UpdateItem     = ["RECIPIENT"]
      Query          = concat(local.private_keys, ["RECIPIENT", "SEEN#*", "LABEL#*", "RUN#*", "CALIBRATION#*", "ACCOUNT", "SESSION", "MFA", "CHAT", "PROVISION"])
      DeleteItem     = ["ACCOUNT", "EMAIL", "PROVISION", "RECIPIENT"]
      BatchWriteItem = concat(local.private_keys, ["SEEN#*", "LABEL#*", "RUN#*", "CALIBRATION#*", "SESSION", "MFA", "CHAT"])
    }
    judge = {
      GetItem = ["ACCOUNT", "DIGEST#*", "CONTROL"]
      Query   = ["ACCOUNT", "FEEDBACK#*", "RANKING#*", "BLIND#*"]
    }
  }
  functions = {
    dispatch = {
      handler = "quickread.jobs.dispatch"
      timeout = 300
      memory  = 512
      env = {
        TIMEZONE       = var.timezone
        DAILY_FUNCTION = local.daily_name
        AUDIO_BUCKET   = aws_s3_bucket.audio.id
        FEEDS          = jsonencode(local.feeds)
      }
      statements = [
        local.worker,
        { actions = ["s3:PutObject"], resources = [local.snapshot] },
      ]
    }
    daily = {
      handler = "quickread.daily.handler"
      timeout = 900
      memory  = 512
      env = {
        LEARNING_MODEL_ID = var.learning_model_id
        TIMEZONE          = var.timezone
        MEMORY_BUCKET     = aws_s3vectors_vector_bucket.memory.vector_bucket_name
        BEDROCK_REGION    = var.bedrock_region
        SENDER            = local.sender
        WEB_URL           = local.web_url
        AUDIO_BUCKET      = aws_s3_bucket.audio.id
      }
      statements = [
        local.mail, local.mail_quota,
        { actions = ["s3vectors:QueryVectors", "s3vectors:GetVectors", "s3vectors:PutVectors"], resources = [aws_s3vectors_index.stories.index_arn] },
        { actions = ["bedrock:InvokeModel"], resources = [local.embed_model] },
        local.invoke_judge,
        local.invoke_runtime,
        # Polly writes each MP3 with the worker's s3:PutObject grant.
        { actions = ["polly:StartSpeechSynthesisTask", "polly:GetSpeechSynthesisTask"], resources = ["*"] },
        { actions = ["s3:PutObject"], resources = local.media },
        { actions = ["s3:GetObject"], resources = [local.snapshot] },
      ]
    }
    web = {
      handler = "quickread.web.handler"
      timeout = 300
      memory  = 512
      env = {
        USER_POOL      = aws_cognito_user_pool.readers.id
        CLIENT_ID      = aws_cognito_user_pool_client.web.id
        AUDIO_BUCKET   = aws_s3_bucket.audio.id
        DAILY_FUNCTION = local.daily_name
        WEB_URL        = local.web_url
        TIMEZONE       = var.timezone
        SENDER         = local.sender
      }
      statements = [
        {
          actions = [
            "cognito-idp:AdminCreateUser", "cognito-idp:AdminSetUserPassword", "cognito-idp:AdminInitiateAuth",
            "cognito-idp:AdminRespondToAuthChallenge", "cognito-idp:AdminSetUserMFAPreference", "cognito-idp:DescribeUserPoolClient"
          ]
          resources = [aws_cognito_user_pool.readers.arn]
        },
        { actions = ["s3:GetObject"], resources = concat(local.media, [local.snapshot]) },
        local.invoke_runtime, local.mail, local.mail_quota, local.worker, local.recipient_lookup,
        {
          actions    = ["ses:CreateEmailIdentity", "ses:TagResource"], resources = local.recipients
          conditions = [{ test = "StringEquals", variable = "aws:RequestTag/Project", values = ["quickread-reader"] }]
        },
      ]
    }
    cleanup = {
      handler = "quickread.lifecycle.handler"
      timeout = 900
      memory  = 512
      env = {
        USER_POOL     = aws_cognito_user_pool.readers.id
        AUDIO_BUCKET  = aws_s3_bucket.audio.id
        MEMORY_BUCKET = aws_s3vectors_vector_bucket.memory.vector_bucket_name
      }
      statements = [
        local.recipient_lookup,
        {
          actions    = ["ses:DeleteEmailIdentity"], resources = local.recipients
          conditions = [{ test = "StringEquals", variable = "aws:ResourceTag/Project", values = ["quickread-reader"] }]
        },
        { actions = ["cognito-idp:AdminDeleteUser"], resources = [aws_cognito_user_pool.readers.arn] },
        { actions = ["s3vectors:ListVectors", "s3vectors:DeleteVectors"], resources = [aws_s3vectors_index.stories.index_arn] },
        { actions = ["s3:PutObject"], resources = ["${aws_s3_bucket.audio.arn}/erased/*"] },
        { actions = ["s3:ListBucket", "s3:ListBucketVersions"], resources = [aws_s3_bucket.audio.arn],
        conditions = [{ test = "StringLike", variable = "s3:prefix", values = ["audio/*", "images/*", "erased/"] }] },
        { actions = ["s3:DeleteObject", "s3:DeleteObjectVersion"], resources = local.media },
      ]
    }
    judge = {
      handler    = "quickread.judge.handler"
      timeout    = 300
      memory     = 256
      env        = { TIMEZONE = var.timezone, JUDGE_MODEL_ID = local.judge_model, BEDROCK_REGION = var.bedrock_region }
      statements = [local.invoke_judge]
    }
  }
  judge_model = "eu.amazon.nova-pro-v1:0"
  invoke_judge = {
    actions   = ["bedrock:InvokeModel"]
    resources = ["arn:aws:bedrock:*::foundation-model/${trimprefix(local.judge_model, "eu.")}", "arn:aws:bedrock:${var.bedrock_region}:${local.account}:inference-profile/${local.judge_model}"]
  }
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
  dynamic "statement" {
    for_each = contains(local.ledger_writers, each.key) ? [1] : []
    content {
      actions = ["s3:PutObject"]
      resources = concat(
        [for suite in(each.key == "judge" ? ["live_judge", "judge_agreement"] : ["digest_check", "podcast_check", "run"]) : "${aws_s3_bucket.ledger.arn}/ledger/suite=${suite}/*"],
        each.key == "judge" ? ["${aws_s3_bucket.ledger.arn}/ledger/learning/aggregate.json"] : []
      )
    }
  }
  statement {
    actions   = ["dynamodb:DescribeTable"]
    resources = [aws_dynamodb_table.main.arn] # verify TableId before using a restored table
  }
  dynamic "statement" {
    for_each = local.db_grants[each.key]
    content {
      actions   = ["dynamodb:${statement.key}"]
      resources = [aws_dynamodb_table.main.arn]
      condition {
        test     = "Null"
        variable = "dynamodb:LeadingKeys"
        values   = ["false"]
      }
      condition {
        test     = "ForAllValues:StringLike"
        variable = "dynamodb:LeadingKeys"
        values   = statement.value
      }
    }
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
  for_each                       = local.functions
  function_name                  = "quickread-${each.key}"
  role                           = aws_iam_role.fn[each.key].arn
  runtime                        = "python3.13"
  architectures                  = ["arm64"]
  handler                        = each.value.handler
  timeout                        = each.value.timeout
  reserved_concurrent_executions = each.key == "daily" ? 5 : -1
  memory_size                    = each.value.memory
  s3_bucket                      = aws_s3_bucket.code.id
  s3_key                         = aws_s3_object.code.key
  s3_object_version              = aws_s3_object.code.version_id
  source_code_hash               = filebase64sha256(var.code_zip)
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
    variables = merge(each.value.env, contains(local.ledger_writers, each.key) ? { LEDGER_BUCKET = aws_s3_bucket.ledger.id } : {}, {
      TABLE_NAME              = aws_dynamodb_table.main.name
      AGENT_RUNTIME_ARN       = module.agents.runtime_arn
      AWS_LAMBDA_EXEC_WRAPPER = "/opt/otel-instrument"
      # quality ledger: where records go and the version tags they carry (specs/010-quality-ledger)
      OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT = "false"
      OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT         = "NO_CONTENT"
      GIT_SHA                                            = var.git_sha
      MODEL_ID                                           = var.model_id
    })
  }

  depends_on = [aws_iam_role_policy.fn, aws_iam_role_policy_attachment.fn_app_signals, aws_cloudwatch_log_group.fn]
}

# The app checks Cognito credentials and server sessions. The sign-in URL is public.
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
    Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = [for name in ["dispatch", "judge", "cleanup"] : aws_lambda_function.fn[name].arn] }]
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
    arn      = aws_lambda_function.fn["dispatch"].arn
    role_arn = aws_iam_role.scheduler.arn
    retry_policy {
      maximum_retry_attempts = 0 # Lambda retries failed asynchronous invocations.
    }
  }
}

resource "aws_scheduler_schedule" "cleanup" {
  name                = "quickread-cleanup"
  schedule_expression = "rate(1 hour)"
  flexible_time_window { mode = "OFF" }
  target {
    arn      = aws_lambda_function.fn["cleanup"].arn
    role_arn = aws_iam_role.scheduler.arn
    input    = "{}"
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
