# The agents module as production and pull-request stacks use it (specs/017-pr-agent-stacks). Mocked provider, no AWS.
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
  mock_resource "aws_bedrock_guardrail" {
    defaults = { guardrail_id = "gr-test", guardrail_arn = "arn:aws:bedrock:eu-central-1:123456789012:guardrail/gr-test", version = "DRAFT" }
  }
}

variables {
  runtime_name         = "quickread_agents"
  role_name            = "quickread-agent"
  guardrail_name       = "quickread"
  model_id             = "eu.amazon.nova-2-lite-v1:0"
  bedrock_region       = "eu-central-1"
  table                = { name = "quickread", arn = "arn:aws:dynamodb:eu-central-1:123456789012:table/quickread" }
  memory               = { bucket = "quickread-memory", index_arn = "arn:aws:s3vectors:eu-central-1:123456789012:bucket/quickread-memory/index/stories" }
  code                 = { bucket = "quickread-code-x", bucket_arn = "arn:aws:s3:::quickread-code-x", key = "agent.zip", version_id = "v123" }
  anthropic_secret_arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:quickread/anthropic-abc"
}

run "production" {
  command = plan

  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_artifact[0].code_configuration[0].entry_point == tolist(["opentelemetry-instrument", "main.py"])
    error_message = "runtime must start main.py under ADOT (specs/006-observability-evals)"
  }
  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agents.agent_runtime_artifact[0].code_configuration[0].code[0].s3[0].prefix == "agent.zip"
    error_message = "runtime must run the zip that contains ADOT"
  }
  assert {
    condition = (aws_bedrockagentcore_agent_runtime.agents.environment_variables == tomap({
      TABLE_NAME   = "quickread", MODEL_ID = "eu.amazon.nova-2-lite-v1:0", BEDROCK_REGION = "eu-central-1", MEMORY_BUCKET = "quickread-memory",
      GUARDRAIL_ID = "gr-test", GUARDRAIL_VERSION = "DRAFT"
    }))
    error_message = "the agents get their table, model, story memory (specs/007-semantic-memory) and guardrail"
  }
  assert {
    condition = (one([for f in aws_bedrock_guardrail.agents.content_policy_config[0].filters_config : f if f.type == "PROMPT_ATTACK"]).input_strength == "HIGH"
      && aws_bedrock_guardrail.agents.content_policy_config[0].tier_config[0].tier_name == "STANDARD"
    && one(aws_bedrock_guardrail.agents.contextual_grounding_policy_config[0].filters_config).type == "GROUNDING")
    error_message = "guardrail: prompt attacks (STANDARD tier) and grounding (specs/007-bedrock-guardrails)"
  }
  assert {
    condition     = anytrue([for st in data.aws_iam_policy_document.agent.statement : contains(st.actions, "secretsmanager:GetSecretValue") && st.resources == toset([var.anthropic_secret_arn])])
    error_message = "the runtime can read the Anthropic key secret (specs/013-claude-provider)"
  }
  assert {
    condition     = aws_iam_role.agent.permissions_boundary == null
    error_message = "production's role has no boundary"
  }
}

run "pull_request" {
  command = plan
  variables {
    runtime_name         = "quickread_pr_7_agents"
    role_name            = "quickread-pr-7-agent"
    guardrail_name       = "quickread-pr-7"
    anthropic_secret_arn = null
    permissions_boundary = "arn:aws:iam::123456789012:policy/github-pr-boundary-quickread"
  }

  assert {
    condition     = !anytrue([for st in data.aws_iam_policy_document.agent.statement : contains(st.actions, "secretsmanager:GetSecretValue")])
    error_message = "a pull-request runtime gets no secret"
  }
  assert {
    condition     = aws_iam_role.agent.permissions_boundary == "arn:aws:iam::123456789012:policy/github-pr-boundary-quickread"
    error_message = "a pull-request role carries the boundary (specs/017-pr-agent-stacks)"
  }
  assert {
    condition     = anytrue([for st in data.aws_iam_policy_document.agent.statement : contains(flatten([st.resources]), "arn:aws:bedrock-agentcore:eu-central-1:123456789012:workload-identity-directory/default/workload-identity/quickread_pr_7_agents-*")])
    error_message = "workload tokens are scoped to this runtime's identity"
  }
}
