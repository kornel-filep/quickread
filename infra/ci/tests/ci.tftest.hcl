# Offline plan with a mocked provider: the deploy role only trusts main and cannot edit itself.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_route53_zone" {
    defaults = { arn = "arn:aws:route53:::hostedzone/Z0TEST" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/github-pr-boundary-quickread" }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
  }
}

run "plan" {
  command = plan

  assert {
    condition     = length(aws_iam_role_policy.deploy.policy) <= 10240
    error_message = "The inline deployment policy exceeds the IAM role quota."
  }
  assert {
    condition = (aws_iam_role_policy_attachment.identity.role == aws_iam_role.deploy.name &&
      length(aws_iam_policy.identity.policy) <= 6144 &&
      alltrue([for s in jsondecode(aws_iam_policy.identity.policy).Statement :
        alltrue([for a in flatten([s.Action]) : startswith(a, "cognito-idp:") ||
    (startswith(a, "secretsmanager:") && endswith(s.Resource, "secret:quickread/qa-??????"))])]))
    error_message = "Only QA owns a managed password version. The reader migration uses an operator."
  }
  assert {
    condition = (one([for s in jsondecode(aws_iam_policy.identity.policy).Statement : s if s.Sid == "CreatePool"]).Condition.StringEquals["aws:RequestTag/Project"] == "quickread" &&
      one([for s in jsondecode(aws_iam_policy.identity.policy).Statement : s if s.Sid == "ReaderPool"]).Condition.StringEquals["aws:ResourceTag/Project"] == "quickread" &&
      !anytrue([for a in flatten([for s in concat(jsondecode(aws_iam_policy.identity.policy).Statement, jsondecode(aws_iam_role_policy.deploy.policy).Statement) : flatten([s.Action])]) : startswith(a, "cognito-idp:Admin") || contains(["cognito-idp:*", "bedrock:PutModelInvocationLoggingConfiguration", "secretsmanager:*"], a)])
    )
    error_message = "Deployment may configure only tagged pools, cannot manage readers and cannot enable content logging."
  }
  assert {
    condition = (alltrue([for a in flatten([for s in jsondecode(aws_iam_policy.pr_boundary.policy).Statement : flatten([s.Action])]) : !startswith(a, "cognito-idp:") && !startswith(a, "secretsmanager:")])
      && one([for s in jsondecode(aws_iam_policy.pr_boundary.policy).Statement : s if s.Sid == "Catalogue"]).Condition.Null["dynamodb:LeadingKeys"] == "false"
    && toset(one([for s in jsondecode(aws_iam_policy.pr_boundary.policy).Statement : s if s.Sid == "Catalogue"]).Condition["ForAllValues:StringLike"]["dynamodb:LeadingKeys"]) == toset(["TOPIC#*", "HISTORY#*", "FEEDBACK#*", "LEARNING#*", "CHAT"]))
    error_message = "PR runtimes may only use scoped test data and cannot access identities or secrets."
  }

  assert {
    condition = jsondecode(aws_iam_role.deploy.assume_role_policy).Statement[0].Condition.StringEquals == {
      "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
      "token.actions.githubusercontent.com:sub" = "repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main"
    }
    error_message = "only main of kornel-filep/quickread may assume the deploy role"
  }
  assert {
    condition     = !startswith(aws_iam_role.deploy.name, "quickread-")
    error_message = "the deploy role must be outside role/quickread-*, or it could widen its own permissions"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      s.Resource == "arn:aws:iam::123456789012:role/quickread-*" || (
        s.Resource == "arn:aws:iam::123456789012:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"
        && length(setsubtract(flatten([s.Action]), ["iam:CreateServiceLinkedRole", "iam:GetRole"])) == 0
      )
      if anytrue([for a in flatten([s.Action]) : startswith(a, "iam:")])
    ])
    error_message = "IAM actions must be limited to role/quickread-* (plus creating/reading the Application Signals service-linked role)"
  }
  assert {
    condition = !anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      anytrue([for a in flatten([s.Action]) : contains(["iam:*", "*"], a)])
    ])
    error_message = "no IAM wildcard"
  }
  assert {
    # attaching is allowed for exactly one AWS managed policy (Application Signals), never e.g. AdministratorAccess
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      try(s.Condition.ArnEquals["iam:PolicyARN"], "") == "arn:aws:iam::aws:policy/CloudWatchLambdaApplicationSignalsExecutionRolePolicy"
      if anytrue([for a in flatten([s.Action]) : contains(["iam:AttachRolePolicy", "iam:PutRolePermissionsBoundary"], a)])
    ])
    error_message = "managed-policy attach must be limited to the Application Signals execution policy"
  }
  assert {
    condition = !anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      anytrue([for r in flatten([s.Resource]) : strcontains(r, "quickread-tofu-state-123456789012/") && !strcontains(r, "/quickread/terraform.tfstate") && !strcontains(r, "/quickread-qa/terraform.tfstate")])
    ])
    error_message = "the deploy role may only touch the main and QA dashboard state objects, not ci.tfstate"
  }
  assert {
    # enabling Transaction Search (aws_xray_trace_segment_destination) creates aws/spans with the caller's rights
    condition = anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      contains(flatten([s.Resource]), "arn:aws:logs:eu-central-1:123456789012:log-group:aws/spans")
      if length(setsubtract(["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutRetentionPolicy"], flatten([s.Action]))) == 0
    ])
    error_message = "the deploy role must be able to create and configure the aws/spans log group (Transaction Search)"
  }
  assert {
    condition = anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement : contains(flatten([s.Action]), "application-signals:StartDiscovery")
    ])
    error_message = "enabling Transaction Search needs application-signals:StartDiscovery"
  }
  assert {
    # CreateCanary reads AWS's Synthetics runtime library with the caller's rights (docs/bugs/synthetics-library-access)
    condition = anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      contains(flatten([s.Action]), "s3:GetObjectVersion") && contains(flatten([s.Resource]), "arn:aws:s3:::aws-synthetics-library-*")
    ])
    error_message = "the deploy role must be able to read the Synthetics runtime library"
  }
  assert {
    # CreateEvaluator is authorized on * only (specs/023-agentcore-evaluations); the QA stack's tag scopes it
    condition = anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      s.Action == "bedrock-agentcore:CreateEvaluator" && s.Resource == "*" && s.Condition.StringEquals["aws:RequestTag/App"] == "quickread-qa"
    ])
    error_message = "the deploy role must be able to create the QA stack's AgentCore evaluator, and only with its tag"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      try(s.Condition.StringLike["kms:ViaService"], "") == "s3.eu-central-1.amazonaws.com"
      if contains(flatten([s.Action]), "kms:Decrypt")
    ])
    error_message = "kms:Decrypt only through S3"
  }
  assert {
    condition = jsondecode(aws_iam_role.evals.assume_role_policy).Statement[0].Condition.StringEquals == {
      "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
      "token.actions.githubusercontent.com:sub" = [
        "repo:kornel-filep@28757957/quickread@1472833255:pull_request",
        "repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main",
      ]
    }
    error_message = "only pull requests of kornel-filep/quickread (and main, for the sweeper) may assume the PR role"
  }
  assert {
    # specs/017-pr-agent-stacks: everything the PR role names is a pull-request resource, its state, its ledger suites,
    # the state bucket's key list, or a model; never production's table, memory, secrets, roles, runtime or state
    condition = alltrue([
      for r in flatten([for s in jsondecode(aws_iam_role_policy.evals.policy).Statement : flatten([s.Resource])]) :
      r == "*" || r == "arn:aws:s3:::quickread-tofu-state-123456789012" || can(regex("quickread-pr-|quickread_pr_|/quickread/pr/|/ledger/suite=(golden_pr|redteam)/|foundation-model/amazon\\.|inference-profile/|guardrail/\\*$|guardrail-profile/|workload-identity-directory/default$|log-group:\\*$|(runtime|workload-identity|runtime-endpoint)/\\?$", r))
    ])
    error_message = "the PR role may only name pull-request resources, pull-request state, its ledger suites and models"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      s.Resource != "*" || s.Sid == "Models" || try(s.Condition.StringEquals["aws:RequestTag/Project"], "") == "quickread-pr"
      || length(setsubtract(flatten([s.Action]), ["iam:ListRoles", "tag:GetResources", "bedrock-agentcore:ListAgentRuntimes", "bedrock-agentcore:ListAgentRuntimeVersions", "bedrock-agentcore:ListAgentRuntimeEndpoints", "bedrock-agentcore:ListWorkloadIdentities"])) == 0
    ])
    error_message = "a PR-role grant on * is a list call, or a create that must carry the Project=quickread-pr tag"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      try(s.Condition.StringEquals["iam:PermissionsBoundary"], "") == aws_iam_policy.pr_boundary.arn
      if length(setintersection(flatten([s.Action]), ["iam:CreateRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:PutRolePermissionsBoundary", "iam:AttachRolePolicy"])) > 0
    ])
    error_message = "the PR role may create or change a role only with the boundary in place"
  }
  assert {
    condition = !anytrue([
      for a in flatten([for s in jsondecode(aws_iam_role_policy.evals.policy).Statement : flatten([s.Action])]) :
      a == "*" || a == "iam:*" || strcontains(a, "PermissionsBoundary") && a != "iam:PutRolePermissionsBoundary" || can(regex("^iam:.*Policy(Version)?$", a)) && !contains(["iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:GetRolePolicy"], a)
    ])
    error_message = "the PR role cannot remove a boundary or touch managed policies (the boundary itself)"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      alltrue([for r in flatten([s.Resource]) : can(regex("/\\?$", r))])
      if contains(flatten([s.Action]), "bedrock-agentcore:*")
    ])
    error_message = "bedrock-agentcore:* only on the one-character placeholder ARNs CreateAgentRuntime checks before ids exist"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      try(s.Condition.StringEquals["aws:ResourceTag/Project"], "") == "quickread-pr" || try(s.Condition.Null["aws:ResourceTag/Project"], "") == "true"
      if contains(flatten([s.Resource]), "arn:aws:bedrock:*:123456789012:guardrail/*")
    ])
    error_message = "guardrail ids are random: the PR role may only act on guardrails tagged (or being tagged) as pull-request ones"
  }
  assert {
    condition = (!anytrue([for s in jsondecode(aws_iam_policy.pr_boundary.policy).Statement : anytrue([for a in flatten([s.Action]) : startswith(a, "iam:") || strcontains(a, "*")])])
      && alltrue([for s in jsondecode(aws_iam_policy.pr_boundary.policy).Statement : alltrue([for r in flatten([s.Resource]) : !can(regex("table/quickread$|bucket/quickread-memory|secret:", r))])])
    && !startswith(aws_iam_policy.pr_boundary.name, "quickread-pr-"))
    error_message = "the boundary grants no IAM or wildcard actions, nothing of production's data, and is out of the PR role's reach"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      alltrue([for r in flatten([s.Resource]) : strcontains(r, "/ledger/suite=golden_pr/") || strcontains(r, "/ledger/suite=redteam/") || strcontains(r, "quickread-pr-") || strcontains(r, "/quickread/pr/")])
      if contains(flatten([s.Action]), "s3:PutObject") || contains(flatten([s.Action]), "s3:*")
    ])
    error_message = "the PR role may only write its two ledger suites, pull-request buckets and pull-request state"
  }
}
