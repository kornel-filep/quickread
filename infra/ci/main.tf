# The identity GitHub Actions deploys with (specs/005-deploy-on-merge). Applied by hand from Kornel's
# machine, never by the deploy itself, so a merged change cannot widen these permissions.

locals {
  account = data.aws_caller_identity.me.account_id
  arn     = "arn:aws:%s:${var.region}:${local.account}:%s"
  state   = "arn:aws:s3:::quickread-tofu-state-${local.account}"
}

data "aws_route53_zone" "domain" {
  name = var.domain
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Named outside role/quickread-*, the only roles this role may change.
resource "aws_iam_role" "deploy" {
  name = "github-deploy-quickread"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          # The repo uses GitHub's immutable subject claim (owner and repo with their numeric ids):
          # gh api repos/kornel-filep/quickread/actions/oidc/customization/sub
          "token.actions.githubusercontent.com:sub" = "repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main"
        }
      }
    }]
  })
}

# Pool configuration is separate to stay within the role's aggregate inline policy limit.
resource "aws_iam_policy" "identity" {
  name = "github-identity-quickread"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "CreatePool", Effect = "Allow"
        Action    = "cognito-idp:CreateUserPool", Resource = "*"
        Condition = { StringEquals = { "aws:RequestTag/Project" = "quickread" } }
      },
      {
        Sid = "ReaderPool", Effect = "Allow"
        Action = [
          "cognito-idp:DescribeUserPool", "cognito-idp:UpdateUserPool", "cognito-idp:ListTagsForResource", "cognito-idp:TagResource", "cognito-idp:UntagResource",
          "cognito-idp:GetUserPoolMfaConfig", "cognito-idp:SetUserPoolMfaConfig", "cognito-idp:CreateUserPoolClient", "cognito-idp:DescribeUserPoolClient",
          "cognito-idp:UpdateUserPoolClient", "cognito-idp:DeleteUserPoolClient"
        ]
        Resource  = format(local.arn, "cognito-idp", "userpool/*")
        Condition = { StringEquals = { "aws:ResourceTag/Project" = "quickread" } }
      },
      {
        Sid      = "QaPassword", Effect = "Allow"
        Action   = ["secretsmanager:GetSecretValue", "secretsmanager:PutSecretValue", "secretsmanager:UpdateSecretVersionStage"]
        Resource = format(local.arn, "secretsmanager", "secret:quickread/qa-??????")
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "identity" {
  role       = aws_iam_role.deploy.name
  policy_arn = aws_iam_policy.identity.arn
}

# Service-wide actions, but only on the resource names infra/main.tf creates: the AWS provider reads many
# APIs per resource and a missing one fails a deploy on main. IAM is listed action by action.
# shortcut: no permissions boundary, so a merged change can create a quickread-* role with more access
# than this one; add a boundary on every stack role if anyone besides Kornel can merge to main.
resource "aws_iam_role_policy" "deploy" {
  name = "deploy-quickread"
  role = aws_iam_role.deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "StateList"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = local.state
      },
      {
        Sid      = "StateObject" # the main and QA dashboard (specs/016-qa-dashboard) states and their lock files, not ci.tfstate
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = ["${local.state}/quickread/terraform.tfstate*", "${local.state}/quickread-qa/terraform.tfstate*"]
      },
      {
        # code bucket, audio digest bucket (specs/007-polly-audio-digest), canary results (specs/007-live-quality-evals),
        # quality ledger (specs/010-quality-ledger; CI also writes eval records there), talk deck (specs/025-demo-site)
        Sid      = "Buckets"
        Effect   = "Allow"
        Action   = "s3:*"
        Resource = flatten([for b in ["code", "audio", "canary", "quality", "qa", "demo"] : ["arn:aws:s3:::quickread-${b}-*", "arn:aws:s3:::quickread-${b}-*/*"]])
      },
      {
        Sid    = "LedgerCatalog" # specs/010-quality-ledger: the Glue database and table Athena queries
        Effect = "Allow"
        Action = [
          "glue:CreateDatabase", "glue:GetDatabase", "glue:UpdateDatabase", "glue:DeleteDatabase",
          "glue:CreateTable", "glue:GetTable", "glue:GetTables", "glue:UpdateTable", "glue:DeleteTable", "glue:GetPartitions",
          "glue:GetTags", "glue:TagResource", "glue:UntagResource",
        ]
        Resource = [
          format(local.arn, "glue", "catalog"),
          format(local.arn, "glue", "database/quickread_quality"),
          format(local.arn, "glue", "table/quickread_quality/*"),
        ]
      },
      {
        Sid      = "LedgerWorkgroup" # the Athena workgroup and its saved queries
        Effect   = "Allow"
        Action   = "athena:*"
        Resource = format(local.arn, "athena", "workgroup/quickread")
      },
      {
        Sid    = "Roles"
        Effect = "Allow"
        Action = [
          "iam:GetRole", "iam:CreateRole", "iam:DeleteRole", "iam:UpdateRole", "iam:UpdateAssumeRolePolicy",
          "iam:TagRole", "iam:UntagRole", "iam:ListRoleTags",
          "iam:GetRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:ListRolePolicies",
          "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole",
        ]
        Resource = "arn:aws:iam::${local.account}:role/quickread-*"
      },
      {
        Sid       = "AttachAppSignalsPolicy" # the one AWS managed policy the stack attaches (specs/006-observability-evals)
        Effect    = "Allow"
        Action    = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
        Resource  = "arn:aws:iam::${local.account}:role/quickread-*"
        Condition = { ArnEquals = { "iam:PolicyARN" = "arn:aws:iam::aws:policy/CloudWatchLambdaApplicationSignalsExecutionRolePolicy" } }
      },
      {
        Sid      = "PassRoles"
        Effect   = "Allow"
        Action   = "iam:PassRole"
        Resource = "arn:aws:iam::${local.account}:role/quickread-*"
        Condition = {
          StringEquals = {
            "iam:PassedToService" = ["lambda.amazonaws.com", "bedrock-agentcore.amazonaws.com", "scheduler.amazonaws.com", "bedrock.amazonaws.com", "synthetics.amazonaws.com", "codebuild.amazonaws.com"]
          }
        }
      },
      {
        Sid    = "StackResources"
        Effect = "Allow"
        Action = [
          "dynamodb:*", "secretsmanager:CreateSecret", "secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy", "secretsmanager:ListSecretVersionIds", "secretsmanager:TagResource", "secretsmanager:UntagResource", "ses:*", "bedrock-agentcore:*", "lambda:*", "logs:*",
          "scheduler:*", "budgets:*", "resource-groups:*", "sns:*", "cloudwatch:*", "synthetics:*", "s3vectors:*",
          "codebuild:*", # the QA dashboard's eval runner (specs/016-qa-dashboard)
        ]
        Resource = [
          format(local.arn, "dynamodb", "table/quickread"),
          format(local.arn, "dynamodb", "table/quickread/*"),
          format(local.arn, "secretsmanager", "secret:quickread/*"),
          format(local.arn, "ses", "identity/*"),
          format(local.arn, "bedrock-agentcore", "*"),
          format(local.arn, "lambda", "function:quickread-*"),
          format(local.arn, "logs", "log-group:/aws/lambda/quickread-*"),
          format(local.arn, "logs", "log-group:/aws/bedrock/quickread/*"),
          format(local.arn, "sns", "quickread-*"),
          format(local.arn, "cloudwatch", "alarm:quickread-*"),
          "arn:aws:cloudwatch::${local.account}:dashboard/quickread",
          format(local.arn, "scheduler", "schedule/default/quickread-*"),
          "arn:aws:budgets::${local.account}:budget/quickread-*",
          format(local.arn, "resource-groups", "group/quickread"),
          format(local.arn, "s3vectors", "bucket/quickread-memory"),
          format(local.arn, "s3vectors", "bucket/quickread-memory/*"),
          format(local.arn, "synthetics", "canary:quickread-*"),
          # Synthetics creates the canary's function, code layer and log group with the caller's rights
          format(local.arn, "lambda", "function:cwsyn-quickread-*"),
          format(local.arn, "lambda", "layer:cwsyn-quickread-*"),
          format(local.arn, "logs", "log-group:/aws/lambda/cwsyn-quickread-*"),
          format(local.arn, "codebuild", "project/quickread-*"),
          format(local.arn, "logs", "log-group:/aws/codebuild/quickread-*"),
        ]
      },
      {
        # The QA stack's QuickRead-rubric evaluator (specs/023-agentcore-evaluations): CreateEvaluator takes no resource ARN
        # (service authorization reference), so the request tag scopes it; the evaluator's own ARN is in StackResources.
        Sid       = "CreateEvaluator"
        Effect    = "Allow"
        Action    = "bedrock-agentcore:CreateEvaluator"
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestTag/App" = "quickread-qa" } }
      },
      {
        Sid      = "SyntheticsAccount" # specs/007-live-quality-evals; from AWS's CloudWatchSyntheticsFullAccess
        Effect   = "Allow"
        Action   = ["synthetics:DescribeRuntimeVersions", "s3:ListAllMyBuckets", "s3:GetBucketLocation"]
        Resource = "*"
      },
      {
        # CreateCanary has Lambda read AWS's runtime library with the caller's rights (docs/bugs/synthetics-library-access)
        Sid      = "SyntheticsLibrary"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = "arn:aws:s3:::aws-synthetics-library-*"
      },
      {
        Sid       = "SyntheticsLibraryKms" # same as CloudWatchSyntheticsFullAccess: decrypt only through S3
        Effect    = "Allow"
        Action    = "kms:Decrypt"
        Resource  = "arn:aws:kms:*:*:key/*"
        Condition = { StringLike = { "kms:ViaService" = "s3.${var.region}.amazonaws.com" } }
      },
      {
        Sid    = "SyntheticsRuntimeLayers" # the AWS-published runtime layers a canary is built on
        Effect = "Allow"
        Action = "lambda:GetLayerVersion"
        Resource = [
          "arn:aws:lambda:${var.region}:*:layer:Synthetics:*",
          "arn:aws:lambda:${var.region}:*:layer:Synthetics_Selenium:*",
          "arn:aws:lambda:${var.region}:*:layer:AWS-CW-Synthetics*:*",
        ]
      },
      {
        # awscc creates the SLOs through the Cloud Control API, which then calls Application Signals with these rights
        Sid      = "CloudControl"
        Effect   = "Allow"
        Action   = ["cloudformation:CreateResource", "cloudformation:GetResource", "cloudformation:UpdateResource", "cloudformation:DeleteResource", "cloudformation:GetResourceRequestStatus", "cloudformation:ListResources"]
        Resource = "*"
      },
      {
        Sid      = "ServiceLevelObjectives"
        Effect   = "Allow"
        Action   = ["application-signals:*"]
        Resource = format(local.arn, "application-signals", "slo/quickread-*")
      },
      {
        Sid      = "ServiceLevelObjectivesAccount" # listing, create (may not take a resource ARN) and its metric check
        Effect   = "Allow"
        Action   = ["application-signals:ListServiceLevelObjectives", "application-signals:CreateServiceLevelObjective", "cloudwatch:GetMetricData"]
        Resource = "*"
      },
      {
        Sid      = "DescribeLogGroups" # account-level API the log group resource uses to read itself
        Effect   = "Allow"
        Action   = "logs:DescribeLogGroups"
        Resource = format(local.arn, "logs", "log-group:*")
      },
      {
        Sid    = "AccountObservabilitySettings" # Transaction Search and model invocation logging have no resource ARN
        Effect = "Allow"
        Action = [
          "xray:GetTraceSegmentDestination", "xray:UpdateTraceSegmentDestination", "xray:GetIndexingRules", "xray:UpdateIndexingRule",
          "logs:PutResourcePolicy", "logs:DescribeResourcePolicies", "logs:DeleteResourcePolicy",
          "bedrock:GetModelInvocationLoggingConfiguration",
          "bedrock:DeleteModelInvocationLoggingConfiguration",
        ]
        Resource = "*"
      },
      {
        # UpdateTraceSegmentDestination creates and configures these two AWS-named log groups with the caller's rights
        # (the action list is AWS's own, docs "Enable transaction search" > Prerequisites)
        Sid    = "TransactionSearchLogGroups"
        Effect = "Allow"
        Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutRetentionPolicy"]
        Resource = flatten([for g in ["aws/spans", "/aws/application-signals/data"] : [
          format(local.arn, "logs", "log-group:${g}"),
          format(local.arn, "logs", "log-group:${g}:*"),
        ]])
      },
      {
        # Enabling Transaction Search also starts Application Signals discovery (AWS's prerequisites list these):
        # the service-linked role and its CloudTrail channel are AWS-owned and fixed by name.
        Sid      = "TransactionSearchAppSignals"
        Effect   = "Allow"
        Action   = ["application-signals:StartDiscovery"]
        Resource = "*"
      },
      {
        Sid       = "AppSignalsServiceLinkedRole"
        Effect    = "Allow"
        Action    = ["iam:CreateServiceLinkedRole", "iam:GetRole"]
        Resource  = "arn:aws:iam::${local.account}:role/aws-service-role/application-signals.cloudwatch.amazonaws.com/AWSServiceRoleForCloudWatchApplicationSignals"
        Condition = { StringLikeIfExists = { "iam:AWSServiceName" = "application-signals.cloudwatch.amazonaws.com" } }
      },
      {
        Sid      = "AppSignalsCloudTrailChannel"
        Effect   = "Allow"
        Action   = ["cloudtrail:CreateServiceLinkedChannel"]
        Resource = "arn:aws:cloudtrail:${var.region}:${local.account}:channel/aws-service-channel/application-signals/*"
      },
      {
        Sid      = "AdotLayer" # the AWS-published ADOT layer the Lambdas use
        Effect   = "Allow"
        Action   = "lambda:GetLayerVersion"
        Resource = "arn:aws:lambda:${var.region}:615299751070:layer:AWSOpenTelemetryDistroPython:*"
      },
      {
        Sid    = "Guardrail" # specs/007-bedrock-guardrails; STANDARD tier also needs the EU guardrail profile
        Effect = "Allow"
        Action = [
          "bedrock:CreateGuardrail", "bedrock:UpdateGuardrail", "bedrock:DeleteGuardrail", "bedrock:GetGuardrail",
          "bedrock:ListGuardrails", "bedrock:TagResource", "bedrock:UntagResource", "bedrock:ListTagsForResource",
        ]
        Resource = [format(local.arn, "bedrock", "guardrail/*"), format(local.arn, "bedrock", "guardrail-profile/eu.guardrail.v1:0")]
      },
      {
        Sid    = "LiveEvals" # make eval-live --publish after a deploy (job eval-live, opt-in)
        Effect = "Allow"
        Action = ["bedrock:InvokeModel"]
        Resource = [
          "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
          "arn:aws:bedrock:*::foundation-model/amazon.titan-embed-text-v2:0", # dedup and recall evals (specs/007-semantic-memory)
          format(local.arn, "bedrock", "inference-profile/*"),
        ]
      },
      {
        Sid      = "DomainCertificate" # specs/009-custom-domain: CloudFront's certificate lives in us-east-1
        Effect   = "Allow"
        Action   = "acm:*"
        Resource = "arn:aws:acm:us-east-1:${local.account}:certificate/*"
      },
      {
        Sid      = "DomainCertificateRequest" # RequestCertificate and ListCertificates take no resource ARN
        Effect   = "Allow"
        Action   = ["acm:RequestCertificate", "acm:ListCertificates"]
        Resource = "*"
      },
      {
        Sid      = "DomainDistribution"
        Effect   = "Allow"
        Action   = "cloudfront:*"
        Resource = ["arn:aws:cloudfront::${local.account}:distribution/*", "arn:aws:cloudfront::${local.account}:origin-access-control/*"] # OAC: specs/025-demo-site
      },
      {
        Sid      = "DomainRecords" # only the registrar-created zone of var.domain
        Effect   = "Allow"
        Action   = ["route53:GetHostedZone", "route53:ListResourceRecordSets", "route53:ChangeResourceRecordSets", "route53:ListTagsForResource"]
        Resource = data.aws_route53_zone.domain.arn
      },
      {
        Sid      = "DomainLookup" # the zone data source lists zones; record changes are polled until INSYNC
        Effect   = "Allow"
        Action   = ["route53:ListHostedZones", "route53:ListHostedZonesByName", "route53:GetChange"]
        Resource = "*"
      },
      {
        Sid       = "EvalMetrics"
        Effect    = "Allow"
        Action    = "cloudwatch:PutMetricData"
        Resource  = "*"
        Condition = { StringEquals = { "cloudwatch:namespace" = "QuickRead/Evals" } }
      },
    ]
  })
}

