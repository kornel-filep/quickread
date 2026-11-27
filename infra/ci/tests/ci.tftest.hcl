# Offline plan with a mocked provider: the deploy role only trusts main and cannot edit itself.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_route53_zone" {
    defaults = { arn = "arn:aws:route53:::hostedzone/Z0TEST" }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
  }
}

run "plan" {
  command = plan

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
    # CreateCanary reads AWS's Synthetics runtime library with the caller's rights (.specify/bugs/synthetics-library-access)
    condition = anytrue([
      for s in jsondecode(aws_iam_role_policy.deploy.policy).Statement :
      contains(flatten([s.Action]), "s3:GetObjectVersion") && contains(flatten([s.Resource]), "arn:aws:s3:::aws-synthetics-library-*")
    ])
    error_message = "the deploy role must be able to read the Synthetics runtime library"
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
      "token.actions.githubusercontent.com:sub" = "repo:kornel-filep@28757957/quickread@1472833255:pull_request"
    }
    error_message = "only pull requests of kornel-filep/quickread may assume the evals role"
  }
  assert {
    # specs/014-eval-gate-redteam: the PR role calls models, the guardrail and writes two ledger prefixes, nothing else
    condition = length(setsubtract(flatten([for s in jsondecode(aws_iam_role_policy.evals.policy).Statement : flatten([s.Action])]),
    ["bedrock:InvokeModel", "bedrock:ApplyGuardrail", "bedrock:ListGuardrails", "s3:PutObject"])) == 0
    error_message = "the evals role may only invoke models, apply and list guardrails, and put ledger objects"
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.evals.policy).Statement :
      alltrue([for r in flatten([s.Resource]) : strcontains(r, "/ledger/suite=golden_pr/") || strcontains(r, "/ledger/suite=redteam/")])
      if contains(flatten([s.Action]), "s3:PutObject")
    ])
    error_message = "the evals role may only write the golden_pr and redteam ledger suites"
  }
}
