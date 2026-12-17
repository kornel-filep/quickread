# The agents' runtime, its role and the guardrail in front of them: production (infra/main.tf) and every pull-request
# stack (infra/pr, specs/017-pr-agent-stacks) deploy this same definition, so a pull request tests what will ship.

data "aws_caller_identity" "me" {}
data "aws_region" "current" {}

locals {
  account     = data.aws_caller_identity.me.account_id
  arn_pfx     = "arn:aws:%s:${data.aws_region.current.region}:${local.account}"
  embed_model = "arn:aws:bedrock:${var.bedrock_region}::foundation-model/amazon.titan-embed-text-v2:0"
}

# ---------------------------------------------------------------- Bedrock guardrail (specs/007-bedrock-guardrails)

# The agents call it through ApplyGuardrail: prompt-attack screening of feed text, read articles and chat messages
# before the model sees them, and contextual grounding of each summary against its article. No PII, topic, word or
# harmful-content filters (owner's choice).
resource "aws_bedrock_guardrail" "agents" {
  region                    = var.bedrock_region # ApplyGuardrail goes to the endpoint the agents already call
  name                      = var.guardrail_name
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
      "${format(local.arn_pfx, "bedrock-agentcore")}:workload-identity-directory/default/workload-identity/${var.runtime_name}-*",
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
  dynamic "statement" {
    for_each = var.model_secret_arns
    content {
      actions   = ["secretsmanager:GetSecretValue"]
      resources = [statement.value]
    }
  }
  statement {
    # topics agent: search_news reads the story memory (GetVectors is needed for metadata and filters)
    actions   = ["s3vectors:QueryVectors", "s3vectors:GetVectors"]
    resources = [var.memory.index_arn]
  }
  statement {
    # the guardrail, and its EU profile in each region it routes to
    actions   = ["bedrock:ApplyGuardrail"]
    resources = [aws_bedrock_guardrail.agents.guardrail_arn, "arn:aws:bedrock:*:${local.account}:guardrail-profile/eu.guardrail.v1:0"]
  }
  statement {
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["${var.code.bucket_arn}/*"]
  }
  statement {
    actions   = ["dynamodb:Query", "dynamodb:GetItem"]
    resources = [var.table.arn]
    condition {
      test     = "Null"
      variable = "dynamodb:LeadingKeys"
      values   = ["false"]
    }
    condition {
      test     = "ForAllValues:StringLike"
      variable = "dynamodb:LeadingKeys"
      values   = ["TOPIC#*", "HISTORY#*", "LEARNING#*", "FEEDBACK#*"]
    }
  }
  statement {
    actions   = ["dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem"]
    resources = [var.table.arn]
    condition {
      test     = "Null"
      variable = "dynamodb:LeadingKeys"
      values   = ["false"]
    }
    condition {
      test     = "ForAllValues:StringLike"
      variable = "dynamodb:LeadingKeys"
      values   = ["TOPIC#*", "HISTORY#*"]
    }
  }
  statement {
    # The runtime can consume a signed-in chat grant. It cannot issue one.
    actions   = ["dynamodb:DeleteItem"]
    resources = [var.table.arn]
    condition {
      test     = "Null"
      variable = "dynamodb:LeadingKeys"
      values   = ["false"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "dynamodb:LeadingKeys"
      values   = ["CHAT"]
    }
  }
}

resource "aws_iam_role" "agent" {
  name                 = var.role_name
  permissions_boundary = var.permissions_boundary
  assume_role_policy   = data.aws_iam_policy_document.agent_trust.json
}

resource "aws_iam_role_policy" "agent" {
  role   = aws_iam_role.agent.id
  policy = data.aws_iam_policy_document.agent.json
}

resource "aws_bedrockagentcore_agent_runtime" "agents" {
  agent_runtime_name = var.runtime_name
  role_arn           = aws_iam_role.agent.arn

  agent_runtime_artifact {
    code_configuration {
      entry_point = ["opentelemetry-instrument", "main.py"] # ADOT: spans, logs and Bedrock GenAI spans to AgentCore Observability
      runtime     = "PYTHON_3_13"
      code {
        s3 {
          bucket     = var.code.bucket
          prefix     = var.code.key
          version_id = var.code.version_id
        }
      }
    }
  }

  network_configuration {
    network_mode = "PUBLIC"
  }

  environment_variables = {
    OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT = "false"
    OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT         = "NO_CONTENT"
    TABLE_NAME                                         = var.table.name
    MODEL_ID                                           = var.model_id
    BEDROCK_REGION                                     = var.bedrock_region
    MEMORY_BUCKET                                      = var.memory.bucket
    GUARDRAIL_ID                                       = aws_bedrock_guardrail.agents.guardrail_id
    # shortcut: the working draft, i.e. what tofu last applied; publish numbered versions if rollbacks are ever needed
    GUARDRAIL_VERSION = aws_bedrock_guardrail.agents.version
  }

  depends_on = [aws_iam_role_policy.agent]
}