# The pull-request identity (specs/014-eval-gate-redteam, specs/017-pr-agent-stacks): each pull request deploys its
# agents as a stack of its own (infra/pr), runs the evals against it and destroys it. A pull request can edit its
# workflow and its OpenTofu code, so this role, not the workflow, is the boundary: it can only touch names with the
# pull-request prefix, pull-request state and its two ledger suites, and every role it creates carries
# aws_iam_policy.pr_boundary, which it cannot change. No production data, secrets, resources or state.
# shortcut: a role it creates can trust any principal (IAM has no condition on trust policies), capped by the boundary
# and deleted within 2 hours by the sweeper; a separate AWS account for pull requests removes this if it ever matters.
locals {
  pr_tag = { "aws:ResourceTag/Project" = "quickread-pr" } # guardrail ids are random: the tag is their scope
  pr_logs = flatten([for g in ["/aws/lambda/quickread-pr-*", "/aws/bedrock-agentcore/runtimes/quickread_pr_*"] : [
    format(local.arn, "logs", "log-group:${g}"), format(local.arn, "logs", "log-group:${g}:*"),
  ]])
  pr_runtimes = [format(local.arn, "bedrock-agentcore", "runtime/quickread_pr_*"), format(local.arn, "bedrock-agentcore", "runtime/quickread_pr_*/runtime-endpoint/*")]
  pr_identities = [
    format(local.arn, "bedrock-agentcore", "workload-identity-directory/default"),
    format(local.arn, "bedrock-agentcore", "workload-identity-directory/default/workload-identity/quickread_pr_*"),
  ]
  guardrails       = "arn:aws:bedrock:*:${local.account}:guardrail/*"
  guardrail_region = "arn:aws:bedrock:*:${local.account}:guardrail-profile/eu.guardrail.v1:0"
  models = [
    "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
    "arn:aws:bedrock:*::foundation-model/amazon.titan-embed-text-v2:0", # dedup, recall and story-memory seeding
    format(local.arn, "bedrock", "inference-profile/*"),
  ]
}

# The ceiling for every role in a pull-request stack: what the agents and the article server need, nothing else.
# Named outside role/quickread-pr-*, and the PR role has no rights on policies, so a pull request cannot widen it.
resource "aws_iam_policy" "pr_boundary" {
  name        = "github-pr-boundary-quickread"
  description = "Permissions boundary of every role a QuickRead pull-request stack creates (specs/017-pr-agent-stacks)"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "Logs", Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = local.pr_logs },
      { Sid = "FindLogGroups", Effect = "Allow", Action = "logs:DescribeLogGroups", Resource = format(local.arn, "logs", "log-group:*") },
      { Sid = "Traces", Effect = "Allow", Action = ["xray:PutTraceSegments", "xray:PutTelemetryRecords", "xray:GetSamplingRules", "xray:GetSamplingTargets"], Resource = "*" },
      {
        Sid       = "RuntimeMetrics", Effect = "Allow", Action = "cloudwatch:PutMetricData", Resource = "*"
        Condition = { StringEquals = { "cloudwatch:namespace" = "bedrock-agentcore" } }
      },
      {
        Sid    = "WorkloadTokens", Effect = "Allow", Resource = local.pr_identities
        Action = ["bedrock-agentcore:GetWorkloadAccessToken", "bedrock-agentcore:GetWorkloadAccessTokenForJWT", "bedrock-agentcore:GetWorkloadAccessTokenForUserId"]
      },
      { Sid = "Models", Effect = "Allow", Action = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"], Resource = local.models },
      { Sid = "Guardrail", Effect = "Allow", Action = "bedrock:ApplyGuardrail", Resource = local.guardrails, Condition = { StringEquals = local.pr_tag } },
      { Sid = "GuardrailProfile", Effect = "Allow", Action = "bedrock:ApplyGuardrail", Resource = local.guardrail_region },
      {
        Sid       = "Catalogue", Effect = "Allow", Resource = format(local.arn, "dynamodb", "table/quickread-pr-*")
        Condition = { "Null" = { "dynamodb:LeadingKeys" = "false" }, "ForAllValues:StringLike" = { "dynamodb:LeadingKeys" = ["TOPIC#*", "HISTORY#*", "FEEDBACK#*", "LEARNING#*", "CHAT"] } }
        Action    = ["dynamodb:Query", "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:UpdateItem", "dynamodb:ConditionCheckItem"]
      },
      { Sid = "StoryMemory", Effect = "Allow", Action = ["s3vectors:QueryVectors", "s3vectors:GetVectors"], Resource = format(local.arn, "s3vectors", "bucket/quickread-pr-*/index/*") },
      { Sid = "Code", Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = "arn:aws:s3:::quickread-pr-*/*" },
    ]
  })
}

resource "aws_iam_role" "evals" {
  name = "github-evals-quickread"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          # pull requests from branches of this repo (forks get no OIDC token), and main for the hourly sweeper
          "token.actions.githubusercontent.com:sub" = [
            "repo:kornel-filep@28757957/quickread@1472833255:pull_request",
            "repo:kornel-filep@28757957/quickread@1472833255:ref:refs/heads/main",
          ]
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "evals" {
  name = "evals-quickread"
  role = aws_iam_role.evals.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "Models", Effect = "Allow", Action = "bedrock:InvokeModel", Resource = local.models }, # judge, embeddings
      {
        Sid      = "LedgerRecords" # specs/010-quality-ledger: only the two suites the gate writes
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = [for s in ["golden_pr", "redteam"] : "arn:aws:s3:::quickread-quality-${local.account}/ledger/suite=${s}/*"]
      },
      # ---- pull-request stacks (specs/017-pr-agent-stacks)
      { Sid = "StateList", Effect = "Allow", Action = "s3:ListBucket", Resource = local.state }, # key names only
      { Sid = "PrState", Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${local.state}/quickread/pr/*" },
      {
        Sid       = "PrRolesWithBoundary" # a role, its inline policies and its boundary change only with the boundary in place
        Effect    = "Allow"
        Action    = ["iam:CreateRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:PutRolePermissionsBoundary"]
        Resource  = "arn:aws:iam::${local.account}:role/quickread-pr-*"
        Condition = { StringEquals = { "iam:PermissionsBoundary" = aws_iam_policy.pr_boundary.arn } }
      },
      {
        Sid    = "PrRoles"
        Effect = "Allow"
        Action = [
          "iam:GetRole", "iam:DeleteRole", "iam:TagRole", "iam:UntagRole", "iam:ListRoleTags", "iam:GetRolePolicy",
          "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole",
        ]
        Resource = "arn:aws:iam::${local.account}:role/quickread-pr-*"
      },
      { Sid = "FindRoles", Effect = "Allow", Action = "iam:ListRoles", Resource = "*" }, # the sweeper's leftover check
      {
        Sid       = "PassPrRoles"
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = "arn:aws:iam::${local.account}:role/quickread-pr-*"
        Condition = { StringEquals = { "iam:PassedToService" = ["bedrock-agentcore.amazonaws.com", "lambda.amazonaws.com"] } }
      },
      {
        Sid       = "CreateRuntime" # CreateAgentRuntime takes no resource ARN; the tag request scopes it
        Effect    = "Allow"
        Action    = "bedrock-agentcore:CreateAgentRuntime"
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestTag/Project" = "quickread-pr" } }
      },
      {
        # CreateAgentRuntime also authorizes its parts before their ids exist (DEFAULT endpoint, workload identity, their
        # tags), as the literal resources runtime/*, workload-identity/* (seen in the first PR runs: CreateAgentRuntimeEndpoint,
        # then TagResource). "?" matches exactly that one "*" character and no real (longer) id, so production's runtime
        # and identity stay out of reach whatever the action.
        Sid    = "CreateRuntimeParts"
        Effect = "Allow"
        Action = "bedrock-agentcore:*"
        Resource = [
          format(local.arn, "bedrock-agentcore", "runtime/?"),
          format(local.arn, "bedrock-agentcore", "runtime/?/runtime-endpoint/?"),
          format(local.arn, "bedrock-agentcore", "workload-identity-directory/default/workload-identity/?"),
        ]
      },
      {
        Sid    = "PrRuntimes" # runtime ids start with the runtime name; Delete also deletes its endpoint and workload identity
        Effect = "Allow"
        Action = [
          "bedrock-agentcore:GetAgentRuntime", "bedrock-agentcore:UpdateAgentRuntime", "bedrock-agentcore:DeleteAgentRuntime",
          "bedrock-agentcore:CreateAgentRuntimeEndpoint", "bedrock-agentcore:GetAgentRuntimeEndpoint", "bedrock-agentcore:UpdateAgentRuntimeEndpoint",
          "bedrock-agentcore:DeleteAgentRuntimeEndpoint", "bedrock-agentcore:InvokeAgentRuntime", "bedrock-agentcore:TagResource",
          "bedrock-agentcore:UntagResource", "bedrock-agentcore:ListTagsForResource",
        ]
        Resource = local.pr_runtimes
      },
      {
        Sid    = "PrWorkloadIdentities"
        Effect = "Allow"
        Action = [
          "bedrock-agentcore:CreateWorkloadIdentity", "bedrock-agentcore:GetWorkloadIdentity", "bedrock-agentcore:UpdateWorkloadIdentity",
          "bedrock-agentcore:DeleteWorkloadIdentity", "bedrock-agentcore:TagResource", "bedrock-agentcore:ListTagsForResource",
        ]
        Resource = local.pr_identities
      },
      {
        Sid      = "ListRuntimes" # read-only listings without a resource ARN
        Effect   = "Allow"
        Action   = ["bedrock-agentcore:ListAgentRuntimes", "bedrock-agentcore:ListAgentRuntimeVersions", "bedrock-agentcore:ListAgentRuntimeEndpoints", "bedrock-agentcore:ListWorkloadIdentities"]
        Resource = "*"
      },
      {
        Sid       = "CreateGuardrail" # no guardrail ARN at create time; the tag request scopes it
        Effect    = "Allow"
        Action    = ["bedrock:CreateGuardrail"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestTag/Project" = "quickread-pr" } }
      },
      {
        Sid       = "PrGuardrails"
        Effect    = "Allow"
        Action    = ["bedrock:GetGuardrail", "bedrock:UpdateGuardrail", "bedrock:DeleteGuardrail", "bedrock:ApplyGuardrail", "bedrock:TagResource", "bedrock:UntagResource", "bedrock:ListTagsForResource"]
        Resource  = local.guardrails
        Condition = { StringEquals = local.pr_tag }
      },
      {
        Sid       = "TagNewGuardrail" # tagging on create: allowed only on an untagged guardrail, so never on production's
        Effect    = "Allow"
        Action    = "bedrock:TagResource"
        Resource  = local.guardrails
        Condition = { Null = { "aws:ResourceTag/Project" = "true" }, StringEquals = { "aws:RequestTag/Project" = "quickread-pr" } }
      },
      { Sid = "GuardrailProfile", Effect = "Allow", Action = ["bedrock:CreateGuardrail", "bedrock:UpdateGuardrail", "bedrock:ApplyGuardrail"], Resource = local.guardrail_region },
      {
        Sid    = "PrStores" # catalogue table, story memory, code bucket, article server
        Effect = "Allow"
        Action = ["dynamodb:*", "s3vectors:*", "s3:*", "lambda:*"]
        Resource = [
          format(local.arn, "dynamodb", "table/quickread-pr-*"), format(local.arn, "dynamodb", "table/quickread-pr-*/*"),
          format(local.arn, "s3vectors", "bucket/quickread-pr-*"), format(local.arn, "s3vectors", "bucket/quickread-pr-*/index/*"),
          "arn:aws:s3:::quickread-pr-*", "arn:aws:s3:::quickread-pr-*/*",
          format(local.arn, "lambda", "function:quickread-pr-*"),
        ]
      },
      { Sid = "PrLogs", Effect = "Allow", Action = "logs:*", Resource = local.pr_logs },
      { Sid = "FindLogGroups", Effect = "Allow", Action = "logs:DescribeLogGroups", Resource = format(local.arn, "logs", "log-group:*") },
      { Sid = "FindLeftovers", Effect = "Allow", Action = "tag:GetResources", Resource = "*" },
    ]
  })
}
